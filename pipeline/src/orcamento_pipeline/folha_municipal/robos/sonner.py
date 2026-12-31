"""Robô do Portal Cidadão da Sonner (<órgão>.sonner.com.br/portalcidadao e domínios próprios): prefeituras e Câmaras
de MG e SP.

O link do PNTP aponta para o portal antigo (GWT, `/portalcidadao/#<hash>`). A página antiga pergunta a
`/GRP/webservices/public/portal-direcionamento/portal-novo-ativo` e, se a resposta for `true` (os 4 órgãos em
05/12/2026), vai para o portal novo em `/portal/` (Angular).

O portal novo lista o que oferece em `GET /GRP/pic/api/funcionalidade` (as pastas da raiz; `?node=<id>` abre uma
pasta). Cada item tem um `componentKey`; as consultas de pessoal são componentes `grh-*` próprios do portal:
"Visualização de salários de funcionários públicos" (`grh-visualiza-salario-funcionario`, busca por nome, depois
ano e mês), "Listagem de funcionários" (`grh-lista-funcionario`, relatório em PDF), "Folha de pagamento sintético"
(`grh-folha-pagto-sintetico`) e "Dados do funcionário" (`grh-dados-funcionario`).

O robô usa primeiro o **"Folha de pagamento sintético"**: o relatório completo da folha do mês, em PDF, com nome,
cargo, proventos (bruto) e líquido de cada servidor. O componente é público (`requerAutenticacao: false`). A tela
pede reCAPTCHA v2, mas a API que o Angular chama (`/GRP/pic/api/folha-pagto-sintetico/{folhas,gerar}`) só exige o
cookie CSRF do portal (`GET /auth/csrf` + `X-PORTAL-XSRF-TOKEN`) e o cabeçalho `X-Portal-Funcionalidade` com o
`numericKey` do componente; não é preciso resolver captcha nem abrir navegador. Se algum portal novo passar a
exigir o reCAPTCHA (403 com "verificação de segurança"), o robô pede um token v2 ao CapSolver e o manda em
`X-Recaptcha-Token`, como o Angular faz.

Sem a folha sintética, o robô cai em duas outras telas `grh-*` (também públicas, pela mesma API CSRF):

- **"Visualização de salários de funcionários públicos"** (`grh-visualiza-salario-funcionario`): para cada eleito
  do TSE de 2024 (prefeito, vice e vereadores), acha a matrícula em `/GRP/pic/api/visualiza-salario/funcionario`,
  lê os meses em `/anos-folha` e pega a folha do mês em `/matriculafolhas`. Dali saem `totalProventos` e
  `liquido`. O CPF e o PASEP que o JSON também traz nunca são lidos.
- **"Listagem de funcionários"** (`grh-lista-funcionario`, PDF em `/GRP/pic/api/lista-funcionario/gerar`): é só
  o cadastro (matrícula, nome, situação, vínculo, admissão, cargo/função, lotação), **sem remuneração**. O robô a
  usa para descobrir o nome/cargo dos eleitos quando o TSE não basta (ou quando não há "Visualização"); se o
  portal não tiver a "Visualização", não há valor a coletar e ele devolve `SemConsulta` dizendo quais cargos viu.

O visualiza e a listagem também vão pela API do Angular; se responderem 403 com "verificação de segurança", o
robô resolve o reCAPTCHA v2 no CapSolver e repete com `X-Recaptcha-Token`, igual ao caminho da folha sintética.

Para cada mês publicado (até `meses`), o robô lista as folhas (`POST .../folhas`) e gera as folhas de pagamento
normal (`FN`) e de agentes políticos (`AP`), que é onde estão prefeito, vice e vereadores (sem elas, as folhas
mensais pelo nome, como a `FM` "Folha de Pagto NORMAL" da Câmara de Uberlândia); a consulta pede o
vínculo "Agente Político" (`vinculo: ["3"]`) para baixar só os eleitos e, se a folha não trouxer nenhum eleito,
repete uma vez sem filtro (portais que classificam o eleito em outro vínculo). O PDF é lido com `pdfplumber` e as
linhas passam por `comum.mandato`; o CPF nunca é lido (o relatório não o traz). Se a folha sintética não existir
(ou não tiver folha publicada), o robô tenta a "Visualização" e, sem ela, a "Listagem", como descrito acima.

Muitos portais têm, fora dessas telas, outros itens de pessoal: arquivos (PDF, CSV), links e páginas soltas, como
"Comparativo Quantidade de Servidores", "Cadastro Funcionários do Acordo do Terceiro Setor", "Listagem de Servidores em
CSV" ou "Vereadores - Legislatura 2025/2028". O robô não lê esses itens: cada um é um documento de formato livre, e os
vistos em 05/12/2026 não traziam a folha mensal por nome (Câmara de Suzano: CSV de admissões e exonerações, sem
valor; Câmara de Uberaba: PDF com nome, matrícula e data de posse dos vereadores, sem valor). Eles entram na mensagem
do `SemConsulta`, com o tipo, para quem quiser olhar à mão.

Se o portal antigo (GWT) voltar, o robô levanta erro para alguém olhar de novo.
"""

