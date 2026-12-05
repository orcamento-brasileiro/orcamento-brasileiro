"""Robô do espelho de folha da MD Infor (mdinfor.com.br/espelhorh/folhapub), achado em 05/12/2026 na Prefeitura de
Ipubi (PE).

Sem captcha nem login: `GET listar.php?q=<trecho>&ano=AAAA&mes=M&ps=50&p=N&sort=nome&dir=ASC` traz a tabela
Matrícula, Nome (com "Prefeitura • Outubro/2026"), Cargo ("PREFEITO / AGENTE POLITICO"), Valor Base, Vantagens,
Sal. Família, Bruto, Previdência, IRRF, Outros Descontos e Líquido. `q` filtra nome e cargo; o robô pede "PREFEITO"
(pega também o vice). Sem CPF. O portal hoje só tem a Prefeitura de Ipubi.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:mdinfor.com.br",)
URL = "https://mdinfor.com.br/espelhorh/folhapub/listar.php"
BUSCA = {"prefeitura": "PREFEITO", "camara": "VEREADOR"}


def ler(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina):
        if len(c) >= 11:
            nome = re.split(r"\s+(Prefeitura|C[âa]mara)\s+•", c[1])[0].strip()
            out.append({"nome": nome, "cargo": c[2].split(" / ")[0], "bruto": c[6], "liquido": c[10],
                        "situacao": c[2].split(" / ")[1] if " / " in c[2] else ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("municipio") != "Ipubi":
        raise SemConsulta("o espelho da MD Infor só tem a Prefeitura de Ipubi")
    s = s or Sessao()

    def buscar(ano, mes):
        out, p = [], 1
        while p <= 10:
            q = {"q": BUSCA[orgao["orgao"]], "ano": ano, "mes": mes, "ps": 50, "p": p, "sort": "nome", "dir": "ASC"}
            regs = [r for r in ler(s.texto(URL + "?" + urllib.parse.urlencode(q))) if r not in out]
            if not regs:
                break
            out += regs
            if len(regs) < 50:
                break
            p += 1
        return out

    return percorrer(orgao, "outra:mdinfor.com.br", URL, meses, buscar)
