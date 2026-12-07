"""Robô do portal próprio da Prefeitura de Mogi das Cruzes (SP): portaldatransparencia.mogidascruzes.sp.gov.br.

O portal é um app React (Vite). A página "Gestão de Pessoas > Folha de pagamento" lê uma API aberta, sem captcha nem
login (achado em 05/12/2026):
`GET https://dadosadm.mogidascruzes.sp.gov.br/api/folha_pagamento?page=N&ano=AAAA&mes=M&cargo=<trecho>`
→ `{"count", "next", "results": [...]}`, 50 por página. O filtro `cargo` é "contém" (PREFEIT traz prefeito, vice e os
assessores do gabinete). Cada linha tem nome, cargo, tipo_folha ("Folha de Pagamento Mensal", "Adiantamento
Salarial"...), tipocontrato ("Eleitos"), bruto, desconto e líquido. Sem CPF.
O certificado de dadosadm.mogidascruzes.sp.gov.br não fecha a cadeia com a lista do macOS: as chamadas usam a lista de
certificados da Mozilla (como os robôs aracaju e multi24h), e a verificação continua ligada.
Em 11/2026 a lista trouxe um líquido maior que o bruto (R$ 38.095,52 para um subsídio de R$ 30.941,34), enquanto o
detalhe da mesma folha (`GET /api/detalhe_folha?idfunselec=<id>`: as verbas, com os descontos negativos) dá
R$ 22.624,85. Quando o líquido da lista passa do bruto, o robô usa a soma das verbas do detalhe.
Fica só a "Folha de Pagamento Mensal" (o adiantamento é parte do mesmo salário e as outras folhas são 13º, férias ou
rescisão). A Câmara não está neste portal.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from ...fontes import CONTEXTO_TLS
from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("mogidascruzes",)
API = "https://dadosadm.mogidascruzes.sp.gov.br/api/folha_pagamento"
DETALHE = "https://dadosadm.mogidascruzes.sp.gov.br/api/detalhe_folha"
FONTE = "https://portaldatransparencia.mogidascruzes.sp.gov.br/gestao-de-pessoas/folha-pagamento"
MENSAL = "FOLHA DE PAGAMENTO MENSAL"


class SessaoMozilla(Sessao):
    """`Sessao` com a lista de certificados da Mozilla."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=CONTEXTO_TLS))


def do_detalhe(s, idfunselec) -> float | None:
    """O líquido pela soma das verbas da folha (rendimentos positivos, descontos negativos)."""
    r = json.loads(s.texto(f"{DETALHE}?idfunselec={int(idfunselec)}"))
    verbas = [num(v.get("valorverba")) for v in r.get("results") or []]
    verbas = [v for v in verbas if v is not None]
    return round(sum(verbas), 2) if verbas else None


def folha(s, ano: int, mes: int, cargo: str = "PREFEIT") -> list[dict]:
    out, pagina = [], 1
    while pagina <= 50:
        q = urllib.parse.urlencode({"page": pagina, "ano": ano, "mes": mes, "cargo": cargo})
        r = json.loads(s.texto(f"{API}?{q}"))
        for x in r.get("results") or []:
            if sem_acento(x.get("tipo_folha") or "").strip() != MENSAL:
                continue
            if str(x.get("ano")) != str(ano) or str(x.get("mes")) != str(mes):
                continue
            bruto, liquido = num(x.get("bruto")), num(x.get("liquido"))
            if liquido is not None and bruto is not None and liquido > bruto and x.get("idfunselec"):
                liquido = do_detalhe(s, x["idfunselec"])
            out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": bruto, "liquido": liquido,
                        "situacao": x.get("situacao") or ""})
        if not r.get("next") or not r.get("results"):
            break
        pagina += 1
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Mogi das Cruzes não tem a folha da Câmara")
    s = s or SessaoMozilla(cabecalhos={"Referer": FONTE,
                                       "Origin": "https://portaldatransparencia.mogidascruzes.sp.gov.br"})
    return percorrer(orgao, "mogidascruzes", FONTE, meses, lambda a, m: folha(s, a, m), hoje=hoje)
