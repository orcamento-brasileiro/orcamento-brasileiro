"""Robô do portal da Eddydata (`<órgão>.eddydata.com/gestor-publico/transparencia/servidores-remuneracao/...`),
achado em 05/12/2026 na Câmara de Vargem (SP).

Sem captcha nem login: `GET .../servidores-remuneracao/<cidade>/<entidade>/ano=AAAA&mes=M&referencia=1&nome=`
(referencia 1 = salário) traz a tabela do mês: Nome (com a admissão), Cargo/Departamento, carga horária, Referência,
Valor Bruto, Descontos e Valor Líquido ("R$ 4.000,00"). Sem CPF. A cidade e a entidade vêm do link.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:eddydata.com",)


def raiz(link: str) -> str:
    m = re.match(r"(https?://[^/]+\.eddydata\.com/gestor-publico/transparencia/servidores-remuneracao/[^/]+/[^/]+)/",
                 (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é da remuneração da Eddydata: {link}")
    return m.group(1)


def ler(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina):
        if len(c) >= 7 and re.search(r"\d,\d{2}", c[-1]):
            nome = re.split(r"\s+(Admiss|\d{2}/\d{2}/\d{4})", c[0])[0].strip()
            cargo = re.split(r"\s+/\s+|\s{2,}", c[1])[0].strip()
            out.append({"nome": nome, "cargo": cargo, "bruto": c[-3], "liquido": c[-1]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    r = raiz(orgao["link"])
    s = s or Sessao()
    return percorrer(orgao, "outra:eddydata.com", r, meses,
                     lambda a, m: ler(s.texto(f"{r}/ano={a}&mes={m}&referencia=1&nome=")))
