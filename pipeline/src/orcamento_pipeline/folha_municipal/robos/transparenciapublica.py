"""Robô do portal transparenciapublica.com.br (Prefeitura de Lauro de Freitas, BA).

A página de servidores lê um JSON, sem captcha nem login:
`GET /careegafolha.php?nomeServidor=&regime=-1&mes=MM&ano=AAAA` → `{"data": [...]}` com matrícula, nome, cargo,
regime, centro de custo, valor base, provento, desconto, IRRF/INSS e líquido (sem CPF). `regime=-1` traz a folha
inteira (uns 10 mil servidores, 3,5 MB): não dá para pedir só os eleitos, porque o prefeito aparece no regime
"Estatutário" e o vice no "Agente Político". Provento vira o bruto. Achado em 05/12/2026; anos de 2023 a 2026.
"""

from __future__ import annotations

import json

from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:transparenciapublica.com.br",)
BASE = "https://transparenciapublica.com.br/"


def ler(corpo: bytes) -> list[dict]:
    d = json.loads(corpo or b"{}")
    return [{"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": r.get("provento"), "liquido": r.get("liquido"),
             "situacao": (r.get("regime") or "").strip()} for r in (d.get("data") or [])]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=2, tempo=180)

    def buscar(ano, mes):
        st, _, corpo = s.pedir(f"{BASE}careegafolha.php?nomeServidor=&regime=-1&mes={mes}&ano={ano}",
                               cabecalhos={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{BASE}careegafolha.php {mes}/{ano}: {st}")
        return ler(corpo)

    return percorrer(orgao, "outra:transparenciapublica.com.br", BASE, meses, buscar)
