"""Robô do portal próprio da Prefeitura de Franca (SP): www.franca.sp.gov.br/portal-transparencia.

A página "Servidores - Remuneração" (`paginas/publica/servidores.xhtml`) é JSF/PrimeFaces, sem captcha nem login
(achado em 05/12/2026). Tudo vai por POSTs AJAX na própria página, com o `javax.faces.ViewState` dela:
1. escolher o ano (`javax.faces.source=formFiltro:cbmAno:cmbInput`, evento change) libera o mês;
2. escolher o mês (`formFiltro:cmbMes:cmbInput`) devolve o painel de cargos do mês (`formFiltro:pnlCargo`), um
   `<select>` com o código de cada cargo (PREFEITO = 304 e VICE-PREFEITO = 354 em 10/2026);
3. o botão Pesquisar (`formFiltro:j_idt120`, `partial.execute=@all`) com ano, mês e cargo devolve a tabela
   `formFiltro:tblRemuneracaoServidores`: Matrícula, Nome, Cargo, Salário base, Total vencimentos, Total descontos
   e Total líquido. O robô pede só os cargos de prefeito e vice. A matrícula não é guardada.
   Uma segunda pesquisa na mesma página repete o resultado da primeira: cada cargo é pedido numa página nova.
"Total vencimentos" vira o bruto e "Total líquido" o líquido.
O servidor manda o certificado sem o intermediário (Certum DV TLS G2 R39): como os dados são públicos e só vão os
filtros, o robô não confere o certificado (como fiorilli e aos).
A Câmara tem site próprio (franca.sp.leg.br), que não é este robô.
"""

from __future__ import annotations

import html
import re
import ssl
import urllib.request

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("franca",)
URL = "https://www.franca.sp.gov.br/portal-transparencia/paginas/publica/servidores.xhtml"
_SSL = ssl.create_default_context()
_SSL.check_hostname = False
_SSL.verify_mode = ssl.CERT_NONE


class SessaoSemCadeia(Sessao):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=_SSL))


def viewstate(pagina: str) -> str | None:
    m = (re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]*)"', pagina)
         or re.search(r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[([^\]]*)\]\]>', pagina))
    return html.unescape(m.group(1)) if m else None


def botao(pagina: str) -> str | None:
    m = re.search(r'<button id="(formFiltro:[^"]+)"[^>]*type="submit"', pagina)
    return m.group(1) if m else None


def cargos(parcial: str) -> list[str]:
    sel = re.search(r'<select[^>]*id="formFiltro:cmbCargo:cmbInput_input".*?</select>', parcial, re.S)
    if not sel:
        return []
    return [v for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', sel.group(0))
            if v and mandato(html.unescape(t)) in ("prefeito", "vice-prefeito")]


def ler(parcial: str) -> list[dict]:
    i = parcial.find('id="formFiltro:tblRemuneracaoServidores"')
    if i < 0:
        return []
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", parcial[i:], re.S):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) >= 8 and c[2]:
            out.append({"nome": c[2], "cargo": c[3], "bruto": c[5], "liquido": c[7]})
    return out


class Consulta:
    def __init__(self, s):
        self.s = s

    def ajax(self, campos: dict) -> str:
        r = self.s.texto(URL, {"javax.faces.partial.ajax": "true"} | campos | {"javax.faces.ViewState": self.vs},
                         cabecalhos={"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"})
        self.vs = viewstate(r) or self.vs
        return r

    def preparar(self, ano: int, mes: int) -> tuple[str, dict, list[str]]:
        """Abre a página e escolhe ano e mês: (botão Pesquisar, campos de ano e mês, códigos dos cargos de mandato)."""
        pagina = self.s.texto(URL)
        self.vs, bt = viewstate(pagina), botao(pagina)
        if not self.vs or not bt:
            raise SemConsulta("a página de remuneração de Franca não trouxe o formulário de pesquisa")
        anomes = {"formFiltro": "formFiltro", "formFiltro:cbmAno:cmbInput_focus": "",
                  "formFiltro:cbmAno:cmbInput_input": str(ano)}
        self.ajax({"javax.faces.source": "formFiltro:cbmAno:cmbInput",
                   "javax.faces.partial.execute": "formFiltro:cbmAno:cmbInput",
                   "javax.faces.partial.render": "formFiltro:outMes formFiltro:pnlCargo",
                   "javax.faces.behavior.event": "change", "javax.faces.partial.event": "change"}
                  | anomes | {"formFiltro:txtNome:txtInput": ""})
        anomes |= {"formFiltro:cmbMes:cmbInput_focus": "", "formFiltro:cmbMes:cmbInput_input": str(mes)}
        r = self.ajax({"javax.faces.source": "formFiltro:cmbMes:cmbInput",
                       "javax.faces.partial.execute": "formFiltro:pnlAnoMes",
                       "javax.faces.partial.render": "formFiltro:pnlCargo",
                       "javax.faces.behavior.event": "change", "javax.faces.partial.event": "change"}
                      | anomes | {"formFiltro:txtNome:txtInput": ""})
        return bt, anomes, cargos(r)

    def mes(self, ano: int, mes: int) -> list[dict]:
        """Uma pesquisa por cargo, cada uma numa página nova: na mesma página a segunda pesquisa repete a primeira."""
        out, pendentes, primeira = [], None, True
        while primeira or pendentes:
            bt, anomes, codigos = self.preparar(ano, mes)
            if primeira:
                pendentes, primeira = list(codigos), False
            if not pendentes:
                break
            cod = pendentes.pop(0)
            out += ler(self.ajax({"javax.faces.source": bt, "javax.faces.partial.execute": "@all",
                                  "javax.faces.partial.render": "formFiltro", bt: bt}
                                 | anomes | {"formFiltro:cmbCargo:cmbInput_focus": "",
                                             "formFiltro:cmbCargo:cmbInput_input": cod,
                                             "formFiltro:txtNome:txtInput": ""}))
        return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Franca não tem a folha da Câmara")
    c = Consulta(s or SessaoSemCadeia(tempo=120))
    return percorrer(orgao, "franca", URL, meses, c.mes, hoje=hoje)
