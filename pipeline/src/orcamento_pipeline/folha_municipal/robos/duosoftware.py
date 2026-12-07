"""Robô da Duo Software (duosoftware.com.br): sites de prefeituras e Câmaras do Ceará (WordPress).

A Duo Software faz o site do órgão; a folha está no portal da JBS Sistemas (a contabilidade desses órgãos) ou de outra
empresa, e a página de transparência do site (a coluna `link` do orgaos.csv) tem o link. O robô procura nela, nesta
ordem (os itens de exercícios passados, com o ano ou "anteriores" no texto, não contam):

1. a folha do Governo Transparente (`folha.governotransparente.com.br/<código>`): `robos/governotransparente.py`;
2. o portal novo da JBS, o SICONT (`(j)bssistemasweb.com.br/portal-<ug>/`): lido aqui (abaixo);
3. o portal velho da JBS, o PortalBS (`bssistemasweb.com.br/PortalBS/despesa-pessoal.bs?ug=<UG>`): lido aqui;
4. o portal da S&S (`sstransparenciamunicipal.net...?entcod=N`): `robos/sstransparencia.py`.

SICONT (PrimeFaces): a página `execucao/gastos-pessoais/` tem um filtro de Data Inicial e Data Final e uma tabela com
Matrícula, Servidor, Lotação, Cargo ("111250 - PREFEITO", "111120 - VEREADOR"), Referência ("OUTUBRO DE 2026"),
Proventos, Descontos, Vl. Líq. e Situação. Um pedido AJAX do botão "Buscar" com o período inteiro (os meses pedidos e mais seis) e a busca
"PREFEIT" (na prefeitura) ou vazia (na Câmara) traz a primeira página; as outras vêm pela paginação da tabela. Os ids dos
campos (`j_idtNNN`) são lidos da página. Na Câmara, a JBS lança parte dos vereadores com o código de cargo
"111255 - VICE-PREFEITO" (Câmara de Abaiara, Câmara de Penaforte): a Câmara não paga vice-prefeito, então ali o cargo
de prefeito ou vice conta como vereador, com o cargo do portal anotado.

PortalBS (PrimeFaces, ISO-8859-1): `despesa-pessoal.bs?ug=<UG>&ano=<AAAA>` mostra um mês (o select `competencia`, com
o nome do mês) e a tabela com Matrícula, Servidor, Referência (AAAAMM), Vínculo ("CARGO ELETIVO"), Cargo/Função,
Situação, Proventos, Descontos e Líquido. A troca do mês é um pedido AJAX do select. Na Câmara, quem tem o vínculo
"CARGO ELETIVO" é vereador (o presidente vem com o cargo "PRESIDENTE"). Mês sem folha vem com uma linha zerada.

Fica `sem-consulta` o órgão cuja página de transparência não tem nenhum desses links (ou tem só os de anos passados).
As linhas saem com `empresa="duosoftware"`.
"""

from __future__ import annotations

import calendar
import html
import re
from datetime import date
from urllib.parse import parse_qs, urljoin, urlsplit

from ..comum import Linha, SemConsulta, mandato, sem_acento
from . import governotransparente, sstransparencia
from ._mensal import Sessao, antes, percorrer
from ._repasse import host, links, repassar