from __future__ import annotations

import http.cookiejar
import io
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import Http, Linha, SemConsulta, UA, anotar_barreira, eleitos_2024, mandato, sem_acento, so_letras

EMPRESAS = ("outra:sonner.com.br",)

NOVO_ATIVO = "/GRP/webservices/public/portal-direcionamento/portal-novo-ativo"
FUNCIONALIDADE = "/GRP/pic/api/funcionalidade"
# O componente do relatório completo da folha do mês (nome, cargo, bruto e líquido de cada servidor).
FOLHA_SINTETICO = "grh-folha-pagto-sintetico"
# Os componentes do portal novo que mostram a folha por servidor.
CONSULTAS_FOLHA = {
    "grh-visualiza-salario-funcionario": "Visualização de salários",
    "grh-lista-funcionario": "Listagem de funcionários",
    "grh-folha-pagto-sintetico": "Folha de pagamento sintético",
    "grh-dados-funcionario": "Dados do funcionário",
}
_PALAVRAS_FOLHA = ("SALARI", "REMUNERA", "FOLHA", "SERVIDOR", "FUNCIONARI", "VEREAD", "SUBSIDIO")
# Documentos que falam de salário mas não são a folha nominal (Câmara de Osasco: "Estatuto do Servidor", "Tabela de
# Cargos e Salários 2026", "Tabela de Remuneração de Cargos Efetivos"): ficam fora da lista de outros itens.
_NAO_NOMINAL = ("ESTATUTO", "TABELA", "PLANO DE CARGOS", "LEI ")
MAX_PASTAS = 40

# --- APIs do componente "Folha de pagamento sintético" (Angular) ---
FOLHA_API = "/GRP/pic/api/folha-pagto-sintetico"
# As outras duas telas de folha, usadas quando o portal não tem a folha sintética.
LISTA_FUNCIONARIO = "grh-lista-funcionario"
VISUALIZA_SALARIO = "grh-visualiza-salario-funcionario"
LISTA_API = "/GRP/pic/api/lista-funcionario"
VISUALIZA_API = "/GRP/pic/api/visualiza-salario"
CSRF = "/GRP/pic/api/auth/csrf"
COOKIE_CSRF = "PORTAL-XSRF-TOKEN"
SITEKEY = "6LfWQFspAAAAAKkgCUbieWPcFmAAq6-hzD1STXhP"
CAPSOLVER = "https://api.capsolver.com"
VINCULO_AGENTE_POLITICO = "3"   # enum do portal: 0 terceiro ... 3 agente político ... 9 cedido
_SITUACOES = ["C", "A", "F", "P", "D", "E", "I", "O"]
_CAPTCHA_403 = re.compile(r"seguran[cç]a da requisi|captcha|recaptcha", re.I)
_SEM_NOME = {"DE", "DA", "DO", "DAS", "DOS", "E"}


def raiz(link: str) -> str:
    """https://<host> a partir do link do PNTP."""
    s = (link or "").strip()
    if s and "://" not in s:
        s = "https://" + s
    u = urllib.parse.urlsplit(s)
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{u.netloc}"


class Sonner:
    def __init__(self, base: str, http: Http | None = None):
        self.base, self.http = base, http or Http(pausa=0.5, tempo=30)

    def texto(self, caminho: str) -> tuple[int, str]:
        st, corpo = self.http.chamar(self.base + caminho, cabecalhos={"Accept": "application/json, text/plain, */*"})
        return st, corpo.decode("utf-8", "replace")

    def portal_novo(self) -> bool:
        st, t = self.texto(NOVO_ATIVO)
        if st >= 500:
            raise ConnectionError(f"{self.base}{NOVO_ATIVO}: {st} (portal fora do ar)")
        if st == 404:
            raise SemConsulta(f"{self.base} não é um Portal Cidadão da Sonner ({NOVO_ATIVO} dá 404)")
        return st == 200 and t.strip().lower() == "true"

    def itens(self, node: str | None = None) -> list[dict]:
        q = "?" + urllib.parse.urlencode({"node": node}) if node else ""
        st, t = self.texto(FUNCIONALIDADE + q)
        if st >= 400:
            raise ConnectionError(f"{self.base}{FUNCIONALIDADE}{q}: {st} {t[:150]!r}")
        d = json.loads(t or "[]")
        return d if isinstance(d, list) else []

    def todos_os_itens(self) -> list[dict]:
        """Os itens da raiz e de todas as pastas (até MAX_PASTAS pastas)."""
        vistos, fila, out, pastas = set(), list(self.itens()), [], 0
        while fila:
            x = fila.pop(0)
            chave = x.get("id") or x.get("numericKey")
            if chave in vistos:
                continue
            vistos.add(chave)
            out.append(x)
            if x.get("hasChildren") and x.get("id") and pastas < MAX_PASTAS:
                pastas += 1
                fila += self.itens(x["id"])
        return out


_TIPOS = {"ARQUIVO": "arquivo", "LINK": "link", "HTML": "página", "BUILTIN": "tela"}
MAX_OUTROS = 6


