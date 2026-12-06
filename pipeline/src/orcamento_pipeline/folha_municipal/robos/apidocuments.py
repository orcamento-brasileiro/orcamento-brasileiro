"""Robô do portal com `api/documents.php` (JSON), achado em 06/12/2026 na Câmara de Santa Cruz de Goiás (GO), no lote G2
(`transparencia.santacruzdegoias.go.leg.br`).

Sem captcha nem login. `GET /api/documents.php?type=servidores&year=AAAA&month=M&search=<termo>&page=N&pageSize=100`
devolve `{"page", "pageSize", "total", "items": [...]}`; cada item tem `displayFields` com nome, cargo, vínculo,
totalProventos, totalDescontos e totalLiquido. O item também traz o CPF mascarado em `extraFields`: o robô lê só
`displayFields` e não guarda o CPF. A busca é por trecho (acha o cargo): "VEREAD" na Câmara, "PREFEIT" na prefeitura.
O mês corrente pode vir listado antes de pago, com tudo zerado: linha com proventos e líquido zero não conta.
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("api-documents",)
BUSCA = {"camara": ("VEREAD", "PRESIDENTE"), "prefeitura": ("PREFEIT",)}
POR_PAGINA = 100


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"{u.scheme or 'https'}://{u.netloc}/api/documents.php"


def linhas(itens: list[dict]) -> list[dict]:
    out = []
    for it in itens:
        d = it.get("displayFields") or {}
        if not d.get("totalProventos") and not d.get("totalLiquido"):
            continue   # folha do mês ainda não paga (tudo zerado)
        out.append({"nome": d.get("nome") or it.get("title") or "", "cargo": d.get("cargo") or it.get("description") or "",
                    "bruto": d.get("totalProventos"), "liquido": d.get("totalLiquido"), "situacao": d.get("vinculo") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    api = base(orgao.get("link") or "")

    def buscar(ano, mes):
        regs, vistos = [], set()
        for termo in BUSCA.get(orgao.get("orgao"), ("PREFEIT", "VEREAD")):
            pagina, total = 1, 1
            while (pagina - 1) * POR_PAGINA < total:
                url = api + "?" + urllib.parse.urlencode({"type": "servidores", "year": ano, "month": mes, "search": termo,
                                                          "page": pagina, "pageSize": POR_PAGINA})
                st, _, corpo = s.pedir(url)
                if st >= 400:
                    raise ConnectionError(f"{url}: {st}")
                d = json.loads(corpo.decode("utf-8", "replace") or "{}")
                total = int(d.get("total") or 0)
                itens = [it for it in d.get("items") or [] if it.get("id") not in vistos]
                vistos |= {it.get("id") for it in itens}
                regs += linhas(itens)
                if not d.get("items"):
                    break
                pagina += 1
        return regs

    return percorrer(orgao, "api-documents", api + "?type=servidores", meses, buscar)
