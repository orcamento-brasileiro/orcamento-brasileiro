"""Robô do GPMOD ("Governança Pública Moderna"): portais Oracle APEX (`f?p=109:...`) de cidades paulistas,
hospedados pela Prescon Informática (gpmod<cidade>.presconinformatica.com.br), pela Citynex (….citynex.com.br) e
pela Intertec (gpmod<cidade>.intertecsolucoes.com.br).

Como a página faz, sem captcha nem login:
1. `f?p=109:1:::::ID_ENTIDADE:N` abre uma sessão nova (o número da sessão vem na URL e no campo `p_instance`).
   Um mesmo endereço serve várias entidades (prefeitura, Câmara, previdência), escolhidas pelo item `ID_ENTIDADE`;
   o nome dela vem no campo `NOME_ENTIDADE`. O link do PNTP às vezes traz o número; senão o robô prova 1, 2, 3...
   até achar a entidade com o nome do órgão. Não reaproveita a sessão do link: a do PNTP já expirou.
2. Folha "Por Mês" (`f?p=109:7:<sessão>::NO:RIR:P7_CONSULTA,INT_EXERCICIO:6,<ano>`, o link "Folha de
   Pagamento" de todos os portais): um relatório com os meses publicados do ano; o link de cada mês põe o número
   dele em `MES_CONSULTA` e vai à página 70. O seletor de exercício (`P7_EXERCICIO`) lista os anos. (A folha "Por
   Cargo", consulta 2, não existe em todos: na Câmara de Vinhedo ela vem sem colunas.)
3. "Funcionários por Mês Selecionado" (`f?p=109:70:<sessão>::NO:RIR:INT_EXERCICIO,MES_CONSULTA,COLUNA,FILTRO:...`):
   relatório interativo com os servidores do mês (matrícula, servidor, cargo atual, bruto, desconto, líquido).
   Não há CPF na tela. Os itens de sessão entram pela própria URL (o portal não exige checksum), e a busca do
   relatório também (`IR[ir_70_funcionarios]_ROWFILTER:<termo>`, "contém", em todas as colunas): o robô pede só
   os termos de mandato e confere o cargo com `comum.mandato`.
4. O relatório mostra 25 a 200 linhas por vez; as seguintes vêm do mesmo pedido AJAX que o botão "Próximo" faz
   (`wwv_flow.ajax`, ação PAGE).
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:presconinformatica.com.br", "outra:citynex.com.br", "outra:intertecsolucoes.com.br")
APP = "109"            # o aplicativo da transparência (o link de Ubatuba aponta 104, que é outro aplicativo)
REGIAO = "ir_70_funcionarios"
PAGINA = 70
MAX_ENTIDADE = 30      # números de entidade provados quando o link não diz qual é (Vinhedo: Câmara = 21)
# Endereços do PNTP que não abrem, com o que abre o mesmo portal (o orgaos.csv não é mexido). Em 05/12/2026
# transparenciaitupeva… e gpmodtremembe.presconinformatica… redirecionam para http://<IP>/ e não respondem;
# gpmoditupeva… abre "PREFEITURA MUNICIPAL DE ITUPEVA", e o site da prefeitura de Tremembé leva a
# gpmodtremembe.citynex.com.br, que abre "PREFEITURA MUNICIPAL DA ESTANCIA TURISTICA DE TREMEMBE".
HOSTS = {"transparenciaitupeva.presconinformatica.com.br": "gpmoditupeva.presconinformatica.com.br",
         "gpmodtremembe.presconinformatica.com.br": "gpmodtremembe.citynex.com.br"}
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


class Sessao:
    """GET e POST de formulário com cookie, pausa entre chamadas e novas tentativas (o comum.Http não guarda cookie).
    Alguns portais têm certificado de outro nome ou sem a cadeia completa: os dados são públicos e só vão filtros,
    então nesse caso o robô repete sem conferir o certificado (como o aos.py e o fiorilli.py)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 90):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self._com = urllib.request.build_opener(cookies)
        sem = ssl.create_default_context()
        sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
        self._sem = urllib.request.build_opener(cookies, urllib.request.HTTPSHandler(context=sem))
        self.conferir = True

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, str]:
        """(status, endereço final, texto)."""
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            abridor = self._com if self.conferir else self._sem
            try:
                with abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.geturl(), r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, url, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                if self.conferir and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    self.conferir = False
                    continue
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML do APEX ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _campo(pagina: str, nome: str) -> str | None:
    """O valor de um <input> pelo id, com os atributos em qualquer ordem."""
    for m in re.finditer(r"<input\b[^>]*>", pagina):
        tag = m.group(0)
        if re.search(r'\bid="%s"' % re.escape(nome), tag):
            v = re.search(r'\bvalue="([^"]*)"', tag)
            return html.unescape(v.group(1)) if v else ""
    return None


