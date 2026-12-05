"""Robô do portal próprio da Prefeitura de Santarém (PA): transparencia.santarem.pa.gov.br/servidores/folha-de-pagamento.

A página é Laravel com um componente Vue (`servants-payroll`) que lê uma API aberta de outro endereço,
pessoal.santarem.pa.gov.br/api/v1 (sem captcha, sem login):
- `payroll/competencies`: os meses publicados, por exercício ({"Exercício 2026": [{exercise, month, link...}]});
- `payroll/roles/<ano>/<mês>`: os cargos do mês ({"data": [{id, label}]}), com "PREFEITO(A)" e "VICE-PREFEITO";
- `payroll/competency/<ano>/<mês>?role=<nome do cargo>&page=N`: a folha do mês daquele cargo, paginada como no
  Laravel ({data, meta: {last_page}}), cada linha com `movement` (earnings = bruto, discounts, net_salary = líquido,
  em texto "R$ 25500.00"), `person` (nome e CPF mascarado) e `lotation` (cargo, vínculo, unidade). O filtro `role`
  é o nome do cargo, não o id.
O robô pede só os cargos de mandato (comum.mandato). O CPF da resposta nunca é lido.
A Câmara de Santarém não está neste portal (usa o da CR2).
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("santarem",)
API = "https://pessoal.santarem.pa.gov.br/api/v1/"
FONTE = "https://transparencia.santarem.pa.gov.br/servidores/folha-de-pagamento"


def _json(s: Sessao, url: str):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return json.loads(corpo)


def competencias(s: Sessao) -> set[tuple[int, int]]:
    d = _json(s, API + "payroll/competencies")
    return {(int(c["exercise"]), int(c["month"])) for lista in d.values() for c in lista
            if str(c.get("month") or "").isdigit()}


def folha(s: Sessao, ano: int, mes: int) -> list[dict]:
    cargos = [c["label"] for c in _json(s, API + f"payroll/roles/{ano}/{mes}").get("data") or []
              if mandato(c.get("label") or "") in ("prefeito", "vice-prefeito")]
    out = []
    for cargo in cargos:
        pagina = 1
        while True:
            q = urllib.parse.urlencode({"role": cargo, "page": pagina})
            r = _json(s, API + f"payroll/competency/{ano}/{mes}?{q}")
            for x in r.get("data") or []:
                mov, lot = x.get("movement") or {}, x.get("lotation") or {}
                out.append({"nome": (x.get("person") or {}).get("name"), "cargo": lot.get("role"),
                            "bruto": mov.get("earnings"), "liquido": mov.get("net_salary"),
                            "situacao": lot.get("bond") or ""})
            if pagina >= int((r.get("meta") or {}).get("last_page") or 1):
                break
            pagina += 1
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Santarém não tem a folha da Câmara")
    s = s or Sessao()
    publicadas = competencias(s)
    if not publicadas:
        raise SemConsulta("o portal de Santarém não lista nenhuma competência da folha")
    return percorrer(orgao, "santarem", FONTE, meses,
                     lambda a, m: folha(s, a, m) if (a, m) in publicadas else [], hoje=hoje)
