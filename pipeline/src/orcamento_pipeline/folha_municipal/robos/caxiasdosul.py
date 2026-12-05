"""Robô do portal próprio de remunerações da Prefeitura de Caxias do Sul (RS): remuneracoes.caxias.rs.gov.br.

É um app Nuxt que lê uma API JSON, sem captcha nem login:
1. `GET /api` → `{"response": [{"reference": {"value": "2026-10-01"}, "categories": [{"value": "mensal"}, ...]}]}`:
   as folhas publicadas. Cada referência tem categorias ("mensal", "suplementar-mensal", "estagiarios",
   "13-salario"...); só a "mensal" entra. Há referências de dia 02/03 do mesmo mês (folhas suplementares): ficam fora.
2. `GET /api/AAAA/MM/DD/mensal/meta` → as colunas e, em `options.filterValues`, os valores do filtro de cargo
   ("PREFEITO MUNICIPAL", "VICE PREFEITO MUNICIPAL", "SUBPREFEITO"...).
3. `GET /api/AAAA/MM/DD/mensal?sort=nome&cargo=<v1>,<v2>&offset=0&limit=50` → `{"records": [{nome, cargo,
   folha: {total_bruto, descontos, total_liquido, ...}}], "total": n}`. Não traz CPF.
O robô pede só os cargos de mandato (`comum.mandato`). A Câmara de Caxias do Sul usa o ADMRH (robô `rhsys`).
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("caxiasdosul",)
BASE = "https://remuneracoes.caxias.rs.gov.br/"
LIMITE = 50


def referencias(api: dict) -> dict[tuple[int, int], str]:
    """{(ano, mês): "AAAA-MM-DD"} das referências com folha "mensal" (a primeira do mês, se houver mais de uma)."""
    out: dict[tuple[int, int], str] = {}
    for r in sorted((api or {}).get("response") or [], key=lambda r: (r.get("reference") or {}).get("value") or ""):
        v = str((r.get("reference") or {}).get("value") or "")
        if len(v) != 10 or not any(c.get("value") == "mensal" for c in r.get("categories") or []):
            continue
        out.setdefault((int(v[:4]), int(v[5:7])), v)
    return out


def cargos_de_mandato(meta: dict, quero: set[str]) -> list[str]:
    for grupo in ((meta or {}).get("response") or {}).get("columns", {}).values():
        for c in grupo:
            if c.get("key") == "cargo":
                return [v for v in (c.get("options") or {}).get("filterValues") or [] if mandato(v) in quero]
    return []


def linhas(resposta: dict) -> list[dict]:
    out = []
    for r in ((resposta or {}).get("response") or {}).get("records") or []:
        f = r.get("folha") or {}
        out.append({"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": f.get("total_bruto"),
                    "liquido": f.get("total_liquido")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal de remunerações da Prefeitura de Caxias do Sul não tem a folha da Câmara")
    s = s or Sessao(cabecalhos={"Accept": "application/json"})
    refs = referencias(json.loads(s.texto(BASE + "api")))
    if not refs:
        raise SemConsulta("a API do portal não lista nenhuma folha mensal")
    quero = DO_ORGAO["prefeitura"]

    def buscar(ano: int, mes: int):
        ref = refs.get((ano, mes))
        if not ref:
            return []
        ponto = BASE + "api/" + ref.replace("-", "/") + "/mensal"
        cargos = cargos_de_mandato(json.loads(s.texto(ponto + "/meta")), quero)
        if not cargos:
            return []
        filtro = ",".join(urllib.parse.quote(c) for c in cargos)
        out, inicio = [], 0
        while True:
            r = json.loads(s.texto(f"{ponto}?sort=nome&cargo={filtro}&offset={inicio}&limit={LIMITE}"))
            achou = linhas(r)
            out += achou
            inicio += LIMITE
            if not achou or inicio >= int((r.get("response") or {}).get("total") or 0):
                return out

    return percorrer(orgao, "caxiasdosul", BASE, meses, buscar)
