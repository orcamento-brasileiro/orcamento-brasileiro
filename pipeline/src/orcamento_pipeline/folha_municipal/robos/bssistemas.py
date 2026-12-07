"""Robô do portal da JBS Sistemas (bssistemasweb.com.br/portal-pNNN-n), visto em 07/12/2026 na Prefeitura de
Penaforte (CE).

O portal é JSF/PrimeFaces, sem captcha e sem login. A tela "Gastos com pessoal"
(`/portal-p133-n/execucao/gastos-pessoais/?ug=999999999`) abre com a entidade na sessão (ug=999999999 prefeitura,
999999998 Câmara, no seletor de entidade da página) e mostra a folha de um mês, 7 linhas por página. O robô faz o que o
navegador faz:
1. GET da tela: cookie da sessão, `javax.faces.ViewState` e os nomes dos campos "Data Inicial", "Data Final" e do
   botão "Buscar" do formulário `formGastosPessoais`.
2. POST ajax do botão "Buscar" com o primeiro e o último dia do mês (01/10/2026 a 31/10/2026): a resposta diz
   quantas linhas há (`rowCount`), 0 no mês sem folha.
3. POST ajax da paginação da tabela (`dtGastosPessoais_pagination=true`, `_first=0`, `_rows=<rowCount>`): todas as
   linhas do mês de uma vez. A paginação usa o filtro guardado na sessão pelo passo 2.
Se o servidor manda para a página de erro (`500.xhtml`), o robô abre outra sessão e tenta mais uma vez.

Colunas: matrícula, servidor, lotação, cargo (com o código CBO: "111250 - PREFEITO", "111255 - VICE-PREFEITO"),
referência ("OUTUBRO DE 2026"), proventos (bruto), descontos, líquido e situação. A matrícula não é guardada. Na
prefeitura, a lista também traz gente com lotação "Camara Municipal" (em 12/2025, um "VICE-PREFEITO" da Câmara): essas
linhas ficam de fora, porque são da Câmara.
"""

from __future__ import annotations

import calendar
import html
import re
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("outra:bssistemasweb.com.br",)
RAIZ = "https://bssistemasweb.com.br"
UG = {"prefeitura": "999999999", "camara": "999999998"}
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
FORM = "formGastosPessoais"
TABELA = FORM + ":dtGastosPessoais"


def portal(link: str) -> str:
    """'https://bssistemasweb.com.br/portal-p133-n/execucao/...' -> 'portal-p133-n'."""
    m = re.search(r"bssistemasweb\.com\.br/(portal-p\d+[\w-]*?)(?:/|$|\?)", link or "")
    if not m:
        raise SemConsulta(f"o link não diz o portal da JBS Sistemas: {link}")
    return m.group(1)


def ug_do_link(link: str) -> str | None:
    m = re.search(r"[?&]ug=(\d+)", link or "")
    return m.group(1) if m else None


def _eh_camara(nome: str) -> bool:
    return bool(re.search(r"\bCAMARA\b|LEGISLATIV", sem_acento(nome)))


def ler_tela(pagina: str) -> dict:
    """ViewState, campos de data, botão Buscar e a entidade escolhida na tela."""
    vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', pagina)
    i = pagina.find(f'<form id="{FORM}"')
    if not vs or i < 0:
        raise SemConsulta("a tela de gastos com pessoal da JBS Sistemas não tem o formulário da folha")
    form = pagina[i:]
    datas = re.findall(r'<input id="(%s:[^"]+)"[^>]*placeholder="__/__/____"' % FORM, form)
    buscar = re.search(r'<button id="(%s:[^"]+)"[^>]*>(?:(?!</button>).)*?>\s*Buscar\s*<' % FORM, form, re.S)
    if len(datas) < 2 or not buscar:
        raise SemConsulta("a tela de gastos com pessoal da JBS Sistemas não tem o filtro por data")
    sel = re.search(r'<option value="(9\d{8})" selected="selected">([^<]+)', pagina)
    entidades = re.findall(r'<option value="(9\d{8})"[^>]*>([^<]+)', pagina)
    return {"viewstate": html.unescape(vs.group(1)), "inicio": datas[0], "fim": datas[1], "buscar": buscar.group(1),
            "ug": sel.group(1) if sel else "", "entidade": html.unescape(sel.group(2)).strip() if sel else "",
            "entidades": {v: html.unescape(n).strip() for v, n in entidades}}


def linhas_da_tabela(resposta: str) -> list[list[str]]:
    out = []
    for tr in re.findall(r'<tr[^>]*data-ri="\d+"[^>]*>(.*?)</tr>', resposta, re.S):
        out.append([texto(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)])
    return out