def outros_de_pessoal(itens: list[dict]) -> list[str]:
    """Os outros itens de pessoal do portal (arquivos, links, páginas, telas de outro tipo), como 'título (tipo)'."""
    out = []
    for x in itens:
        titulo = " ".join(str(x.get("title") or "").split())
        t = sem_acento(titulo)
        if (x.get("level") != "item" or x.get("componentKey") in CONSULTAS_FOLHA
                or str(x.get("componentKey") or "").startswith(("ctp-", "pdf-"))
                or not any(p in t for p in _PALAVRAS_FOLHA) or any(p in t for p in _NAO_NOMINAL)):
            continue
        tipo = _TIPOS.get(str(x.get("itemType") or "").upper(), "item")
        if x.get("requerAutenticacao"):
            tipo += ", com login"
        rotulo = f"{titulo[:60]} ({tipo})"
        if rotulo not in out:
            out.append(rotulo)
    return sorted(out)


def examinar(itens: list[dict], base: str) -> None:
    """Decide o que fazer com as funcionalidades do portal: sempre levanta SemConsulta.

    Usado quando não há "Folha de pagamento sintético" pública: as outras telas `grh-*` pedem reCAPTCHA e os itens
    soltos (arquivos, links, páginas) não são lidos; vão na mensagem para quem quiser olhar à mão.
    """
    folha = [x for x in itens if x.get("level") == "item" and x.get("componentKey") in CONSULTAS_FOLHA]
    outros = outros_de_pessoal(itens)
    resto = ""
    if outros:
        mais = f" e mais {len(outros) - MAX_OUTROS}" if len(outros) > MAX_OUTROS else ""
        resto = f"; outros itens de pessoal, que o robô não lê: {'; '.join(outros[:MAX_OUTROS])}{mais}"
    if not folha:
        raise SemConsulta(f"o Portal Cidadão ({base}/portal/) não tem consulta de remuneração por servidor{resto}")
    nomes = ", ".join(sorted({CONSULTAS_FOLHA[x["componentKey"]] for x in folha}))
    if all(x.get("requerAutenticacao") for x in folha):
        raise SemConsulta(f"as consultas de folha do Portal Cidadão da Sonner ({nomes}) pedem login{resto}")
    raise SemConsulta(f"as consultas de folha do Portal Cidadão da Sonner ({nomes}) pedem reCAPTCHA no "
                      f"formulário{resto}")


# --- HTTP com cookies (o CSRF do portal Angular vive num cookie) ---

class _Sessao:
    """GET/POST com cookie jar, CSRF e pausa entre chamadas.

    A API do portal exige, nos POSTs, o cookie `PORTAL-XSRF-TOKEN` (obtido em `GET /auth/csrf`) e o cabeçalho
    `X-PORTAL-XSRF-TOKEN` com o mesmo valor; o interceptor do Angular manda também o `X-Portal-Funcionalidade`.
    """

    def __init__(self, base: str, pausa: float = 0.5, tentativas: int = 3, tempo: int = 180):
        self.base, self.pausa, self.tentativas, self.tempo = base, pausa, tentativas, tempo
        self._jar = http.cookiejar.CookieJar()
        self._op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._jar),
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context()),  # cert inválido em alguns portais
        )
        self._ultima = 0.0

    def cookie(self, nome: str) -> str | None:
        return next((c.value for c in self._jar if c.name == nome), None)

    def abrir(self, caminho: str, dados=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Origin": self.base, "Referer": self.base + "/portal/",
             "Accept": "application/json, text/plain, */*"} | (cabecalhos or {})
        corpo = None
        if dados is not None:
            corpo = json.dumps(dados).encode()
            h["Content-Type"] = "application/json"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(self.base + caminho, data=corpo, headers=h),
                                   timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{self.base}{caminho}: {erro}")

    def csrf(self) -> None:
        """Renova o cookie/handle CSRF do portal."""
        self.abrir(CSRF)
        if not self.cookie(COOKIE_CSRF):
            raise RuntimeError(f"{self.base}: não recebeu o cookie {COOKIE_CSRF} em {CSRF}")

    def cabecalhos(self, item: dict, pdf: bool = False) -> dict:
        h = {}
        if token := self.cookie(COOKIE_CSRF):
            h["X-PORTAL-XSRF-TOKEN"] = token
        if item.get("numericKey") is not None:
            h["X-Portal-Funcionalidade"] = str(item["numericKey"])
        if pdf:
            h["Accept"] = "*/*"
        return h

    def _pedir(self, item: dict, caminho: str, dados=None, pdf: bool = False) -> tuple[int, bytes]:
        st, corpo = self.abrir(caminho, dados, self.cabecalhos(item, pdf))
        if st == 403:   # CSRF vencido: renova e tenta de novo
            self.csrf()
            st, corpo = self.abrir(caminho, dados, self.cabecalhos(item, pdf))
        if st == 403 and _CAPTCHA_403.search(corpo.decode("utf-8", "replace")):
            anotar_barreira("captcha")
            token = _capsolver(self.base)
            st, corpo = self.abrir(caminho, dados, {**self.cabecalhos(item, pdf), "X-Recaptcha-Token": token})
        return st, corpo

    def get(self, item: dict, caminho: str, pdf: bool = False) -> tuple[int, bytes]:
        return self._pedir(item, caminho, None, pdf)

    def post(self, item: dict, caminho: str, dados, pdf: bool = False) -> tuple[int, bytes]:
        return self._pedir(item, caminho, dados, pdf)


