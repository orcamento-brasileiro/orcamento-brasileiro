"""Robô do portal de transparência das Câmaras de Joaquim Pires e São João do Arraial (PI): `/transparencia?tab=folha`.

O site da Câmara (`<cidade>.pi.leg.br`) tem a transparência em abas (`?tab=folha`, `?tab=fornecedores`...), com o
código do órgão em `id_repre` e `id_rep`. A aba "folha" filtra por ano e mês e exporta (CSV, XLS, XML, JSON), sem
captcha nem login:
`/transparencia?tab=folha&id_repre=N&id_rep=N&ano=AAAA&mes=M&export=json` →
`{entidade, ano, mes, quantidade, dados: [{servidor, cargo, lotacao, remuneracao_bruta, descontos,
remuneracao_liquida, matricula, cpf}]}`. Mês sem folha volta com `dados` vazio.

Em Joaquim Pires o cargo vem "Não informado" (os vereadores estão na lotação "CM JPIRES VEREADORES"): aí o cargo sai
da lista de eleitos de 2024 do TSE, pelo nome idêntico. A matrícula começa com o CPF e, como o campo `cpf`, nunca é
lida nem guardada.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import parse_qs, urlsplit

from ..comum import SemConsulta, mandato
from ._g1_juntar import cargo_tse
from ._mensal import Sessao, percorrer

EMPRESAS = ("transparenciatab",)
EMPRESA = "transparenciatab"


def endereco(orgao: dict) -> str:
    u = urlsplit((orgao.get("link") or "").strip())
    q = parse_qs(u.query)
    rep = (q.get("id_repre") or q.get("id_rep") or [""])[0]
    if not u.hostname or not rep.isdigit():
        raise SemConsulta("link sem o código do órgão (id_repre) na transparência")
    return f"https://{u.netloc}/transparencia?tab=folha&id_repre={rep}&id_rep={rep}"


def linhas(dados: dict, pelo_tse) -> list[dict]:
    out = []
    for x in (dados or {}).get("dados") or []:
        cargo = re.sub(r"\s+", " ", str(x.get("cargo") or "")).strip()
        if not mandato(cargo):
            cargo = pelo_tse(x.get("servidor") or "") or cargo
        out.append({"nome": x.get("servidor"), "cargo": cargo, "bruto": x.get("remuneracao_bruta"),
                    "liquido": x.get("remuneracao_liquida"), "situacao": x.get("lotacao") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            pelo_tse=None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.5, tempo=60)
    base = endereco(orgao)
    pelo_tse = pelo_tse or cargo_tse(orgao)

    def buscar(ano: int, mes: int):
        st, _, corpo = s.pedir(f"{base}&ano={ano}&mes={mes}&export=json")
        if st >= 400:
            raise ConnectionError(f"{base}: {st}")
        try:
            return linhas(json.loads(corpo.decode("utf-8", "replace")), pelo_tse)
        except ValueError as e:
            raise SemConsulta(f"{base}: a exportação JSON da folha não respondeu JSON") from e

    return percorrer(orgao, EMPRESA, base, meses, buscar, hoje=hoje)