def registros(linhas: list[list[str]], ano: int, mes: int, orgao: str) -> list[dict]:
    """As pessoas do mês ({nome, cargo, bruto, liquido, situacao}); na prefeitura, sem as da Câmara."""
    ref = f"{MESES[mes - 1]} DE {ano}"
    out = []
    for c in linhas:
        if len(c) < 9:
            continue
        _mat, nome, lotacao, cargo, referencia, proventos, _desc, liquido, situacao = c[:9]
        if sem_acento(referencia).strip() != ref:
            continue
        if orgao == "prefeitura" and _eh_camara(lotacao):
            continue
        out.append({"nome": nome, "cargo": cargo, "bruto": proventos, "liquido": liquido, "situacao": situacao})
    return out


class ErroDeSessao(Exception):
    """O JSF mandou para a página de erro (sessão perdida ou estado da tabela trocado)."""


class Bssistemas:
    def __init__(self, link: str, orgao: str, s: Sessao | None = None):
        self.portal = portal(link)
        self.orgao = orgao
        self.ug = ug_do_link(link) or UG[orgao]
        self.nova_sessao = (lambda: Sessao(pausa=0.6, tempo=90)) if s is None else (lambda: s)
        self.s = self.nova_sessao()
        self.tela: dict = {}

    @property
    def url_tela(self) -> str:
        return f"{RAIZ}/{self.portal}/execucao/gastos-pessoais/?ug={self.ug}"

    @property
    def url_post(self) -> str:
        return f"{RAIZ}/{self.portal}/execucao/gastos-pessoais/index.xhtml"

    def abrir(self) -> dict:
        st, _, corpo = self.s.pedir(self.url_tela)
        if st == 404:
            raise SemConsulta(f"a JBS Sistemas não tem o portal {self.portal} ({self.url_tela} dá 404)")
        if st >= 400:
            raise ConnectionError(f"{self.url_tela}: {st}")
        self.tela = ler_tela(corpo.decode("utf-8", "replace"))
        return self.tela

    def achar(self) -> None:
        """Abre a tela e confere que a entidade é o órgão (troca de ug se o link apontar para a outra)."""
        t = self.abrir()
        if t["entidade"] and _eh_camara(t["entidade"]) != (self.orgao == "camara"):
            outra = [v for v, n in t["entidades"].items() if _eh_camara(n) == (self.orgao == "camara")]
            if not outra:
                raise SemConsulta(f"o portal {self.portal} não tem a entidade do órgão ({t['entidade']})")
            self.ug = outra[0]
            t = self.abrir()
            if _eh_camara(t["entidade"]) != (self.orgao == "camara"):
                raise SemConsulta(f"o portal {self.portal} não abriu a entidade do órgão ({t['entidade']})")

    def _ajax(self, form: dict) -> str:
        st, _, corpo = self.s.pedir(self.url_post, form | {"javax.faces.ViewState": self.tela["viewstate"]},
                                    cabecalhos={"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{self.url_post}: {st}")
        r = corpo.decode("utf-8", "replace")
        if "<redirect" in r[:500] or "<partial-response" not in r[:500]:
            raise ErroDeSessao(r[:200])
        return r

    def _mes(self, ano: int, mes: int) -> list[list[str]]:
        t = self.tela
        datas = {FORM: FORM, t["inicio"]: f"01/{mes:02d}/{ano}",
                 t["fim"]: f"{calendar.monthrange(ano, mes)[1]:02d}/{mes:02d}/{ano}", FORM + ":search": ""}
        r = self._ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": t["buscar"],
                        "javax.faces.partial.execute": "@all", "javax.faces.partial.render": TABELA,
                        t["buscar"]: t["buscar"]} | datas)
        n = re.search(r"rowCount:(\d+)", r)
        if not n:
            raise ErroDeSessao("a busca não disse quantas linhas há")
        total = int(n.group(1))
        if total == 0:
            return []
        r = self._ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": TABELA,
                        "javax.faces.partial.execute": TABELA, "javax.faces.partial.render": TABELA, TABELA: TABELA,
                        TABELA + "_pagination": "true", TABELA + "_first": "0", TABELA + "_rows": str(total),
                        TABELA + "_encodeFeature": "true"} | datas)
        linhas = linhas_da_tabela(r)
        if len(linhas) != total:
            raise ErroDeSessao(f"a paginação trouxe {len(linhas)} de {total} linhas")
        return linhas

    def folha(self, ano: int, mes: int) -> list[list[str]]:
        try:
            return self._mes(ano, mes)
        except ErroDeSessao:
            self.s = self.nova_sessao()   # sessão nova e mais uma tentativa
            self.abrir()
            try:
                return self._mes(ano, mes)
            except ErroDeSessao as e:
                raise ConnectionError(f"{self.url_tela} {ano}-{mes:02d}: o portal mandou para a página de erro "
                                      f"({e})") from None


def coletar(orgao: dict, meses: int, b: Bssistemas | None = None, hoje: date | None = None) -> tuple[list, dict]:
    b = b or Bssistemas(orgao.get("link") or "", orgao["orgao"])
    b.achar()
    fonte = b.url_tela
    return percorrer(orgao, EMPRESAS[0], fonte, meses,
                     lambda ano, mes: registros(b.folha(ano, mes), ano, mes, orgao["orgao"]), hoje=hoje)
