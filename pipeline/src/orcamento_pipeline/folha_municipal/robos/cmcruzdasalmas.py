"""Robô do portal da Câmara de Cruz das Almas (BA): transparencia.cmcruzdasalmas.com.br.

A página de remuneração lê um JSON só, sem captcha nem login (achado em 05/12/2026):
`GET /portal/api/folha-pagamento` → lista com todos os meses publicados (2023 em diante): competencia_ano,
competencia_mes, nome, cargo, vínculo, lotação, remuneracao_bruta, descontos, remuneracao_liquida, status. Sem CPF.
"""

from __future__ import annotations

import json
from collections import defaultdict

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:cmcruzdasalmas.com.br",)
URL = "https://transparencia.cmcruzdasalmas.com.br/portal/api/folha-pagamento"


def por_mes(dados: list) -> dict[tuple[int, int], list[dict]]:
    out = defaultdict(list)
    for r in dados or []:
        try:
            chave = (int(r["competencia_ano"]), int(r["competencia_mes"]))
        except (KeyError, TypeError, ValueError):
            continue
        out[chave].append({"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": r.get("remuneracao_bruta"),
                           "liquido": r.get("remuneracao_liquida"), "situacao": r.get("status") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal é só da Câmara de Cruz das Almas")
    s = s or Sessao(cabecalhos={"Accept": "application/json"})
    st, _, corpo = s.pedir(URL)
    if st >= 400:
        raise ConnectionError(f"{URL}: {st}")
    mapa = por_mes(json.loads(corpo))
    return percorrer(orgao, "outra:cmcruzdasalmas.com.br", URL, meses, lambda a, m: mapa.get((a, m)))
