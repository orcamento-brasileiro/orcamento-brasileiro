"""Robô do portal da Tecno Solutions (tecnosolutions.inf.br/transparencia/<cidade>/<órgão>), achado em 05/12/2026 na
Prefeitura de Caetés (PE).

Sem captcha nem login:
1. `GET .../remuneracao.faces` abre a sessão (JSESSIONID).
2. `POST .../servicos/servidores/servidorescompetencia` com ano e mes (cabeçalhos de AJAX) devolve a folha do mês
   inteira em JSON: matrícula, nome, vínculo, cargo ("PREFEITO", "VICEPREFEITO"), lotação, totalVantagens e
   totalDescontos. Sem CPF. O bruto é totalVantagens; o líquido, vantagens menos descontos. Anos de 2016 em diante.
"""

from __future__ import annotations

import json
import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:tecnosolutions.inf.br",)


def raiz(link: str) -> str:
    m = re.match(r"(https?://(?:www\.)?tecnosolutions\.inf\.br/transparencia/[^/]+/[^/]+/)", (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é do portal da Tecno Solutions: {link}")
    return m.group(1)


def ler(corpo: bytes) -> list[dict]:
    out = []
    for x in json.loads(corpo or b"[]"):
        v, d = x.get("totalVantagens"), x.get("totalDescontos")
        liquido = round(v - d, 2) if isinstance(v, (int, float)) and isinstance(d, (int, float)) else None
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": v, "liquido": liquido,
                    "situacao": x.get("vinculo") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    r = raiz(orgao["link"])
    s = s or Sessao()
    s.pedir(r + "remuneracao.faces")
    url = r + "servicos/servidores/servidorescompetencia"
    h = {"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest",
         "Referer": r + "remuneracao.faces"}

    def buscar(ano, mes):
        st, _, corpo = s.pedir(url, {"ano": str(ano), "mes": str(mes)}, cabecalhos=h)
        if st >= 400:
            raise ConnectionError(f"{url} {mes}/{ano}: {st}")
        return ler(corpo)

    return percorrer(orgao, "outra:tecnosolutions.inf.br", r + "remuneracao.faces", meses, buscar)
