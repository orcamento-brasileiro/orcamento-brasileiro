"""Robô dos sites de Câmara da DocXpert (docxpert.com.br), achado em 06/12/2026 na Câmara de Barcarena (PA):
barcarena.pa.leg.br/pg-folhapag2.php ("Remuneração Nominal").

Sem captcha nem login. A página chama por AJAX `buscaRemuneracao.php?ano=AAAA&mes=MM&nome=` (o 13º é outra URL,
`buscaRemunera13.php`, que o robô não pede) e põe na tela a tabela que volta: na primeira coluna o nome e, embaixo,
o cargo (`Nome<br><span>VEREADOR</span>`), depois Sal Bruto, Sal Base, Total Vantagens, Total Descontos e Saldo
Líquido (há uma coluna comentada no HTML, que o robô tira antes de ler). Mês ainda não publicado volta só o
cabeçalho. Não há filtro de cargo: o mês vem todo (uns 400 nomes) e só os cargos de mandato ficam.
"""

from __future__ import annotations

import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("docxpert",)


def ler(pagina: str) -> list[dict]:
    pagina = re.sub(r"<!--.*?-->", "", pagina, flags=re.S)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
        if len(tds) != 6:
            continue
        partes = re.split(r"<br\s*/?>", tds[0], maxsplit=1, flags=re.I)
        nome, cargo = texto(partes[0]), texto(partes[1]) if len(partes) > 1 else ""
        if nome and re.search(r"\d", texto(tds[1])):
            out.append({"nome": nome, "cargo": cargo, "bruto": texto(tds[1]), "liquido": texto(tds[5])})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("os sites da DocXpert vistos são de Câmaras")
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    url = f"{u.scheme or 'https'}://{u.netloc}/buscaRemuneracao.php"
    pagina = f"{u.scheme or 'https'}://{u.netloc}/pg-folhapag2.php"
    s = s or Sessao(pausa=0.5, tempo=60)

    def buscar(ano: int, mes: int) -> list[dict]:
        st, _, corpo = s.pedir(f"{url}?ano={ano}&mes={mes:02d}&nome=",
                               cabecalhos={"X-Requested-With": "XMLHttpRequest", "Referer": pagina})
        if st == 404:
            raise SemConsulta(f"o site não tem a consulta da remuneração da DocXpert ({url}: 404)")
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler(corpo.decode("utf-8", "replace"))

    return percorrer(orgao, "docxpert", pagina, meses, buscar, hoje=hoje)