def _capsolver(base: str) -> str:
    """Token v2 do CapSolver para o reCAPTCHA do portal (só usado se a API passar a exigi-lo)."""
    import os

    chave = os.environ.get("CAPSOLVER_API_KEY")
    if not chave:
        raise RuntimeError("o portal exige reCAPTCHA: defina CAPSOLVER_API_KEY")
    tarefa = {"type": "ReCaptchaV2TaskProxyLess", "websiteURL": base + "/portal/", "websiteKey": SITEKEY}

    def chamar(caminho: str, corpo: dict) -> dict:
        req = urllib.request.Request(CAPSOLVER + caminho, data=json.dumps(corpo).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")

    resposta = chamar("/createTask", {"clientKey": chave, "task": tarefa})
    tarefa_id = resposta.get("taskId")
    if not tarefa_id:
        raise RuntimeError(f"CapSolver createTask: {resposta}")
    inicio = time.time()
    while time.time() - inicio < 120:
        time.sleep(1)
        resultado = chamar("/getTaskResult", {"clientKey": chave, "taskId": tarefa_id})
        if resultado.get("status") == "ready":
            return resultado["solution"].get("gRecaptchaResponse") or resultado["solution"]["token"]
        if resultado.get("status") == "failed" or resultado.get("errorId"):
            raise RuntimeError(f"CapSolver: {resultado}")
    raise RuntimeError("CapSolver: tempo esgotado")


# --- Folha sintética: listar as folhas do mês, gerar o PDF e ler os eleitos ---

# A folha normal (FN) e a de agentes políticos (AP) são as que trazem prefeito, vice e vereadores.
_FOLHAS_PADRAO = ("FN", "AP")
# Sem FN/AP, vale o nome. A Câmara de Uberlândia usa o tipo `FM` com o nome "Folha de Pagto NORMAL NOVEMBRO 2026".
_NOME_FOLHA = ("FOLHA DE PAGAMENTO", "FOLHA DE PAGTO", "FOLHA NORMAL", "AGENTE POLITICO", "VEREADOR", "SUBSIDIO")
_FOLHA_NAO_PRINCIPAL = ("FERIAS", "RESCIS", "DECIMO", "13", "VALE", "AUXILIO", "SAUDE", "ALIMENTA", "DIARIA",
                        "ADIANTAMENTO", "EXONERA", "ESTAGI", "SUPLEMENTAR", "AUTONOMO", "COMPLEMENTAR", "PARCELA")
_CAMARA = re.compile(r"CAMARA MUNICIPAL|\bVEREADOR|\bEDIL\b")


def _selecionar_folhas(folhas: list[dict]) -> list[dict]:
    """As folhas do mês que podem ter os eleitos: FN e AP; sem elas, as "folha de pagamento" que não são extra."""
    escolhidas = [f for f in folhas if str(f.get("tipoFolha") or "").upper() in _FOLHAS_PADRAO]
    if not escolhidas:
        for f in folhas:
            nome = sem_acento(f.get("nomeFolha") or "")
            if any(k in nome for k in _NOME_FOLHA) and not any(k in nome for k in _FOLHA_NAO_PRINCIPAL):
                escolhidas.append(f)
    out, vistos = [], set()
    for f in escolhidas:
        chave = (str(f.get("tipoFolha") or ""), f.get("numeroFolha"))
        if chave not in vistos:
            vistos.add(chave)
            out.append(f)
    return out


def _listar_folhas(sess: _Sessao, item: dict, ano: int, mes: int) -> list[dict]:
    st, corpo = sess.post(item, FOLHA_API + "/folhas",
                          {"referenciaFolha": f"{ano}-{mes:02d}-01T00:00:00.000Z"})
    if st != 200:
        erro = corpo.decode("utf-8", "replace")[:200]
        raise ConnectionError(f"{sess.base}{FOLHA_API}/folhas ({ano}-{mes:02d}): {st} {erro!r}")
    d = json.loads(corpo or b"[]")
    return d if isinstance(d, list) else []


def _gerar(sess: _Sessao, item: dict, folha: dict, filtrado: bool) -> bytes | None:
    """Gera o PDF da folha; com `filtrado`, só os agentes políticos (vínculo 3)."""
    corpo = {"referenciaFolha": f"{folha['ano']}-{folha['mes']:02d}-01T00:00:00.000Z",
             "tipoFolha": folha.get("tipoFolha") or "", "numeroFolha": folha.get("numeroFolha") or 0,
             "situacao": [], "vinculo": [VINCULO_AGENTE_POLITICO] if filtrado else []}
    for situacoes in ([], _SITUACOES):
        st, b = sess.post(item, FOLHA_API + "/gerar", {**corpo, "situacao": situacoes}, pdf=True)
        if st == 200 and b.startswith(b"%PDF"):
            return b
        if st == 200 or st < 400:   # resposta inesperada que não é PDF: não insiste
            return None
    return None


# Uma linha de servidor: matrícula opcional, nome, e os cinco valores (Outros, Patronal, Proventos, Descontos,
# Líquido) ou só três (Proventos, Descontos, Líquido: Câmara de Uberlândia). Sem matrícula (algumas folhas não a
# mostram), o nome começa a linha; algumas folhas mascaram a matrícula com asteriscos (Amparo: "0099*** NOME") — o
# prefixo não faz parte do nome.
_REC = re.compile(r"^(?:[\d.*/-]{2,}\s+)?(.+?)\s+R\$")
_VALOR = re.compile(r"R\$\s*(-?[\d.]+,\d{2})")


def _num(s: str | None) -> float | None:
    try:
        return float(s.replace(".", "").replace(",", "."))
    except (AttributeError, ValueError):
        return None


def _total(nome: str) -> bool:
    return sem_acento(nome).startswith(("TOTAL", "TOTAIS"))


def _cargo_funcao(linhas: list[str], i: int) -> tuple[str, str]:
    """O cargo e a função da linha do servidor (a linha "CARGO: … - FUNÇÃO: …" vem logo abaixo)."""
    for j in range(i, min(i + 5, len(linhas))):
        if j > i and _REC.match(linhas[j]):
            break
        linha = linhas[j]
        if "CARGO:" not in linha:
            continue
        partes = linha.split("FUNÇÃO:", 1)
        cargo = partes[0].split("CARGO:", 1)[-1]
        cargo = re.sub(r"[-\s]*C\.H\.:.*$", "", cargo).strip(" -")
        funcao = re.sub(r"[-\s]*C\.H\.:.*$", "", partes[1]).strip(" -") if len(partes) > 1 else ""
        return ("" if cargo in ("", "-") else cargo), ("" if funcao in ("", "-") else funcao)
    return "", ""


def _ler_pdf(pdf: bytes, folha: dict, orgao: dict, base: str, item_id: str) -> tuple[list[Linha], bool]:
    """Os eleitos do PDF e se o relatório trouxe algum servidor (para saber se o filtro de vínculo funcionou)."""
    import pdfplumber

    linhas: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            for pagina in doc.pages:
                linhas += (pagina.extract_text() or "").splitlines()
    except Exception:   # um PDF truncado não pode derrubar a coleta dos outros meses
        return [], False
    return _ler_linhas(linhas, folha, orgao, base, item_id)


def _ler_linhas(linhas: list[str], folha: dict, orgao: dict, base: str, item_id: str) -> tuple[list[Linha], bool]:
    """Os eleitos das linhas de texto do PDF da folha sintética (ver `_ler_pdf`)."""
    competencia = f"{folha['ano']}-{folha['mes']:02d}"
    ap = str(folha.get("tipoFolha") or "").upper() == "AP" or any(
        k in sem_acento(folha.get("nomeFolha") or "") for k in ("VEREADOR", "AGENTE POLITICO", "SUBSIDIO"))
    fonte = f"{base}/portal/transparencia/(inline:item/{item_id})"
    hoje = date.today().isoformat()
    out, tem_servidor = [], False
    for i, linha in enumerate(linhas):
        m = _REC.match(linha)
        valores = _VALOR.findall(linha)
        if not m or _total(m.group(1)) or len(valores) < 5 and len(valores) != 3:
            continue
        tem_servidor = True
        nome = " ".join(m.group(1).split())
        cargo, funcao = _cargo_funcao(linhas, i + 1)
        eleito = mandato(cargo) or mandato(funcao)
        if not eleito and ap and _CAMARA.search(sem_acento(f"{cargo} {funcao}")):
            eleito = "vereador"
        if not eleito:
            continue
        if len(valores) >= 5:
            patronal, proventos, liquido = _num(valores[1]), _num(valores[2]), _num(valores[4])
            # Nas folhas de agentes políticos o subsídio às vezes sai na coluna "Patronal".
            bruto = proventos if proventos else patronal
        else:
            bruto, liquido = _num(valores[0]), _num(valores[2])
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
            municipio=orgao["municipio"], orgao=orgao["orgao"],
            empresa=orgao.get("empresa") or EMPRESAS[0], mandato=eleito, nome=nome,
            cargo=cargo or funcao, competencia=competencia, bruto=bruto, liquido=liquido, situacao="",
            fonte=fonte, coletado_em=hoje))
    return out, tem_servidor


