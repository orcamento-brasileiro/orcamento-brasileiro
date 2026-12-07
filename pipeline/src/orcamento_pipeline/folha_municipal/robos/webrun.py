"""Robô dos portais feitos no Webrun (Softwell Maker), na Bahia: KBF Sistemas, Solarinfo e Sistemas Online.

Os três hospedeiros usam o mesmo motor (`form.jsp?sys=...&action=openform&formID=...`), em dois sistemas:

- KBF Sistemas (`folhadepagamento.kbfsistemas.com.br/<órgão>/` e `folha.kbfsistemas.com.br/<órgão>/`) e e-Social
  Consultoria (`folha.esocialconsultoria.com/<órgão>/`, Antas e Pindaí): sistema FOL,
  formulário 278 "Transparência - Remuneração", um endereço por órgão. Filtra por "Cargo/Função" (trecho do nome),
  mês, ano e tipo de cálculo (o padrão da tela é "1 - Pagamento Mensal").
- Solarinfo e Sistemas Online (`portaldatransparencia.<hospedeiro>/webrun5/`): sistema PTP, formulário 464568161
  "Remuneração dos Funcionários". O órgão sai do link: `dataConnection` (o banco da cidade) e `numerotc` (o código
  do órgão no TCM-BA; a prefeitura e a Câmara da mesma cidade têm o mesmo banco e `numerotc` diferente). O link do
  PNTP às vezes aponta outra tela do portal (formID 20, 7910...); a de remuneração é sempre a 464568161. O filtro de
  cargo é uma lista fechada, então o robô pede o mês inteiro e separa os cargos de mandato aqui.

Como a página faz, sem captcha nem login (tudo em ISO-8859-1):
1. `GET form.jsp?...` e `GET openform.do?...` abrem a sessão (cookie) e trazem a definição dos componentes:
   `d.c_<id> = new HTMLEdit('FOL', 278, <id>, x, y, larg, alt, 'Rótulo', 'valor')`, a grade (`new HTMLGrid`) e o
   botão de consulta, que chama `executeRule(sys, form, 'nome da regra', [ids dos parâmetros], ...)`.
2. No PTP, a regra "Portal Remuneração Servidores - Ao Entrar" (que a tela chama ao abrir) liga a sessão ao banco
   do órgão pelo `numerotc`; sem ela a consulta falha.
3. `POST executeRule.do` com a regra e os parâmetros `P_0, P_1...` (os valores dos componentes, na ordem da regra)
   monta a folha do mês no servidor.
4. `GET navigate.do?...&componentID=<grade>&param=first` devolve a grade em JavaScript: `cols_<id> = [...]` (o
   título de cada coluna) e `data_<id> = [{'field...':'valor', ...}, ...]`.

A grade não tem CPF. O robô lê só nome, cargo, vínculo (ou tipo de cálculo), competência, bruto e líquido.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

# folha.kbfsistemas.com.br manda o certificado sem o intermediário (Let's Encrypt YE2, que encadeia na raiz "Root YE",
# assinada pela ISRG Root X2): o contexto recebe os dois da própria autoridade, sem desligar a verificação.
HOSTS_SEM_INTERMEDIARIO = ("folha.kbfsistemas.com.br",)
INTERMEDIARIOS = ("http://ye2.i.lencr.org/", "http://ye.i.lencr.org/")
_tls = None


def _contexto_tls():
    global _tls
    if _tls is None:
        from ...fontes import contexto_tls_com_intermediario
        _tls = contexto_tls_com_intermediario(*INTERMEDIARIOS)
    return _tls

EMPRESAS = ("outra:kbfsistemas.com.br", "outra:solarinfo.com.br", "outra:sistemasonline.net.br",
            "outra:esocialconsultoria.com")   # e-Social Consultoria (BA): o mesmo FOL 278 da KBF (05/12/2026)
FORM_PTP = "464568161"
REGRA_PTP_ENTRAR = "Portal Remuneração Servidores - Ao Entrar"
TIPO_MENSAL = "1"   # "1 - Pagamento Mensal" na lista de tipos de cálculo do KBF
MESES_VAZIOS = 6     # meses seguidos sem folha antes de desistir de achar o último publicado
NOMES_MES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
             "NOVEMBRO", "DEZEMBRO"]


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário em ISO-8859-1."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 120, tls=None):
        super().__init__(pausa, tentativas, tempo)
        manipuladores = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
        if tls is not None:
            manipuladores.append(urllib.request.HTTPSHandler(context=tls))
        self._op = urllib.request.build_opener(*manipuladores)

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/javascript,*/*;q=0.9"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form, encoding="latin-1", errors="replace").encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("latin-1")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("latin-1", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- o link do PNTP ---

def ler_link(link: str) -> dict:
    """{base, sys, form, extra}: a pasta do Webrun, o sistema, o formulário de remuneração e os parâmetros do órgão."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not re.search(r"(kbfsistemas\.com\.br|solarinfo\.com\.br|sistemasonline\.net\.br|esocialconsultoria\.com)$", u.netloc):
        raise SemConsulta(f"link fora dos portais Webrun conhecidos: {link}")
    if not u.path.endswith("form.jsp"):
        raise SemConsulta(f"link sem form.jsp do Webrun: {link}")
    q = urllib.parse.parse_qs(u.query)
    base = f"https://{u.netloc}{u.path.rsplit('/', 1)[0]}"
    sys = q.get("sys", [""])[0]
    if sys == "FOL":
        return {"base": base, "sys": "FOL", "form": q.get("formID", ["278"])[0], "extra": {"popup": "true"}}
    if sys == "PTP":
        con, tc = q.get("dataConnection", [""])[0], q.get("numerotc", [""])[0]
        if not con or not tc:
            raise SemConsulta(f"link do PTP sem dataConnection ou numerotc: {link}")
        return {"base": base, "sys": "PTP", "form": FORM_PTP, "extra": {"dataConnection": con, "numerotc": tc}}
    raise SemConsulta(f"sistema Webrun desconhecido ({sys or 'sem sys'}): {link}")


