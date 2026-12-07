"""Robô do portal de remuneração da Prefeitura de Breu Branco (PA): breubranco.online.

Sem captcha nem login (achado em 05/12/2026): `GET /buscaRemuneracao.php?ano=AAAA&mes=M` traz a folha do mês inteira
(1,2 MB): Nome (com o cargo embaixo, `<br><span>CARGO</span>`), Sal Bruto, Sal Base, gratificações, INSS, IRPF,
Total Desc. e Líquido, com ponto decimal. Sem CPF. A Câmara não está neste portal.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("outra:breubranco.online",)
URL = "https://breubranco.online/buscaRemuneracao.php"


def ler(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 10:
            continue
        m = re.match(r"(.*?)<br\s*/?>\s*(.*)", tds[0], re.S)
        nome, cargo = (texto(m.group(1)), texto(m.group(2))) if m else (texto(tds[0]), "")
        out.append({"nome": nome, "cargo": cargo, "bruto": texto(tds[1]).replace(",", ""),
                    "liquido": texto(tds[9]).replace(",", "")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal de Breu Branco só tem a folha da Prefeitura")
    s = s or Sessao(pausa=2, tempo=180)
    return percorrer(orgao, "outra:breubranco.online", URL, meses,
                     lambda a, m: ler(s.texto(f"{URL}?ano={a}&mes={m}")))
