"""Robô do portal próprio da Câmara de Tangará da Serra (MT): transparencia.tangaradaserra.mt.leg.br/recurso_humano/
("Consulta Pública de Servidores"). Achado em 06/12/2026.

Sem captcha nem login. A página aceita na URL `ano`, `mes` (1 a 12), `nome`, `situacao`, `folha` (MENSAL, DECIMO,
FERIAS, FERIAS_DECIMO) e `pageSize` (até 500) e devolve a tabela do mês. Cada linha (`<tr data-...>`) traz o nome
completo em `data-nome` (a célula mostra o nome abreviado), o cargo na terceira célula e, em `data-folhas`, um JSON
com as folhas do mês da pessoa: [{"Mes", "Folha": "MENSAL", "TipoMov", "TotalProv", "TotalDesc", "LiqReceber"}]. O
robô pede `folha=MENSAL`, soma as folhas mensais da pessoa no mês e fica com os vereadores. Mês sem folha: tabela
vazia.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("cmtangara",)


def ler(pagina: str, mes: int) -> list[dict]:
    out = []
    for attrs, corpo in re.findall(r"<tr\s+(data-idfuncionario[^>]*)>(.*?)</tr>", pagina, re.S | re.I):
        nome = re.search(r'data-nome="([^"]*)"', attrs)
        folhas = re.search(r"data-folhas='([^']*)'", attrs)
        tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S | re.I)]
        if not nome or not folhas or len(tds) < 3:
            continue
        try:
            fs = [f for f in json.loads(html_mod.unescape(folhas.group(1)))
                  if str(f.get("Folha")).upper() == "MENSAL" and int(f.get("Mes") or 0) == mes]
        except ValueError:
            continue
        if not fs:
            continue
        bruto = sum(num(f.get("TotalProv")) or 0 for f in fs)
        liquido = sum(num(f.get("LiqReceber")) or 0 for f in fs)
        out.append({"nome": html_mod.unescape(nome.group(1)), "cargo": tds[2], "bruto": round(bruto, 2),
                    "liquido": round(liquido, 2)})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal é o da Câmara de Tangará da Serra")
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    url = f"{u.scheme or 'https'}://{u.netloc}{u.path or '/recurso_humano/index.php'}"
    s = s or Sessao(pausa=0.5, tempo=60)

    def buscar(ano: int, mes: int) -> list[dict]:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "nome": "", "situacao": "", "folha": "MENSAL",
                                    "pageSize": 500})
        return ler(s.texto(f"{url}?{q}"), mes)

    return percorrer(orgao, "cmtangara", url, meses, buscar, hoje=hoje)
