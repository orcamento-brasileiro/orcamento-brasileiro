"""Robô do portal Sigop (sigop.com.br/<órgão>/folha-pagamentos), achado em 05/12/2026 nas Câmaras de Conceição do
Araguaia e Rio Maria (PA).

Sem captcha nem login: `GET /<órgão>/folha-pagamentos?ano=AAAA&mes=MM&cargo=vereador&nomeFuncionario=&departamento=
&page=N` (página 0 em diante, 10 linhas) traz CPF (mascarado), Nome, admissão, Vínculo, Lotação, Cargo/Função,
Total de Proventos, Total de Descontos e Líquido. O robô filtra pelo cargo e não lê a coluna do CPF.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:sigop.com.br",)
BUSCA = {"prefeitura": "prefeit", "camara": "vereador"}


def base(link: str) -> str:
    m = re.match(r"https?://(?:www\.)?sigop\.com\.br/([^/?#]+)", (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é do Sigop: {link}")
    return f"https://www.sigop.com.br/{m.group(1)}/folha-pagamentos"


def ler(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina):
        if len(c) >= 13:
            out.append({"nome": c[3], "cargo": c[9], "bruto": c[10], "liquido": c[12], "situacao": c[6]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = base(orgao["link"])
    s = s or Sessao()

    def buscar(ano, mes):
        out, page = [], 0
        while page < 20:
            q = {"ano": ano, "mes": f"{mes:02d}", "cargo": BUSCA[orgao["orgao"]], "nomeFuncionario": "",
                 "departamento": "", "page": page}
            regs = [r for r in ler(s.texto(url + "?" + urllib.parse.urlencode(q))) if r not in out]
            if not regs:
                break
            out += regs
            page += 1
        return out

    return percorrer(orgao, "outra:sigop.com.br", url, meses, buscar)
