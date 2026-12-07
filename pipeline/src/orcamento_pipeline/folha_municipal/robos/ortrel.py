"""Robô do portal da Ortrel Soluções Inteligentes (ortrel.inf.br), achado em 06/12/2026 na Câmara de Valparaíso de
Goiás (GO): transparencia.camaravalparaiso.go.gov.br/rh/folha_de_pagamento.

O portal é um app React servido pelo Vite de desenvolvimento. A página lê a API
`https://api.<host do portal>/api/dados/rh/folha_de_pagamento`. O app manda um "Bearer" fixo que está no JS
público, mas a API responde sem ele (06/12/2026), e o robô não o manda: se a API passar a pedir autorização
(401/403), o órgão fica sem consulta. Sem captcha nem login.

Uma chamada devolve a folha inteira, de 2022 para cá (o filtro `ano` é ignorado; uns 9 mil registros, 11 MB):
`{"folhaPagamento": [...]}`, cada um com nome, CPF mascarado (não lido), cargo ("AGENTE POLITICO - VEREADOR"),
`proventos` (o bruto da folha mensal), `descontos`, `total_liquido`, `ano` e `mes` ("10"); o detalhe em `itens`
soma o 13º à parte. O robô fica com os cargos de mandato; "SUPLENTE - VEREADOR" não entra (comum.mandato).

Nas prefeituras de Acreúna, Simolândia e Terezópolis de Goiás (06/12/2026) a API é de uma versão mais nova, que
pagina: a resposta traz `paginacao` ({"pagina", "limit", "totalPaginas"}) e só 10 registros, do mês mais novo. Ela
aceita `ano`, `busca` (trecho do cargo ou do nome), `page` e `limit` (até 100); o filtro `mes` não é confiável. Nesse
caso o robô pede, ano a ano, `busca=PREFEITO` (prefeitura) ou `busca=VEREADOR` e `busca=PRESIDENTE` (Câmara) e
percorre as páginas.
"""

from __future__ import annotations

import json
import urllib.parse

from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("ortrel",)
CAMINHO = "/api/dados/rh/folha_de_pagamento"


def api(link: str) -> str:
    h = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if not h:
        raise SemConsulta(f"link sem endereço: {link}")
    if h.startswith("transparencia."):
        h = h[len("transparencia."):]
    return f"https://api.transparencia.{h}{CAMINHO}"


def por_mes(dados: list[dict]) -> dict[tuple[int, int], list[dict]]:
    out: dict[tuple[int, int], list[dict]] = {}
    for x in dados:
        try:
            chave = (int(x.get("ano")), int(x.get("mes")))
        except (TypeError, ValueError):
            continue
        out.setdefault(chave, []).append({"nome": x.get("nome"), "cargo": x.get("cargo") or "",
                                          "bruto": x.get("proventos"), "liquido": x.get("total_liquido"),
                                          "situacao": x.get("situacao") or ""})
    return out


BUSCAS = {"prefeitura": ("PREFEITO",), "camara": ("VEREADOR", "PRESIDENTE")}
POR_PAGINA = 100


def _pedir(s: Sessao, url: str) -> dict:
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
    if st in (401, 403):
        raise SemConsulta(f"a API da folha pede autorização (token): {url}: {st}")
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return json.loads(corpo)


def paginada(s: Sessao, url: str, orgao: str, anos: list[int]) -> list[dict]:
    """Os registros dos cargos de mandato na API paginada: `busca` por ano, página a página."""
    out, vistos = [], set()
    for ano in anos:
        for termo in BUSCAS[orgao]:
            pagina = 1
            while True:
                q = {"ano": ano, "busca": termo, "page": pagina, "limit": POR_PAGINA}
                j = _pedir(s, url + "?" + urllib.parse.urlencode(q))
                for x in j.get("folhaPagamento") or []:
                    chave = (x.get("ano"), x.get("mes"), x.get("matricula"), x.get("nome"), x.get("cargo"),
                             x.get("proventos"))
                    if chave not in vistos:
                        vistos.add(chave)
                        out.append(x)
                total = int((j.get("paginacao") or {}).get("totalPaginas") or 1)
                if pagina >= total or pagina >= 50:
                    break
                pagina += 1
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = api(orgao.get("link") or "")
    s = s or Sessao(pausa=0.5, tempo=120)
    j = _pedir(s, url)
    dados = j.get("folhaPagamento") or []
    if j.get("paginacao"):
        ano = (hoje or date.today()).year
        dados = paginada(s, url, orgao["orgao"], [ano, ano - 1, ano - 2])
    meses_folha = por_mes(dados)
    if not meses_folha:
        raise SemConsulta(f"a API não devolveu a folha: {url}")
    return percorrer(orgao, "ortrel", url, meses, lambda ano, mes: meses_folha.get((ano, mes), []), hoje=hoje)
