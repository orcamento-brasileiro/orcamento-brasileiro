"""Robô do portal Tudo Transparente (`<órgão>.tudotransparente.com.br`), achado em 05/12/2026 na Câmara de Eusébio e na
Prefeitura de Santana do Cariri (CE).

Sem captcha nem login:
1. `GET /servidores/data/AAAA/MM` lista o mês inteiro numa página: Data, Matrícula, Nome, Cargo, CPF (mascarado) e
   Órgão, com o link `/servidores/detalhes/<mat>/<mat>/AAAA/MM`. O robô não lê a coluna do CPF.
2. O detalhe traz Valor bruto, Descontos e Valor líquido do mês; o robô só abre o dos cargos de mandato.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("outra:tudotransparente.com.br",)


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("tudotransparente.com.br"):
        raise SemConsulta(f"o link não é do Tudo Transparente: {link}")
    return f"https://{u.netloc}"


def lista(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        link = re.search(r'href="([^"]*/servidores/detalhes/[^"]+)"', tr)
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if link and len(c) >= 4:
            out.append({"nome": c[2], "cargo": c[3], "detalhe": link.group(1)})
    return out


def valores(pagina: str) -> tuple[str | None, str | None]:
    t = texto(re.sub(r"<script.*?</script>", "", pagina, flags=re.S))
    m = re.search(r"Valor l[ií]quido\s+\d{2}/\d{4}\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)", t)
    return (m.group(1), m.group(3)) if m else (None, None)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao["link"])
    s = s or Sessao()

    def buscar(ano, mes):
        regs = lista(s.texto(f"{b}/servidores/data/{ano}/{mes:02d}"))
        out = []
        for r in regs:
            if mandato(r["cargo"]) in DO_ORGAO[orgao["orgao"]]:
                bruto, liquido = valores(s.texto(urllib.parse.urljoin(b + "/", r["detalhe"])))
                out.append({"nome": r["nome"], "cargo": r["cargo"], "bruto": bruto, "liquido": liquido})
        return out or ([{"nome": "", "cargo": ""}] if regs else [])

    return percorrer(orgao, "outra:tudotransparente.com.br", b + "/servidores", meses, buscar)
