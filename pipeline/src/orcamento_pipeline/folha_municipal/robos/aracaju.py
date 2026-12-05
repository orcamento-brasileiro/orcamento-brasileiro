"""Robô da folha da Prefeitura de Aracaju (SE): normativos.aracaju.se.gov.br/folha.

O endereço guardado no PNTP leva ao portal da transparência, que manda a folha para esta página (achado em
05/12/2026). Sem captcha nem login. A página lê uma API JSON:
- `GET /api/proxy/folha/competencias` lista as folhas publicadas (`ano`, `mes`, `tipo` "MENSAL" ou "DECIMO", `id`);
- `GET /api/proxy/folha?ano=2026&mes=10&tipo=MENSAL&vinculo=Agentes Políticos&page=1&limit=100` devolve a folha do
  mês dos agentes políticos (a prefeita, o vice e os secretários): nome, `cargo`, `funcao` ("Prefeita",
  "Vice-Prefeito"), `bruto`, `totalDescontos` e `liquido`, e a competência que respondeu.
O robô usa só as competências "MENSAL" (o 13º fica de fora) e confere que a resposta é da competência pedida.
O certificado de *.aracaju.se.gov.br vem da raiz Sectigo R46, que falta na lista do macOS: as chamadas usam a lista
de certificados da Mozilla (como o robô multi24h), e a verificação continua ligada.

A Câmara de Aracaju não está neste portal.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from ...fontes import CONTEXTO_TLS
from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("aracaju",)
BASE = "https://normativos.aracaju.se.gov.br/api/proxy/folha"
FONTE = "https://normativos.aracaju.se.gov.br/folha"
VINCULO = "Agentes Políticos"
POR_PAGINA = 100


class SessaoMozilla(Sessao):
    """`Sessao` com a lista de certificados da Mozilla."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=CONTEXTO_TLS))


def cargo_de(r: dict) -> str:
    funcao, cargo = str(r.get("funcao") or "").strip(), str(r.get("cargo") or "").strip()
    return funcao if mandato(funcao) else cargo


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Aracaju não tem a folha da Câmara")
    s = s or SessaoMozilla(tempo=120)
    comps = json.loads(s.texto(f"{BASE}/competencias", cabecalhos={"Accept": "application/json"}) or "[]")
    mensais = {(int(c["ano"]), int(c["mes"])) for c in comps if str(c.get("tipo") or "").upper() == "MENSAL"}
    if not mensais:
        raise SemConsulta(f"nenhuma folha mensal em {FONTE}")

    def buscar(ano, mes):
        if (ano, mes) not in mensais:
            return []
        out, pag = [], 1
        while True:
            q = urllib.parse.urlencode({"ano": ano, "mes": mes, "tipo": "MENSAL", "vinculo": VINCULO,
                                        "page": pag, "limit": POR_PAGINA})
            d = json.loads(s.texto(f"{BASE}?{q}", cabecalhos={"Accept": "application/json"}) or "{}")
            c = d.get("competencia") or {}
            if (c.get("ano"), c.get("mes"), str(c.get("tipo") or "").upper()) != (ano, mes, "MENSAL"):
                return out
            for r in d.get("data") or []:
                out.append({"nome": r.get("nome"), "cargo": cargo_de(r), "bruto": r.get("bruto"),
                            "liquido": r.get("liquido")})
            if pag >= int((d.get("meta") or {}).get("totalPages") or 1):
                return out
            pag += 1

    return percorrer(orgao, "aracaju", FONTE, meses, buscar, hoje=hoje)
