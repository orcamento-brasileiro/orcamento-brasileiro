"""Robô do portal com `/portal-transparencia/pages/servidores.php` (Prefeitura de Jaramataia, AL). A empresa não se
identifica no site.

Sem captcha nem login. A lista aceita `mes`, `ano` e `busca` por GET; a busca procura também no cargo, então
`servidores.php?mes=M&ano=AAAA&busca=PREFEIT` traz o prefeito e o vice do mês, com Nome, Cargo, "Mês/Ano"
("Abril/2026"), "Salário Bruto", "Descontos" e "Salário Líquido". O robô confere o "Mês/Ano" de cada linha. A busca
"VEREAD" serviria para uma Câmara do mesmo portal.

Em 4/2026 o prefeito aparece com líquido R$ 0,00 e descontos de R$ 2.678,92 (nos outros meses, bruto − descontos =
líquido): quando o líquido publicado é zero e o bruto passa dos descontos, o robô deixa o líquido vazio em vez de
gravar zero.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("servidoresphp",)
EMPRESA = "servidoresphp"
TERMO = {"camara": "VEREAD", "prefeitura": "PREFEIT"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def endereco(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}/portal-transparencia/pages/servidores.php"


def referencia(texto: str) -> tuple[int, int] | None:
    """"Abril/2026" → (2026, 4)."""
    mes, _, ano = (texto or "").strip().lower().partition("/")
    if mes not in MESES or not ano.strip().isdigit():
        return None
    return int(ano), MESES.index(mes) + 1


def liquido(bruto, descontos, liq):
    b, d, l_ = num(bruto), num(descontos), num(liq)
    if l_ == 0 and b and (d or 0) < b:
        return None
    return liq


def linhas_da_lista(pagina: str, ano: int, mes: int) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", pagina or "", re.S | re.I):
        tds = [_texto(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(tds) < 6 or referencia(tds[2]) != (ano, mes):
            continue
        out.append({"nome": tds[0], "cargo": tds[1], "bruto": tds[3], "liquido": liquido(tds[3], tds[4], tds[5])})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    lista = endereco(orgao.get("link"))
    termo = TERMO[orgao["orgao"]]

    def buscar(ano: int, mes: int):
        q = urllib.parse.urlencode({"mes": mes, "ano": ano, "busca": termo})
        return linhas_da_lista(s.texto(f"{lista}?{q}"), ano, mes)

    return percorrer(orgao, EMPRESA, lista, meses, buscar)
