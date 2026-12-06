"""Robô da página de folha `<site>/public/folha/index.php`, achada em 06/12/2026 na Prefeitura de Limoeiro de Anadia
(AL), cujo site a mostra numa moldura em "Folha de Pagamentos".

Sem captcha nem login. A página é uma tabela só (DataTables, montada no navegador) com a folha do ano inteiro:
Funcionário(a), CPF (mascarado), Regime, Cargo, Secretaria, Bruto, Descontos, Líquido, Mês (por extenso) e Ano. O
nome e o cargo vêm cortados no texto e inteiros no atributo `title` da célula. O ano é escolhido no `<select
name="select_pasta">`, que reenvia a página por POST (`select_pasta=AAAA`). A coluna do CPF nunca é lida.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("publicfolha",)
CAMINHO = "/public/folha/index.php"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
# colunas da tabela; a 1 (CPF) é pulada
_NOME, _REGIME, _CARGO, _BRUTO, _LIQUIDO, _MES, _ANO = 0, 2, 3, 5, 7, 8, 9


def _celula(attr: str, conteudo: str) -> str:
    m = re.search(r'title="([^"]*)"', attr)
    return re.sub(r"\s+", " ", html.unescape(m.group(1) if m else re.sub(r"<[^>]+>", "", conteudo))).strip()


def anos(pagina: str) -> list[int]:
    i = pagina.find('name="select_pasta"')
    return sorted({int(a) for a in re.findall(r'<option value="(\d{4})"', pagina[i:pagina.find("</select>", i)])},
                  reverse=True) if i >= 0 else []


def ler(pagina: str) -> dict[tuple[int, int], list[dict]]:
    """{(ano, mês): [linhas]} da tabela da página."""
    corpo = pagina[pagina.find("<tbody"):]
    out: dict[tuple[int, int], list[dict]] = {}
    for tr in re.findall(r"<tr>(.*?)</tr>", corpo, re.S):
        tds = re.findall(r"<td([^>]*)>(.*?)</td>", tr, re.S)
        if len(tds) != 10:
            continue
        c = {i: _celula(*tds[i]) for i in (_NOME, _REGIME, _CARGO, _BRUTO, _LIQUIDO, _MES, _ANO)}
        mes = sem_acento(c[_MES]).strip()
        if mes not in MESES or not c[_ANO].isdigit():
            continue
        out.setdefault((int(c[_ANO]), MESES.index(mes) + 1), []).append(
            {"nome": c[_NOME], "cargo": c[_CARGO], "bruto": c[_BRUTO], "liquido": c[_LIQUIDO],
             "situacao": c[_REGIME]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')!r}")
    url = f"{u.scheme or 'https'}://{u.netloc}{CAMINHO}"
    s = s or Sessao(pausa=1, tempo=120)
    primeira = s.texto(url)
    publicados = anos(primeira)
    if not publicados:
        raise SemConsulta(f"{url} não tem a folha por ano")
    por_ano: dict[int, dict] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in publicados:
            return []
        if ano not in por_ano:
            por_ano[ano] = ler(s.texto(url, {"select_pasta": str(ano)}))
        return por_ano[ano].get((ano, mes), [])

    return percorrer(orgao, EMPRESAS[0], url, meses, buscar, hoje=hoje)
