"""Robô do portal da Câmara de Pinhão (SE): transparencia.cmpinhao.org.

A página de folha de pagamento lê um arquivo JSON estático, sem captcha nem login (achado em 05/12/2026):
`GET /data/rh-folha.json` → {meta, filters, columns, items}: nomeServidor, cargoServidor, regimeServidor,
valorBruto ("8.553,42"), valorDescontos, valorLiquido, mesExercicio ("11/2026"), situacao. Todos os meses de 2026
em diante num arquivo só (500 KB). Sem CPF.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:cmpinhao.org",)
URL = "https://transparencia.cmpinhao.org/data/rh-folha.json"


def por_mes(d: dict) -> dict[tuple[int, int], list[dict]]:
    out = defaultdict(list)
    for r in (d or {}).get("items") or []:
        m = re.fullmatch(r"(\d{1,2})/(\d{4})", str(r.get("mesExercicio") or "").strip())
        if m:
            out[(int(m.group(2)), int(m.group(1)))].append({
                "nome": r.get("nomeServidor"), "cargo": r.get("cargoServidor"), "bruto": r.get("valorBruto"),
                "liquido": r.get("valorLiquido"), "situacao": r.get("situacao") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal é só da Câmara de Pinhão")
    s = s or Sessao(cabecalhos={"Accept": "application/json"})
    st, _, corpo = s.pedir(URL)
    if st >= 400:
        raise ConnectionError(f"{URL}: {st}")
    mapa = por_mes(json.loads(corpo))
    return percorrer(orgao, "outra:cmpinhao.org", URL, meses, lambda a, m: mapa.get((a, m)))