# --- Listagem de funcionários: o cadastro (nome e cargo), sem remuneração ---

# "Matrícula Nome Situação Vínculo Admissão Cargo/Função Lotação" (a lotação pode cair na linha de baixo).
_SITUACAO = r"(?:Ativo|Exonerado|Afastado|Inativo|Aposentado|Demitido|Cedido|Licenciado|Falecido|Readaptado|Desligado)"
_VINCULO = (r"(?:Efetivo|Contratado|Comissionado|Agente Pol[ií]tico|Fun[cç][aã]o P[uú]blica|Estagi[aá]rio|"
            r"Tempor[aá]rio|Celetista|Aut[oô]nomo)")
_LISTA_LINHA = re.compile(
    rf"^\s*(?P<mat>[\d.*/_-]{{2,}})\s+(?P<nome>.+?)\s+{_SITUACAO}\s+{_VINCULO}\s+"
    rf"(?P<adm>\d{{2}}/\d{{2}}/\d{{4}})\s+(?P<resto>.*)$", re.I)


def _gerar_listagem(sess: _Sessao, item: dict) -> bytes | None:
    """O PDF da Listagem de funcionários (a consulta não exige filtros)."""
    st, corpo = sess.post(item, LISTA_API + "/gerar", {}, pdf=True)
    return corpo if st == 200 and corpo.startswith(b"%PDF") else None