EMPRESAS = ("outra:duosoftware.com.br",)
EMPRESA = "duosoftware"
FOLGA = 6        # meses a mais pedidos ao SICONT, além dos `meses`, para os últimos ainda sem folha
TEMPO_SICONT = 300  # segundos: a busca do SICONT com o período inteiro leva minutos numa prefeitura grande
POR_PAGINA = 50   # a do seletor da tabela; com outro número a paginação de uma busca grande cai na página de erro
MESES = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO")
_PASSADO = re.compile(r"\b(19|20)\d\d\b|ANTERIOR")
_AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}
_SICONT = re.compile(r"^(?:www\.)?(j?bssistemasweb\.com\.br)$")
_PORTAL = re.compile(r"/(portal-[a-z]\d+[\w-]*)", re.I)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _celulas(linha: str) -> list[str]:
    return [_texto(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", linha, re.S)]


def _viewstate(pagina: str) -> str:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', pagina) or \
        re.search(r'id="[^"]*javax\.faces\.ViewState[^"]*"[^>]*><!\[CDATA\[(.*?)\]\]>', pagina, re.S)
    if not m:
        raise ConnectionError("a página não trouxe o ViewState do JSF")
    return html.unescape(m.group(1))


# --- o link na página de transparência do site ---

def destino(pagina: str, base: str) -> tuple[str, str] | None:
    """(tipo, url) do portal da folha: governo-transparente, sicont, portalbs ou sstransparencia."""
    achados: dict[str, str] = {}
    for txt, url in links(pagina, base):
        if _PASSADO.search(sem_acento(txt)):
            continue
        h, p = host(url), urlsplit(url)
        if h == "folha.governotransparente.com.br" and re.search(r"/\d{6,}", p.path):
            achados.setdefault("governo-transparente", url)
        elif _SICONT.match(h) and (m := _PORTAL.search(p.path)):
            achados.setdefault("sicont", f"https://{_SICONT.match(h).group(1)}/{m.group(1).lower()}")
        elif _SICONT.match(h) and "despesa-pessoal.bs" in p.path and parse_qs(p.query).get("ug"):
            achados.setdefault("portalbs", parse_qs(p.query)["ug"][0].upper())
        elif "sstransparenciamunicipal" in h and "entcod=" in p.query:
            achados.setdefault("sstransparencia", url)
    for tipo in ("governo-transparente", "sicont", "portalbs", "sstransparencia"):
        if tipo in achados:
            return tipo, achados[tipo]
    return None


# --- SICONT ---

def _campos_sicont(pagina: str) -> dict:
    """Os nomes dos campos do formulário: as duas datas, o botão Buscar, a busca e a tabela."""
    datas = re.findall(r'<input id="(formGastosPessoais:[^"]+)"[^>]*placeholder="__/__/____"', pagina)
    buscar = re.search(r'<button id="(formGastosPessoais:[^"]+)"[^>]*>(?:(?!</button>).)*Buscar', pagina, re.S)
    tabela = re.search(r'id="(formGastosPessoais:dt\w+)"', pagina)
    if len(datas) < 2 or not buscar or not tabela:
        raise ConnectionError("a página de gastos com pessoal do SICONT mudou: não achei as datas, o Buscar ou a tabela")
    return {"ini": datas[0], "fim": datas[1], "buscar": buscar.group(1), "tabela": tabela.group(1)}


def _linhas_sicont(resposta: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b[^>]*data-ri=[^>]*>(.*?)</tr>", resposta, re.S):
        c = _celulas(tr)
        if len(c) < 9:
            continue
        # Matrícula, Servidor, Lotação, Cargo, Referência, Proventos, Descontos, Vl. Líq., Situação
        out.append({"nome": c[1], "cargo": c[3], "referencia": c[4], "bruto": c[5], "liquido": c[7],
                    "situacao": c[8]})
    return out


def competencia(referencia: str) -> tuple[int, int] | None:
    """'OUTUBRO DE 2026' ou '202610' → (2026, 10)."""
    r = sem_acento(referencia or "")
    if m := re.fullmatch(r"\s*((?:19|20)\d\d)(0[1-9]|1[0-2])\s*", r):
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"\b([A-Z]+)\b\D*((?:19|20)\d\d)", r)
    if m and m.group(1) in MESES:
        return int(m.group(2)), MESES.index(m.group(1)) + 1
    return None


def _ajax(s: Sessao, url: str, form: dict, tabela: str) -> str:
    """Um pedido AJAX do JSF; a resposta tem de trazer a tabela (o portal manda os erros como redirect a 500.xhtml)."""
    r = s.texto(url, form, cabecalhos=_AJAX)
    if tabela not in r:
        erro = re.search(r'<redirect url="([^"]+)"', r)
        raise ConnectionError(f"{url}: o SICONT não devolveu a tabela"
                              + (f" (mandou para {erro.group(1)})" if erro else f": {r[:120]!r}"))
    return r


def folha_sicont(s: Sessao, portal: str, ini: date, fim: date, busca: str) -> list[dict]:
    """Todas as linhas do período (com a busca), página a página."""
    url = portal + "/execucao/gastos-pessoais/"
    pagina = s.texto(url)
    f = _campos_sicont(pagina)
    acao = re.search(r'<form id="formGastosPessoais"[^>]*action="([^"]+)"', pagina)
    post = urljoin(url, html.unescape(acao.group(1))) if acao else url + "index.xhtml"
    vs = _viewstate(pagina)
    filtro = {"formGastosPessoais": "formGastosPessoais", f["ini"]: ini.strftime("%d/%m/%Y"),
              f["fim"]: fim.strftime("%d/%m/%Y"), "formGastosPessoais:search": busca}
    t = f["tabela"]
    r = _ajax(s, post, {"javax.faces.partial.ajax": "true", "javax.faces.source": f["buscar"],
                        "javax.faces.partial.execute": "@all", "javax.faces.partial.render": t,
                        f["buscar"]: f["buscar"], "formGastosPessoais:panelFiltro_collapsed": "false",
                        t + "_rppDD": str(POR_PAGINA), **filtro, "javax.faces.ViewState": vs}, t)
    # A resposta do Buscar traz só a 1ª página no tamanho padrão da tabela (7 linhas) e o total (rowCount); as
    # linhas vêm todas pela paginação, de 50 em 50, desde o começo.
    total = int(m.group(1)) if (m := re.search(r"rowCount:(\d+)", r)) else None
    out: list[dict] = []
    primeiro = 0
    while total is None or primeiro < total:
        r = _ajax(s, post, {"javax.faces.partial.ajax": "true", "javax.faces.source": t,
                            "javax.faces.partial.execute": t, "javax.faces.partial.render": t, t: t,
                            t + "_pagination": "true", t + "_first": str(primeiro), t + "_rows": str(POR_PAGINA),
                            t + "_skipChildren": "true", t + "_encodeFeature": "true",
                            **filtro, "javax.faces.ViewState": vs}, t)
        regs = _linhas_sicont(r)
        out += regs
        primeiro += POR_PAGINA
        if len(regs) < POR_PAGINA:
            break
    return out


# --- PortalBS ---

def _linhas_portalbs(resposta: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", resposta, re.S):
        c = _celulas(tr)
        if len(c) < 9 or not c[1] or c[1].upper() in ("N/A", "-"):
            continue
        # Matrícula, Servidor, Referência, Vínculo, Cargo/Função, Situação, Proventos, Descontos, Líquido
        out.append({"nome": c[1], "referencia": c[2], "vinculo": c[3], "cargo": c[4], "situacao": c[5],
                    "bruto": c[6], "liquido": c[8]})
    return out


class PortalBS:
    BASE = "https://bssistemasweb.com.br/PortalBS/despesa-pessoal.bs"

    def __init__(self, s: Sessao, ug: str):
        self.s, self.ug, self._ano, self._form = s, ug, None, None

    def _abrir(self, ano: int) -> None:
        url = f"{self.BASE}?ug={self.ug}&ano={ano}"
        st, _, corpo = self.s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        pagina = corpo.decode("latin-1")
        acao = re.search(r'<form id="formEmpenhos"[^>]*action="([^"]+)"', pagina)
        if not acao:
            raise ConnectionError(f"{url}: a página não tem o formulário da despesa de pessoal")
        self._ano, self._form = ano, (urljoin(url, html.unescape(acao.group(1))), _viewstate(pagina))

    def mes(self, ano: int, mes: int) -> list[dict]:
        if self._ano != ano:
            self._abrir(ano)
        post, vs = self._form
        st, _, corpo = self.s.pedir(post, {
            "javax.faces.partial.ajax": "true", "javax.faces.source": "competencia",
            "javax.faces.partial.execute": "competencia", "javax.faces.partial.render": "dtEmpenhos pesquisa",
            "javax.faces.behavior.event": "change", "javax.faces.partial.event": "change",
            "formEmpenhos": "formEmpenhos", "competencia": MESES[mes - 1], "competenciaExercicio": str(ano),
            "pesquisa": "", "javax.faces.ViewState": vs}, cabecalhos=_AJAX)
        if st >= 400:
            raise ConnectionError(f"{post}: {st}")
        regs = _linhas_portalbs(corpo.decode("latin-1"))
        return [r for r in regs if competencia(r["referencia"]) in (None, (ano, mes))]


# --- os cargos ---

def ajustar(regs: list[dict], orgao: str) -> list[dict]:
    """Na Câmara, o código de prefeito/vice (SICONT) e o vínculo de cargo eletivo (PortalBS) são de vereador."""
    if orgao != "camara":
        return regs
    out = []
    for r in regs:
        cargo = r.get("cargo") or ""
        m = mandato(cargo)
        eletivo = "ELETIVO" in sem_acento(r.get("vinculo") or "")
        if m in ("prefeito", "vice-prefeito") or (eletivo and m != "vereador"):
            r = {**r, "cargo": f"VEREADOR (no portal: {cargo})"}
        out.append(r)
    return out


def coletar_sicont(orgao: dict, meses: int, s: Sessao, portal: str, hoje: date | None = None
                   ) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    volta = meses + FOLGA
    ano, mes = hoje.year, hoje.month
    for _ in range(volta - 1):
        ano, mes = antes(ano, mes)
    ini = date(ano, mes, 1)
    fim = date(hoje.year, hoje.month, calendar.monthrange(hoje.year, hoje.month)[1])
    busca = "PREFEIT" if orgao["orgao"] == "prefeitura" else ""
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for r in ajustar(folha_sicont(s, portal, ini, fim, busca), orgao["orgao"]):
        if c := competencia(r["referencia"]):
            por_mes.setdefault(c, []).append(r)
    fonte = portal + "/execucao/gastos-pessoais/"
    return percorrer(orgao, EMPRESA, fonte, meses, lambda a, m: por_mes.get((a, m)), hoje=hoje, volta=volta)


def coletar_portalbs(orgao: dict, meses: int, s: Sessao, ug: str, hoje: date | None = None
                     ) -> tuple[list[Linha], dict]:
    p = PortalBS(s, ug)
    fonte = f"{PortalBS.BASE}?ug={ug}"
    return percorrer(orgao, EMPRESA, fonte, meses, lambda a, m: ajustar(p.mes(a, m), orgao["orgao"]), hoje=hoje)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo portal que a página de transparência indica."""
    sessao = s or Sessao(tempo=60)
    robos = robos or {"governo-transparente": (governotransparente.coletar, "Governo Transparente"),
                      "sstransparencia": (sstransparencia.coletar, "S&S Transparência")}
    link = orgao.get("link") or orgao.get("site") or ""
    pagina = sessao.texto(link)
    achado = destino(pagina, link)
    if not achado:
        raise SemConsulta(f"a página de transparência ({link}) não tem link para a folha do ano corrente "
                          "(nem SICONT/PortalBS da JBS, nem Governo Transparente, nem S&S)")
    tipo, alvo = achado
    if tipo == "sicont":
        return coletar_sicont(orgao, meses, s or Sessao(tempo=TEMPO_SICONT), alvo)
    if tipo == "portalbs":
        return coletar_portalbs(orgao, meses, sessao, alvo)
    coletar_destino, nome = robos[tipo]
    return repassar(orgao, meses, alvo, coletar_destino, nome, EMPRESA)