def _checksum(pagina: str, nome: str) -> str | None:
    m = re.search(r'<input type="hidden" data-for="%s" value="([^"]*)"' % re.escape(nome), pagina)
    return m.group(1) if m else None


def ler_link(link: str) -> tuple[str, str | None]:
    """(endereço-base do aplicativo, número da entidade se o link disser), a partir do link do PNTP."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc or "f?p=" not in (link or ""):
        raise SemConsulta(f"o link não é de um portal GPMOD (APEX): {link}")
    base = f"{u.scheme or 'https'}://{HOSTS.get(u.netloc.lower(), u.netloc)}{u.path.rsplit('/', 1)[0]}/"
    p = urllib.parse.unquote(u.query.split("p=", 1)[1].split("&", 1)[0]).split(":")
    entidade = None
    if len(p) >= 8:
        itens, valores = p[6].split(","), p[7].split(",")
        for i, v in zip(itens, valores):
            if i.strip().upper() == "ID_ENTIDADE" and v.strip().isdigit():
                entidade = v.strip()
    return base, entidade


def _e_do_orgao(nome: str, orgao: str) -> bool:
    n = sem_acento(nome)
    if orgao == "camara":
        return bool(re.search(r"\bCAMARA\b|\bLEGISLATIV", n))
    return bool(re.search(r"\bPREFEITURA\b|^MUNICIPIO\b", n)) and "CAMARA" not in n


def _meses_publicados(pagina: str) -> list[int]:
    """Os meses (1-12) com link na folha "Por Mês" do ano escolhido, do mais novo ao mais velho. Há duas versões
    do link: `apex.item('MES_CONSULTA').setValue('11')` (Hortolândia, Vinhedo) e
    `f?p=109:70:...:P70_INTMES,MES_CONSULTA_COMPLETO,MES_CONSULTA:11,NOVEMBRO,11` (Itapecerica da Serra)."""
    pagina = html.unescape(pagina)
    achados = (re.findall(r"apex\.item\('MES_CONSULTA'\)\.setValue\('(\d{1,2})'\)", pagina)
               + re.findall(r"f\?p=\d+:70:[^\"']*?P70_INTMES[\w,]*:(\d{1,2})[,\"']", pagina))
    return sorted({int(m) for m in achados if 1 <= int(m) <= 12}, reverse=True)


def _anos(pagina: str) -> set[int]:
    m = re.search(r'<select[^>]*id="P7_EXERCICIO"[^>]*>(.*?)</select>', pagina, re.S)
    return {int(a) for a in re.findall(r'<option value="(\d{4})"', m.group(1))} if m else set()


# Alguns portais (prefeitura de Itapecerica da Serra) pedem nome, CPF e e-mail antes de abrir a folha. O robô não
# preenche: é um portão de identificação, como um login.
IDENTIFICACAO = re.compile(r"preencha abaixo os dados pessoais de identifica|"
                           r'id="P0_BLNSOLICITAIDENTIFICACAO" value="1"')


# Os títulos de coluna mudam um pouco entre as páginas e as versões do portal.
# Na Câmara de Mauá não há "Remuneração Bruta": há "Fixa" e "Eventual" (fixa + eventual − desconto = líquida), e
# uma coluna "Tipo Folha" ("Pagamento"). Na Prefeitura de Salto o bruto se chama "Proventos" (proventos − desconto =
# líquida).
COLUNAS = {"nome": ("SERVIDOR", "NOME"), "cargo": ("CARGO ATUAL", "CARGO"), "matricula": ("MATRICULA",),
           "bruto": ("REMUNERACAO BRUTA", "VALOR BRUTO", "PROVENTOS"), "fixa": ("REMUNERACAO FIXA",),
           "eventual": ("REMUNERACAO EVENTUAL",), "liquido": ("REMUNERACAO LIQUIDA", "VALOR LIQUIDO"),
           "tipo": ("TIPO FOLHA",)}


def _tabela(pagina: str) -> list[dict]:
    """As linhas do relatório de servidores, com as chaves de COLUNAS (nome, cargo, matrícula, valores, tipo).
    A matrícula só serve para não contar a mesma pessoa duas vezes; as outras colunas (desconto, link do
    holerite) ficam de fora. A linha de "Soma" do rodapé não entra."""
    m = re.search(r'<table[^>]*class="a-IRR-table"[^>]*>(.*?)</table>', pagina, re.S)
    if not m:
        return []
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S)
    if not linhas:
        return []
    # Em coluna ordenada o título leva "Crescente"/"Decrescente" (Câmara de Mauá).
    cab = [re.sub(r"\s+(DE)?CRESCENTE$", "", sem_acento(_texto(c)))
           for c in re.findall(r"<th[^>]*>(.*?)</th>", linhas[0], re.S)]
    pos = {k: next((cab.index(n) for n in nomes if n in cab), None) for k, nomes in COLUNAS.items()}
    if pos["nome"] is None or pos["cargo"] is None or (pos["bruto"] is None and pos["fixa"] is None):
        raise ConnectionError(f"o relatório mudou de colunas: {cab}")
    out = []
    for ln in linhas[1:]:
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", ln, re.S)]
        if len(cel) != len(cab) or not cel[pos["nome"]]:
            continue
        out.append({k: (cel[i] if i is not None else "") for k, i in pos.items()})
    return out


def _total(pagina: str) -> tuple[int, int] | None:
    """(última linha mostrada, total) de "1 - 200 de 5.338"."""
    m = re.search(r'a-IRR-pagination-label">\s*\d+\s*-\s*(\d+)\s*de\s*([\d.]+)', pagina)
    return (int(m.group(1)), int(m.group(2).replace(".", ""))) if m else None


class Portal:
    """Uma sessão APEX aberta numa entidade do GPMOD."""

    def __init__(self, base: str, s: Sessao | None = None):
        self.base, self.s = base, s or Sessao()
        self.sessao = self.nome = self.entidade = None
        self.intmes = False   # a página 70 desta versão tem o item P70_INTMES (pôr um item que não existe dá erro)

    def abrir(self, entidade: str) -> str | None:
        """Abre uma sessão nova na entidade e devolve o nome dela (None se o número não existe)."""
        st, _, pag = self.s.pedir(f"{self.base}f?p={APP}:1:::::ID_ENTIDADE:{entidade}")
        if st == 404:
            raise ConnectionError(f"{self.base}: 404 (o portal saiu do ar ou mudou de endereço)")
        if st != 200:
            raise ConnectionError(f"{self.base}: {st}")
        sessao = _campo(pag, "pInstance")
        if not sessao:
            raise ConnectionError(f"{self.base}: a página inicial não abriu uma sessão do APEX")
        self.sessao = sessao
        nome = _campo(pag, "NOME_ENTIDADE")
        if not nome or _campo(pag, "ID_ENTIDADE") != str(entidade):
            return None
        self.nome, self.entidade = nome, str(entidade)
        return nome

    def achar(self, orgao: str, entidade: str | None) -> str:
        """Abre a entidade do órgão (a do link ou a primeira com o nome de prefeitura/Câmara)."""
        if entidade:
            nome = self.abrir(entidade)
            if nome and _e_do_orgao(nome, orgao):
                return nome
        vistos = []
        for e in range(1, MAX_ENTIDADE + 1):
            nome = self.abrir(str(e))
            if nome:
                vistos.append(f"{e}={nome}")
                if _e_do_orgao(nome, orgao):
                    return nome
        if not vistos:
            raise ConnectionError(f"{self.base}: nenhuma entidade de 1 a {MAX_ENTIDADE} abriu")
        raise SemConsulta(f"o portal não tem entidade de {'Câmara' if orgao == 'camara' else 'prefeitura'}: "
                          + "; ".join(vistos)[:200])

    def url(self, pagina: int, itens: dict) -> str:
        nomes = ",".join(itens).replace("[", "%5B").replace("]", "%5D")
        valores = ",".join(urllib.parse.quote(str(v), safe="") for v in itens.values())
        return f"{self.base}f?p={APP}:{pagina}:{self.sessao}::NO:RIR:{nomes}:{valores}"

    def folha_do_ano(self, ano: int) -> tuple[list[int], set[int]]:
        """(meses publicados no ano, anos que o seletor oferece)."""
        st, _, pag = self.s.pedir(self.url(7, {"P7_CONSULTA": 6, "INT_EXERCICIO": ano}))
        if st != 200:
            raise ConnectionError(f"folha por mês {ano}: {st}")
        if 'id="P7_EXERCICIO"' not in pag:
            raise SemConsulta("o portal não tem a folha de pagamento por mês (página 7)")
        self.intmes = self.intmes or "P70_INTMES" in pag
        return _meses_publicados(pag), _anos(pag)

    def buscar(self, ano: int, mes: int, termo: str) -> list[dict]:
        """As linhas do mês em que alguma coluna contém `termo`."""
        itens = {"INT_EXERCICIO": ano, "MES_CONSULTA": mes} | ({"P70_INTMES": mes} if self.intmes else {})
        itens |= {"COLUNA": "INTMES", "FILTRO": mes, "TIPO_LANCAMENTO": "", f"IR[{REGIAO}]_ROWFILTER": termo}
        st, _, pag = self.s.pedir(self.url(PAGINA, itens))
        if st != 200:
            raise ConnectionError(f"servidores de {ano}-{mes:02d}: {st}")
        if IDENTIFICACAO.search(pag):
            raise SemConsulta("o portal pede nome, CPF e e-mail de quem consulta antes de mostrar os servidores")
        if f'id="{REGIAO}' not in pag:
            raise SemConsulta(f"o portal não tem a lista de servidores do mês (página {PAGINA})")
        rotulo = re.search(r"Funcion.rios do M.s:\s*([A-Za-zÀ-ÿ]+)", _texto(pag))
        if rotulo and sem_acento(rotulo.group(1)) != MESES[mes - 1]:
            raise ConnectionError(f"o portal mostrou {rotulo.group(1)} em vez do mês {mes:02d}/{ano}")
        out = _tabela(pag)
        tot = _total(pag)
        primeira = pag
        while tot and tot[0] < tot[1]:
            pag = self._proxima(primeira, pag)
            novas = _tabela(pag)
            novo_tot = _total(pag)
            if not novas or not novo_tot or novo_tot[0] <= tot[0]:
                raise ConnectionError(f"a página seguinte do relatório não veio ({tot[0]} de {tot[1]})")
            out += novas
            tot = novo_tot
        return out

    def _proxima(self, primeira: str, pag: str) -> str:
        """A página seguinte do relatório: o mesmo pedido AJAX do botão "Próximo". A configuração do relatório e os
        campos da sessão vêm da página inteira (`primeira`); o botão, da última resposta (o AJAX só traz a tabela)."""
        ini = re.search(r'interactiveReport\((\{"regionId":"%s".*?\})\);' % REGIAO, primeira, re.S)
        prox = re.findall(r'<button[^>]*a-IRR-button--pagination[^>]*data-pagination="([^"]+)"', pag)
        if not ini or not prox:
            raise ConnectionError("o relatório tem mais linhas, mas não achei o botão de próxima página")
        cfg = json.loads(ini.group(1))
        itens = []
        for n in [x.strip().lstrip("#") for x in (cfg.get("pageItems") or "").split(",") if x.strip()]:
            v = _campo(primeira, n)
            if v is None:
                continue
            d = {"n": n, "v": v}
            ck = _checksum(primeira, n)
            if ck:
                d["ck"] = ck
            itens.append(d)
        form = {"p_flow_id": APP, "p_flow_step_id": str(PAGINA), "p_instance": self.sessao, "p_debug": "",
                "p_request": "PLUGIN=" + cfg["ajaxIdentifier"],
                "p_widget_name": "worksheet", "p_widget_mod": "ACTION", "p_widget_action": "PAGE",
                "p_widget_action_mod": html.unescape(prox[-1]),
                "x01": _campo(primeira, f"{REGIAO}_worksheet_id") or "", "x02": _campo(primeira, f"{REGIAO}_report_id") or "",
                "p_json": json.dumps({"pageItems": {"itemsToSubmit": itens,
                                                    "protected": _campo(primeira, "pPageItemsProtected") or "",
                                                    "rowVersion": "", "formRegionChecksums": []},
                                      "salt": _campo(primeira, "pSalt") or ""})}
        st, _, r = self.s.pedir(f"{self.base}wwv_flow.ajax?p_context={APP}:{PAGINA}:{self.sessao}", form)
        if st != 200 or "a-IRR-table" not in r:
            raise ConnectionError(f"próxima página do relatório: {st} {_texto(r)[:150]!r}")
        return r


def _sem_codigo(cargo: str) -> str:
    """O cargo sem o código do portal: "9999-PREFEITO MUNICIPAL", "150-Z - PREFEITO MUNICIPAL", "99999-VICE-PREFEITO"
    (aqui o hífen depois de VICE fica), "99-VEREADOR1"."""
    sem = re.sub(r"^\s*\d+(?:-[A-Z])?\s*-\s*", "", cargo)
    return re.sub(r"(?<=[A-Z])\d+\b", "", sem)   # "99-VEREADOR1" (Câmara de Mauá)


def _bruto(ln: dict) -> float | None:
    if ln["bruto"]:
        return _num(ln["bruto"])
    fixa, eventual = _num(ln["fixa"]), _num(ln["eventual"])
    return None if fixa is None else round(fixa + (eventual or 0), 2)


# "VEREADOR APOSENTADO", "VEREADOR(A) APOSENTADO(A)" (Campos do Jordão, Santo André): pensão de quem já foi
# vereador, não mandato.
APOSENTADO = re.compile(r"APOSENTAD|INATIV|PENSIONIST")

ANOS_PARA_TRAS = 5   # sem o seletor de exercício, quantos anos voltar procurando meses publicados


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, entidade = ler_link(orgao["link"])
    p = portal or Portal(base)
    nome_entidade = p.achar(orgao["orgao"], entidade)
    consulta = f"{base}f?p={APP}:7:::NO::P7_CONSULTA,ID_ENTIDADE:6,{p.entidade}"
    hoje = hoje or date.today()
    publicados: list[tuple[int, int]] = []
    out: list[Linha] = []
    cargos: set[str] = set()
    anos_portal: set[int] | None = None
    ano = hoje.year
    while len(publicados) < meses and ano > hoje.year - ANOS_PARA_TRAS:
        if anos_portal is not None and ano < min(anos_portal, default=ano + 1):
            break
        if anos_portal is None or ano in anos_portal:
            meses_ano, anos = p.folha_do_ano(ano)
            if anos_portal is None:
                anos_portal = anos
            publicados += [(ano, m) for m in meses_ano if (ano, m) <= (hoje.year, hoje.month)]
        ano -= 1
    publicados = publicados[:meses]
    for ano, mes in publicados:
        vistos: set = set()
        for termo in BUSCA_CARGOS:
            for ln in p.buscar(ano, mes, termo):
                cargo = ln["cargo"]
                m = None if APOSENTADO.search(sem_acento(cargo)) else mandato(_sem_codigo(cargo))
                chave = (ln["matricula"], ln["nome"], cargo)
                if not m or chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(cargo)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="gpmod",
                    mandato=m, nome=ln["nome"], cargo=cargo, competencia=f"{ano}-{mes:02d}",
                    bruto=_bruto(ln), liquido=_num(ln["liquido"]), situacao=ln["tipo"], fonte=consulta,
                    coletado_em=date.today().isoformat()))
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos)), "entidade": nome_entidade}
    return out, resumo