def _cargo_da_listagem(resto: str) -> str:
    """O cargo/função da linha da listagem (antes do código da lotação, que às vezes vem na linha seguinte)."""
    cargo = re.split(r"\s+\d{4,}\s*-\s*", " ".join(resto.split()), maxsplit=1)[0]
    cargo = re.sub(r"\s+99$", "", cargo)
    return cargo.strip(" -")


def _ler_listagem(pdf: bytes) -> list[tuple[str, str]]:
    """[(nome, cargo)] das linhas do PDF da listagem; o CPF/matrícula não interessam e não são guardados."""
    import pdfplumber

    linhas: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf)) as doc:
            for pagina in doc.pages:
                linhas += (pagina.extract_text() or "").splitlines()
    except Exception:   # um PDF truncado não pode derrubar a coleta dos outros órgãos
        return []
    out = []
    for linha in linhas:
        m = _LISTA_LINHA.match(linha)
        if not m:
            continue
        nome = " ".join(m.group("nome").split())
        if sem_acento(nome).startswith("NOME"):
            continue
        cargo = _cargo_da_listagem(m.group("resto"))
        if cargo:
            out.append((nome, cargo))
    return out


# --- Visualização de salários: a remuneração por nome, ano e mês ---

def _sig(nome: str) -> set[str]:
    """As palavras que identificam o nome (sem acento, sem "de/da/do/dos/das/e")."""
    return {t for t in so_letras(nome).split() if len(t) > 1 and t not in _SEM_NOME}


def _buscar_funcionario(sess: _Sessao, item: dict, nome: str) -> dict | None:
    """A matrícula do eleito na "Visualização de salários", casando o nome por palavra (o portal não busca com acento).

    A busca do portal é por trecho e só devolve servidores ativos; tenta o nome inteiro e, se preciso, o primeiro e o
    último par de palavras. Só aceita um resultado cujo nome contenha todas as palavras do eleito — nome de outra
    pessoa com sobrenome parecido (o caso comum) fica de fora.
    """
    alvo = _sig(nome)
    if not alvo:
        return None
    palavras = so_letras(nome).split()
    consultas = [so_letras(nome)]
    if len(palavras) > 2:
        consultas += [" ".join(palavras[:2]), " ".join(palavras[-2:])]
    for consulta in consultas:
        st, corpo = sess.get(item, VISUALIZA_API + "/funcionario?" + urllib.parse.urlencode({"token": consulta}))
        if st != 200:
            continue
        try:
            achados = json.loads(corpo or b"[]")
        except ValueError:
            continue
        bons = [f for f in achados if isinstance(f, dict) and alvo <= _sig(f.get("nome") or "")]
        if bons:
            bons.sort(key=lambda f: len(_sig(f.get("nome") or "") - alvo))
            return bons[0]
    return None


def _folha_do_mes(registros: list[dict]) -> dict | None:
    """A folha mensal normal/agentes do mês (fora 13º, férias, rescisão etc.), com algum valor."""
    bons = []
    for r in registros:
        titulo = sem_acento(r.get("tituloFolha") or "")
        if any(k in titulo for k in _FOLHA_NAO_PRINCIPAL):
            continue
        if not (r.get("totalProventos") or r.get("liquido")):
            continue
        bons.append(r)
    if not bons:
        return None
    bons.sort(key=lambda r: (str(r.get("tipoFolha") or "").upper() in ("FN", "AP", "FA", "NR"),
                             r.get("totalProventos") or 0), reverse=True)
    return bons[0]


