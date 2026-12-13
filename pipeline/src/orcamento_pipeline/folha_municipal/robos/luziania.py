"""Robô da Câmara de Luziânia/GO (portal React em transparencia.luziania.go.leg.br).

A página `/rh/folha_de_pagamento` lê tudo de `GET api.transparencia.luziania.go.leg.br/api/dados/rh/folha_de_pagamento`,
com `Authorization: Bearer <token>`, onde o token é o público que vem no JS `/src/services/api.js` da página. A resposta
traz `folhaPagamento` com o histórico inteiro (2023 até hoje), sem filtro no servidor: o robô baixa uma vez e separa os
eleitos por cargo e mês. `proventos` é o bruto e `total_liquido` o líquido (valores em reais). O CPF mascarado que a API
devolve nunca é lido.
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("luziania",)
API = "https://api.transparencia.luziania.go.leg.br"
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.ortrelsolucoesinteligentes.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
FOLHA = "/api/dados/rh/folha_de_pagamento"


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _mes(r: dict) -> tuple[int, int] | None:
    try:
        return int(r["ano"]), int(str(r["mes"]))
    except (KeyError, TypeError, ValueError):
        return None


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    https = Http(tempo=120, tentativas=2)
    st, corpo = https.chamar(f"{API}{FOLHA}?limit=1000&page=1", None,
                             {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{API}{FOLHA}: {st} {corpo[:100]!r}")
    try:
        dados = json.loads(corpo)
    except ValueError:
        raise SemConsulta(f"{API}{FOLHA}: a resposta não é JSON") from None
    regs = dados.get("folhaPagamento") if isinstance(dados, dict) else None
    if not regs:
        raise SemConsulta("a API de Luziânia não devolveu a folha de pagamento")

    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    por_mes: dict[tuple[int, int], dict[tuple, dict]] = {}
    for r in regs:
        ym = _mes(r)
        cargo = (r.get("cargo") or "").strip()
        if not ym or mandato(cargo) not in do_orgao:
            continue
        bruto = _num(r.get("proventos"))
        if bruto is None:
            continue
        por_mes.setdefault(ym, {}).setdefault(
            (r.get("matricula"), (r.get("nome") or "").strip(), cargo), r)
    if not por_mes:
        raise SemConsulta("a API de Luziânia não tem prefeito, vice ou vereador com valor")

    hoje = date.today().isoformat()
    out: list[Linha] = []
    for ym in sorted(por_mes, reverse=True)[:meses]:
        for r in por_mes[ym].values():
            cargo = (r.get("cargo") or "").strip()
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="luziania",
                mandato=mandato(cargo), nome=(r.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ym[0]}-{ym[1]:02d}", bruto=_num(r.get("proventos")),
                liquido=_num(r.get("total_liquido")),
                situacao=(r.get("situacao") or r.get("situacao_pagamento") or "").strip(),
                fonte=orgao["link"], coletado_em=hoje))
    ultimo = max(por_mes)[0:2]
    resumo = {"consulta": "api", "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len({x.competencia for x in out}),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
