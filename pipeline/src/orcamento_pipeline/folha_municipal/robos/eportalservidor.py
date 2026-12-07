"""Robô do portal e-portalservidor.com.br (Keep), achado em 05/12/2026 na Prefeitura de Ubaíra (BA).

Sem captcha nem login, uma API JSON:
1. `GET /portal_api/api/<cidade>/gasto-pessoal/infos` → os cargos ({value: 5587, label: "PREFEITO"}) e os regimes.
2. `GET /portal_api/api/<cidade>/gasto-pessoal/MM-AAAA?cargo=<value>` → {"gastos": [{matricula, nome, cargo,
   tipo_folha, regime, salario_base, total_proventos, vr_inss, total_descontos}]} (ponto decimal). Sem CPF.
O bruto é total_proventos; o líquido, proventos menos descontos. A cidade vem do link (`/portal/<cidade>/...`).
"""

from __future__ import annotations

import json
import re

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("outra:e-portalservidor.com.br",)
RAIZ = "https://e-portalservidor.com.br/portal_api/api/"


def cidade(link: str) -> str:
    m = re.search(r"e-portalservidor\.com\.br/(?:portal|portal_api/api)/([a-z0-9_-]+)", link or "")
    if not m:
        raise SemConsulta(f"o link não diz a cidade do e-portalservidor: {link}")
    return m.group(1)


def ler(d: dict) -> list[dict]:
    out = []
    for x in (d or {}).get("gastos") or []:
        p, de = num(x.get("total_proventos")), num(x.get("total_descontos"))
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": p,
                    "liquido": round(p - de, 2) if p is not None and de is not None else None,
                    "situacao": x.get("regime") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    c = cidade(orgao["link"])
    s = s or Sessao(cabecalhos={"Accept": "application/json"})

    def api(caminho):
        st, _, corpo = s.pedir(RAIZ + c + "/gasto-pessoal/" + caminho)
        if st >= 400:
            raise ConnectionError(f"{RAIZ}{c}/gasto-pessoal/{caminho}: {st}")
        return json.loads(corpo or b"{}")

    infos = api("infos")
    cargos = [x["value"] for x in infos.get("cargos") or [] if mandato(str(x.get("label", ""))) in DO_ORGAO[orgao["orgao"]]]
    if not cargos:
        raise SemConsulta(f"a lista de cargos de {c} não tem os cargos de mandato")
    return percorrer(orgao, "outra:e-portalservidor.com.br", f"{RAIZ}{c}/gasto-pessoal", meses,
                     lambda a, m: [r for cg in cargos for r in ler(api(f"{m:02d}-{a}?cargo={cg}"))])