def _linhas_do_eleito(sess: _Sessao, item: dict, orgao: dict, base: str, mand: str, cargo: str,
                      nome: str, meses: int) -> tuple[list[Linha], bool]:
    """A remuneração do eleito nos últimos `meses` meses que a "Visualização de salários" publicar.

    Devolve as linhas e se o eleito foi ao menos localizado na tela (para distinguir "não achou o nome" de "achou,
    mas a folha veio zerada").
    """
    funcionario = _buscar_funcionario(sess, item, nome)
    matricula = (funcionario or {}).get("matricula")
    if not matricula:
        return [], False
    st, corpo = sess.get(item, VISUALIZA_API + "/anos-folha?" + urllib.parse.urlencode({"matricula": matricula}))
    if st != 200:
        return [], True
    try:
        anos = json.loads(corpo or b"[]")
    except ValueError:
        return [], True
    if not isinstance(anos, list):
        return [], True
    meses_publicados = sorted(
        (a for a in anos if isinstance(a, dict) and isinstance(a.get("ano"), int) and isinstance(a.get("mes"), int)),
        key=lambda a: (a["ano"], a["mes"]))
    fonte = f"{base}/portal/transparencia/(inline:item/{item.get('id') or ''})"
    hoje = date.today().isoformat()
    out = []
    # Do mês mais novo para trás: um mês só com 13º/férias não conta; segue até juntar `meses` folhas normais.
    for a in reversed(meses_publicados):
        if len(out) >= meses:
            break
        consulta = urllib.parse.urlencode({"matricula": matricula, "ano": a["ano"], "mes": a["mes"]})
        st, corpo = sess.get(item, VISUALIZA_API + "/matriculafolhas?" + consulta)
        if st != 200:
            continue
        try:
            registros = json.loads(corpo or b"[]")
        except ValueError:
            continue
        registro = _folha_do_mes(registros if isinstance(registros, list) else [])
        if not registro:
            continue
        # O cargo do mês pode vir da função (prefeito) ou do cargo (vereador); se não for o mandato, usa o do TSE.
        cargo_mes = registro.get("nomeFuncao") or registro.get("nomeCargo") or cargo
        if mandato(cargo_mes) != mand:
            cargo_mes = cargo
        bruto = registro.get("totalProventos") or registro.get("totalPatronal")
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
            municipio=orgao["municipio"], orgao=orgao["orgao"],
            empresa=orgao.get("empresa") or EMPRESAS[0], mandato=mand,
            nome=registro.get("nome") or funcionario.get("nome") or nome,
            cargo=cargo_mes, competencia=f"{a['ano']}-{a['mes']:02d}",
            bruto=bruto, liquido=registro.get("liquido"), situacao="",
            fonte=fonte, coletado_em=hoje))
    return out, True


def _mandato_do_orgao(orgao: dict, mand: str) -> bool:
    """Prefeitura só tem prefeito/vice e Câmara só tem vereador: não vale procurar o resto no portal errado."""
    alvo = orgao.get("orgao")
    if alvo == "camara":
        return mand == "vereador"
    if alvo == "prefeitura":
        return mand in ("prefeito", "vice-prefeito")
    return True


def _coletar_por_nome(orgao: dict, base: str, visual: dict | None, lista: dict | None,
                      meses: int) -> tuple[list[Linha], dict]:
    """Coleta pelos eleitos do TSE com a "Visualização de salários"; usa a "Listagem" para achar nomes/cargos."""
    sess = _Sessao(base)
    sess.csrf()
    candidatos: list[tuple[str, str, str]] = []
    vistos: set[tuple[str, str]] = set()

    def adicionar(nome: str, cargo: str) -> None:
        mand = mandato(cargo)
        chave = (mand or "", sem_acento(nome))
        if mand and _mandato_do_orgao(orgao, mand) and chave not in vistos:
            vistos.add(chave)
            candidatos.append((mand, cargo, nome))

    for cargo, nome in eleitos_2024(orgao.get("uf", ""), orgao.get("municipio", "")):
        adicionar(nome, cargo)

    eleitos_listagem: list[tuple[str, str]] = []
    if lista and (not candidatos or not visual):
        pdf = _gerar_listagem(sess, lista)
        eleitos_listagem = _ler_listagem(pdf) if pdf else []
        if not candidatos:
            for nome, cargo in eleitos_listagem:
                adicionar(nome, cargo)

    if not visual:
        cargos = "; ".join(sorted({c for _, c, _ in candidatos})) or "nenhum"
        raise SemConsulta(f"o Portal Cidadão ({base}/portal/) só tem a Listagem de funcionários, que não traz "
                          f"remuneração (cargos de eleitos na listagem: {cargos})")

    # Há portais que marcam a tela como pública mas o backend pede login ("Autenticação obrigatória").
    st, corpo = sess.get(visual, VISUALIZA_API + "/iniciar")
    if st in (401, 409) and re.search(r"login|autentica", corpo.decode("utf-8", "replace"), re.I):
        raise SemConsulta(f"a Visualização de salários do Portal Cidadão ({base}/portal/) pede login")

    out: list[Linha] = []
    localizados = 0
    for mand, cargo, nome in candidatos:
        novas, achou = _linhas_do_eleito(sess, visual, orgao, base, mand, cargo, nome, meses)
        out += novas
        localizados += achou

    # Sem nenhum valor pelo nome do TSE: tenta os nomes exatos da listagem (nome de casado, grafia diferente etc.).
    if not out and lista:
        if not eleitos_listagem:
            pdf = _gerar_listagem(sess, lista)
            eleitos_listagem = _ler_listagem(pdf) if pdf else []
        for nome, cargo in eleitos_listagem:
            mand = mandato(cargo)
            chave = (mand or "", sem_acento(nome))
            if mand and _mandato_do_orgao(orgao, mand) and chave not in vistos:
                vistos.add(chave)
                novas, achou = _linhas_do_eleito(sess, visual, orgao, base, mand, cargo, nome, meses)
                out += novas
                localizados += achou

    vistos_linhas, eleitos = set(), []
    for linha in out:
        chave = (sem_acento(linha.nome), linha.competencia, linha.mandato)
        if chave not in vistos_linhas:
            vistos_linhas.add(chave)
            eleitos.append(linha)
    if not eleitos:
        nomes = ", ".join(sorted({nome for _, _, nome in candidatos})[:8]) or "sem candidatos do TSE"
        if localizados:
            raise SemConsulta(f"o Portal Cidadão ({base}/portal/) tem a Visualização de salários, mas a folha dos "
                              f"eleitos veio sem valor (0) para {nomes}")
        raise SemConsulta(f"o Portal Cidadão ({base}/portal/) tem a Visualização de salários, mas não localizou "
                          f"prefeito/vice/vereador em remuneração ({nomes})")
    competencias = sorted({x.competencia for x in eleitos})
    resumo = {"consulta": f"{base}/portal/transparencia/(inline:item/{visual.get('id') or ''})",
              "ultimo_mes": competencias[-1], "meses_publicados": len(competencias),
              "cargos": "; ".join(sorted({x.cargo for x in eleitos if x.cargo}))}
    return eleitos, resumo