def endereco(org: dict) -> str:
    q = urllib.parse.urlencode({"sys": org["sys"], "action": "openform", "formID": org["form"]} | org["extra"])
    return f"{org['base']}/form.jsp?{q}"


# --- ler as respostas do Webrun ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).replace("\xa0", " ").strip()


def _num(s: str) -> float | None:
    """'19.000,00', ',00' (zero) e '183.69' (o PTP usa ponto em algumas colunas)."""
    s = _texto(s).replace("R$", "").replace(" ", "")
    if re.fullmatch(r"-?[\d.]*,\d+", s):
        return float(s.replace(".", "").replace(",", ".") or 0)
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return float(s)
    return None


_JS_STR = r"'((?:[^'\\]|\\.)*)'"


def _js(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def componentes(pagina: str) -> dict[str, dict]:
    """{id: {tipo, rotulo, valor}} dos componentes da tela (só os que têm rótulo)."""
    out = {}
    padrao = (r"d\.c_(\d+) = new HTML(\w+)\('\w+', \d+, \d+, -?\d+, -?\d+, \d+, \d+, " + _JS_STR
              + r"(?:, " + _JS_STR + r")?")
    for cid, tipo, rotulo, valor in re.findall(padrao, pagina):
        out[cid] = {"tipo": tipo, "rotulo": _texto(_js(rotulo)), "valor": _js(valor or "")}
    for cid, valor in re.findall(r"d\.c_(\d+)\.setValue\(" + _JS_STR + r", true\)", pagina):
        if cid in out:
            out[cid]["valor"] = _js(valor)
    return out


def regras(pagina: str) -> list[tuple[str, list[str]]]:
    """[(nome da regra, [ids dos parâmetros])] de cada `executeRule(...)` dos botões da tela, na ordem da página."""
    out = []
    for nome, params in re.findall(r"executeRule\('\w+', \d+, " + _JS_STR + r", \[([^\]]*)\]", pagina):
        ids = [p.strip().strip("'") for p in params.split(",") if p.strip()]
        out.append((_js(nome), ids))
    return out


def grade(pagina: str) -> str | None:
    m = re.search(r"d\.c_(\d+) = new HTMLGrid\(", pagina)
    return m.group(1) if m else None


def ler_grade(texto: str, gid: str) -> list[dict]:
    """As linhas da grade, {título da coluna: texto}."""
    cols = re.search(r"cols_" + gid + r" = \[(.*?)\];", texto, re.S)
    dados = re.search(r"data_" + gid + r" = \[(.*?)\n\];", texto, re.S)
    if not cols or not dados:
        return []
    titulos = {}
    for c in re.findall(r"\{(.*?)\}", cols.group(1)):
        nome, titulo = re.search(r"'name':" + _JS_STR, c), re.search(r"'title':" + _JS_STR, c)
        if nome and titulo:
            titulos[_js(nome.group(1))] = _texto(_js(titulo.group(1)))
    out = []
    for corpo in re.findall(r"\{(.*?),row:\d+\}", dados.group(1), re.S):
        campos = dict(re.findall(r"'(\w+)':" + _JS_STR, corpo))
        out.append({titulos.get(k, k): _texto(_js(v)) for k, v in campos.items()})
    return out


def _coluna(linha: dict, *nomes: str) -> str:
    """O valor da primeira coluna cujo título (sem acento) começa por um dos nomes."""
    for n in nomes:
        for k, v in linha.items():
            if sem_acento(k).startswith(n):
                return v
    return ""


def competencia(linha: dict) -> tuple[int, int] | None:
    """(ano, mês) da linha: 'Outubro/2026' (KBF) ou as colunas Ano e Mês (PTP)."""
    ref = _coluna(linha, "MES DE REFERENCIA")
    ano, mes = _coluna(linha, "ANO"), sem_acento(_coluna(linha, "MES"))
    m = re.fullmatch(r"(\w+)\s*/\s*(\d{4})", sem_acento(ref))
    if m:
        mes, ano = m.group(1), m.group(2)
    if not ano.isdigit():
        return None
    if mes.isdigit():
        return int(ano), int(mes)
    return (int(ano), NOMES_MES.index(mes) + 1) if mes in NOMES_MES else None


class Portal:
    """Uma sessão aberta na tela de remuneração de um órgão."""

    def __init__(self, org: dict, s: Sessao | None = None):
        host = urllib.parse.urlsplit(org["base"]).netloc
        self.org, self.s = org, s or Sessao(tls=_contexto_tls() if host in HOSTS_SEM_INTERMEDIARIO else None)
        self.url = endereco(org)
        q = self.url.split("?", 1)[1]
        st, _ = self.s.pedir(self.url)
        if st != 200:
            raise ConnectionError(f"{self.url}: {st}")
        st, pag = self.s.pedir(f"{org['base']}/openform.do?{q}")
        if st != 200:
            raise ConnectionError(f"openform.do: {st}")
        if re.search(r"isLoginForm\s*=\s*true", pag) or "anonymousAuthentication = false" in pag:
            raise SemConsulta("a tela de remuneração pede login")
        self.comp = componentes(pag)
        self.grade = grade(pag)
        if not self.grade:
            raise SemConsulta("a tela do Webrun não tem a grade de remuneração")
        rotulo = {c["rotulo"].upper().rstrip(" *"): cid for cid, c in self.comp.items()}
        self.c_mes, self.c_ano = rotulo.get("MÊS"), rotulo.get("ANO")
        if not self.c_mes or not self.c_ano:
            raise SemConsulta("a tela do Webrun não tem os filtros de mês e ano")
        # O filtro de cargo por trecho do nome (o KBF tem; no PTP o cargo é uma lista fechada).
        self.c_cargo = next((cid for cid, c in self.comp.items() if c["tipo"] == "Edit"
                             and re.match(r"CARGO", sem_acento(c["rotulo"]))), None)
        # O tipo de cálculo do KBF: sempre "1 - Pagamento Mensal" (sem 13º, férias, rescisão). É o padrão da tela
        # que o servidor manda, mas o navegador troca para o último cálculo feito (em dezembro, o 13º).
        self.c_tipo = next((cid for cid, c in self.comp.items() if c["tipo"] == "Lookup"
                            and re.match(r"TIPO DE CALCULO", sem_acento(c["rotulo"]))), None)
        # A regra que redesenha a grade (não a que gera o relatório em PDF/XLSX, que também lê mês e ano).
        consulta = [(n, ids) for n, ids in regras(pag) if self.c_mes in ids and self.c_ano in ids
                    and not re.search(r"RELAT|EXPORT|IMPRI", sem_acento(n))]
        if not consulta:
            raise SemConsulta("a tela do Webrun não tem a regra de consulta por mês")
        self.regra, self.params = consulta[0]
        if org["sys"] == "PTP":
            self._entrar()

    def _entrar(self):
        """A regra que a tela do PTP roda ao abrir: liga a sessão ao banco do órgão (numerotc)."""
        form = {"action": "executeRule", "pType": "2", "ruleName": REGRA_PTP_ENTRAR, "sys": "PTP",
                "formID": self.org["form"], "parentRID": ""}
        form |= {f"P_{i}": "" for i in range(13)} | {"P_11": self.org["extra"]["numerotc"]}
        st, r = self.s.pedir(f"{self.org['base']}/executeRule.do", form)
        if st != 200:
            raise ConnectionError(f"executeRule.do (ao entrar): {st}")
        # Órgão sem folha no portal (Câmaras de Milagres e Lagoa Real): a tela abre sem "Dados iniciados em", liga a
        # SIS_VALIDACAO e a consulta dá erro 500 no servidor (não há arquivo de conexão com o banco do órgão).
        if "Dados iniciados em" not in r and re.search(r"'SIS_VALIDACAO',\s*true", r):
            raise SemConsulta("o portal não tem a folha deste órgão: a tela de remuneração abre sem período "
                              "disponível e a consulta dá erro no servidor")

    def consultar(self, ano: int, mes: int, cargo: str = "") -> tuple[list[dict], str]:
        """As linhas da grade no mês (com o filtro de cargo, se a tela tiver) e a resposta da regra."""
        valores = {cid: self.comp.get(cid, {}).get("valor", "") for cid in self.params}
        valores[self.c_mes], valores[self.c_ano] = str(mes), str(ano)
        if self.c_cargo:
            valores[self.c_cargo] = cargo
        if self.c_tipo:
            valores[self.c_tipo] = TIPO_MENSAL
        form = {"iframeId": f"RULE{ano}{mes:02d}", "sys": self.org["sys"], "formID": self.org["form"],
                "action": "executeRule", "ruleName": self.regra}
        form |= {f"P_{i}": valores.get(cid, "") for i, cid in enumerate(self.params)}
        st, r = self.s.pedir(f"{self.org['base']}/executeRule.do", form)
        if st != 200:
            raise ConnectionError(f"executeRule.do: {st}")
        if "interactionError(" in r or "Exceção Gerada" in r:
            erro = re.search(r"(?:interactionError|showErrorMessage)\((?:\"\",)?\s*['\"]([^'\"]{0,200})", r)
            raise ConnectionError(f"a regra de consulta falhou no portal: {erro.group(1) if erro else r[:200]!r}")
        if "não pode ser executado externamente" in r:
            raise ConnectionError("o portal recusou a regra de consulta (executada de fora)")
        q = urllib.parse.urlencode({"sys": self.org["sys"], "formID": self.org["form"], "componentID": self.grade,
                                    "action": "navigate", "param": "first", "inner": "true", "gt": "0"})
        st, g = self.s.pedir(f"{self.org['base']}/navigate.do?{q}")
        if st != 200:
            raise ConnectionError(f"navigate.do: {st}")
        linhas = [ln for ln in ler_grade(g, self.grade) if _coluna(ln, "NOME")]
        total = re.search(r"setTotalRows\((\d+)\)", r)
        if total and int(total.group(1)) > len(linhas):
            raise ConnectionError(f"a grade veio com {len(linhas)} de {total.group(1)} linhas (paginada)")
        return linhas, r


def _mandato(ln: dict, orgao: str) -> str | None:
    """O mandato pelo cargo; na Câmara, quem tem vínculo de agente político ou eletivo é vereador (a Mesa aparece
    como "PRESIDENTE", "1º SECRETÁRIO"). Na prefeitura não vale: lá os secretários também são agentes políticos."""
    # Nazaré põe o código do cargo antes ("88 - PREFEITO(A)"); Lagoa Real escreve "VICE-PREFEIRO".
    cargo = re.sub(r"^\s*\d+\s*-\s*", "", _coluna(ln, "CARGO", "DESCRICAO DO CARGO"))
    m = mandato(cargo) or ("vice-prefeito" if re.match(r"\s*VICE[\s\-_.]*PREFEI", sem_acento(cargo)) else None)
    if m or orgao != "camara":
        return m
    return "vereador" if re.search(r"POLITIC|ELETIV", sem_acento(_coluna(ln, "VINCULO"))) else None


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    org = ler_link(orgao["link"])
    p = portal or Portal(org)
    hoje = hoje or date.today()
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    termos = BUSCA_CARGOS if p.c_cargo else [""]
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS + (0 if publicados else 6):
            break
        achados, vistos, tem_folha = [], set(), False
        for termo in termos:
            linhas, _ = p.consultar(ano, mes, termo)
            for ln in linhas:
                if competencia(ln) not in (None, (ano, mes)):
                    continue
                tem_folha = True
                m = _mandato(ln, orgao.get("orgao", ""))
                chave = (_coluna(ln, "MATRICULA"), _coluna(ln, "NOME"), _coluna(ln, "TIPO DE CALCULO"))
                if m and chave not in vistos:
                    vistos.add(chave)
                    achados.append((m, ln))
        if not tem_folha:
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        for m, ln in achados:
            cargo = _coluna(ln, "CARGO", "DESCRICAO DO CARGO")
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="webrun",
                mandato=m, nome=_coluna(ln, "NOME"), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(_coluna(ln, "VENCIMENTO", "TOTAL DE PROVENTOS")),
                liquido=_num(_coluna(ln, "LIQUIDO")),
                situacao=_coluna(ln, "VINCULO") or _coluna(ln, "TIPO DE CALCULO"),
                fonte=p.url, coletado_em=date.today().isoformat()))
    if not publicados:
        raise SemConsulta(f"a consulta existe, mas a grade vem vazia em todos os últimos {MESES_VAZIOS + 6} meses")
    resumo = {"consulta": p.url, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
