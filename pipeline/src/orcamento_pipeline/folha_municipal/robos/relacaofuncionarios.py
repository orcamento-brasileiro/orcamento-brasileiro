"""Robô da página ASP.NET "Relação de Funcionários" da Prefeitura de Além Paraíba (MG), achada em 06/12/2026 no lote
G2 (http://45.65.205.114:82/).

Sem captcha nem login. A página tem um formulário com mês, ano, categoria e nome; o robô faz o "post de volta" do
ASP.NET (com __VIEWSTATE e __EVENTVALIDATION da resposta anterior) com a categoria AGENTES, onde ficam prefeito e
vice. A tabela traz nome (abreviado, "Paulo H. M. Goldstein"), cargo, admissão, carga horária, categoria, lotação,
remuneração, desconto e líquido. O bruto é a remuneração.
"""

from __future__ import annotations

import html
import re

from ._mensal import Sessao, percorrer

EMPRESAS = ("relacao-funcionarios",)
_CAMPO = re.compile(r'<input[^>]*name="(__[A-Z]+)"[^>]*value="([^"]*)"')
_TABELA = re.compile(r'id="MainContent_gvResultados".*?</table>', re.S)
_LINHA = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CEL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def ocultos(pagina: str) -> dict:
    return {k: html.unescape(v) for k, v in _CAMPO.findall(pagina)}


def ler(pagina: str) -> list[dict]:
    t = _TABELA.search(pagina)
    out = []
    for tr in _LINHA.findall(t.group(0) if t else ""):
        c = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in _CEL.findall(tr)]
        if len(c) >= 9:
            out.append({"nome": c[0], "cargo": c[1], "bruto": c[6], "liquido": c[8]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=1.0, tempo=90)
    link = (orgao.get("link") or "").strip()
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    estado = {"pagina": corpo.decode("utf-8", "replace")}

    def buscar(ano, mes):
        form = ocultos(estado["pagina"]) | {
            "__EVENTTARGET": "", "__EVENTARGUMENT": "", "ctl00$MainContent$txtMes": str(mes),
            "ctl00$MainContent$txtAno": str(ano), "ctl00$MainContent$ddlCategoria": "AGENTES",
            "ctl00$MainContent$txtNome": "", "ctl00$MainContent$btnFiltrar": "Filtrar"}
        st, _, corpo = s.pedir(link, form=form)
        if st >= 400:
            raise ConnectionError(f"{link} ({mes:02d}/{ano}): {st}")
        estado["pagina"] = corpo.decode("utf-8", "replace")
        return ler(estado["pagina"])

    return percorrer(orgao, "relacao-funcionarios", link, meses, buscar)