def _coletar(orgao: dict, base: str, item: dict, meses: int) -> tuple[list[Linha], dict]:
    """Baixa e lê as folhas dos últimos `meses` meses publicados; devolve os eleitos e o resumo do estado."""
    sess = _Sessao(base)
    sess.csrf()
    ano, mes = date.today().year, date.today().month
    meses_com_dados: list[tuple[int, int, list[dict]]] = []
    for _ in range(meses + 6):
        folhas = _listar_folhas(sess, item, ano, mes)
        selecionadas = _selecionar_folhas(folhas) if folhas else []
        if selecionadas:
            meses_com_dados.append((ano, mes, selecionadas))
            if len(meses_com_dados) >= meses:
                break
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)

    item_id = str(item.get("id") or "")
    # Por tipo de folha, "filtrado" (só agentes políticos) é o padrão; se não render eleitos, testa completa uma vez.
    modo: dict[str, bool] = {}
    out: list[Linha] = []
    for a, m, selecionadas in meses_com_dados:
        for folha in selecionadas:
            tipo = str(folha.get("tipoFolha") or "").upper()
            filtrado = modo.get(tipo, True)
            pdf = _gerar(sess, item, folha, filtrado)
            linhas, tem_servidor = _ler_pdf(pdf, folha, orgao, base, item_id) if pdf else ([], False)
            if filtrado and not tem_servidor and tipo not in modo:
                # O filtro de vínculo não trouxe ninguém: a folha talvez classifique o eleito em outro vínculo.
                completas = _ler_pdf(_gerar(sess, item, folha, False) or b"", folha, orgao, base, item_id)[0]
                if completas:
                    linhas, filtrado = completas, False
            modo[tipo] = filtrado
            out += linhas

    vistos, eleitos = set(), []
    for linha in out:
        chave = (sem_acento(linha.nome), linha.competencia, linha.mandato)
        if chave not in vistos:
            vistos.add(chave)
            eleitos.append(linha)
    ultimo = max((f"{a}-{m:02d}" for a, m, _ in meses_com_dados), default="")
    resumo = {"consulta": f"{base}/portal/transparencia/(inline:item/{item_id})",
              "ultimo_mes": ultimo, "meses_publicados": len(meses_com_dados),
              "cargos": "; ".join(sorted({x.cargo for x in eleitos if x.cargo}))}
    return eleitos, resumo


def coletar(orgao: dict, meses: int, s: Sonner | None = None) -> tuple[list[Linha], dict]:
    base = raiz(orgao.get("link"))
    s = s or Sonner(base)
    if not s.portal_novo():
        raise RuntimeError(f"{base} ainda usa o Portal Cidadão antigo (GWT): rever o robô")
    itens = s.todos_os_itens()

    def publico(componente: str) -> dict | None:
        return next((x for x in itens if x.get("level") == "item" and x.get("componentKey") == componente
                     and not x.get("requerAutenticacao")), None)

    folha = publico(FOLHA_SINTETICO)
    if folha:
        linhas, resumo = _coletar(orgao, base, folha, meses)
        if resumo["meses_publicados"]:
            return linhas, resumo
        # A folha sintética existe mas não publicou nada: tenta as outras telas antes de desistir.
    visual, lista = publico(VISUALIZA_SALARIO), publico(LISTA_FUNCIONARIO)
    if visual or lista:
        return _coletar_por_nome(orgao, base, visual, lista, meses)
    if folha:
        outros = outros_de_pessoal(itens)
        resto = f"; outros itens de pessoal, que o robô não lê: {'; '.join(outros[:MAX_OUTROS])}" if outros else ""
        raise SemConsulta(f"o Portal Cidadão ({base}/portal/) tem a Folha de pagamento sintético, mas não publicou "
                          f"nenhuma folha nos últimos {meses} meses{resto}")
    examinar(itens, base)   # sem nenhuma tela pública: mantém o SemConsulta de antes (com os outros itens)
    raise AssertionError("examinar() deveria ter levantado SemConsulta")
