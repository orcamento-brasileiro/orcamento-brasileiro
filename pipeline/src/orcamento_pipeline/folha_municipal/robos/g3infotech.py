"""Robô do portal da transparência da G3 Infotech (Next.js, API em municipality.g3infotech.app), visto em 06/12/2026 em
Câmaras do Piauí (`<cidade>.pi.leg.br/servidores`).

Sem captcha nem login. A página não traz dado nenhum; o navegador:
1. acha o órgão pelo endereço do site: `PATCH /api/government-entities-public/by-website` com {"website": ...}
   (o cadastro guarda ora "https://www.<host>/", ora "<host>": o robô tenta as formas, como a página faz com o www);
2. lê a folha: `GET /api/public-employee-payrolls?governmentEntity=<id>&referenceMonth=M&referenceYear=AAAA&page=P&
   limit=100` → {"rows": [...], "pages": {"lastPage"}}; cada linha tem nome, cargo (`position`), lotação
   (`department`), bruto (`grossSalary`) e líquido (`netSalary`).
O token que a API aceita vem de um cookie do painel administrativo; a consulta pública não o usa e o robô também não.

A linha traz o CPF: o robô lê só nome, cargo, lotação e valores. Na Câmara de Inhuma o vereador da Mesa vem com o cargo
da Mesa ("PRESIDENTE", "SECRETARIO MESA DIRETORA") ou "NÃO INFORMADO", e a lotação diz "VEREADORES MESA DIRETORA" ou
"DEMAIS VEREADORES": na Câmara, lotação de vereadores conta como vereador.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from datetime import date

from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("g3infotech",)
API = "https://municipality.g3infotech.app/api"


def formas_do_site(link: str) -> list[str]:
    host = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if not host:
        raise SemConsulta(f"link sem endereço: {link}")
    outro = host[4:] if host.startswith("www.") else "www." + host
    return [f"https://{host}", host, f"https://{host}/", f"https://{outro}", outro, f"https://{outro}/"]


def por_site(site: str, tempo: int = 60) -> dict | None:
    """O órgão cadastrado com esse endereço, ou None (a API responde 404 "Government entity not found")."""
    req = urllib.request.Request(API + "/government-entities-public/by-website", method="PATCH",
                                 data=json.dumps({"website": site}).encode(),
                                 headers={"User-Agent": UA, "Content-Type": "application/json",
                                          "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            v = json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise ConnectionError(f"{API}/government-entities-public/by-website: {e.code}") from e
    return v if isinstance(v, dict) and v.get("_id") else None


def entidade(orgao: dict, achar=por_site) -> dict:
    for site in formas_do_site(orgao.get("link", "")):
        e = achar(site)
        if e:
            break
    else:
        raise SemConsulta(f"o portal da G3 Infotech não tem órgão com o endereço {orgao.get('link')}")
    nome = sem_acento(e.get("name") or "").upper()
    cidade = sem_acento(orgao["municipio"]).upper()
    e_camara = e.get("type") == "legislativeChamber" or "CAMARA" in nome
    if cidade not in nome or e_camara != (orgao["orgao"] == "camara"):
        raise SemConsulta(f"o endereço leva a outro órgão no portal da G3 Infotech: {e.get('name')}")
    return e


def cargo_da_linha(r: dict, orgao: str) -> str:
    cargo = re.sub(r"\s+", " ", str(r.get("position") or "")).strip()
    lot = sem_acento(str(r.get("department") or "")).upper()
    if orgao == "camara" and "VEREADOR" in lot and mandato(cargo) != "vereador":
        return "VEREADOR" if not cargo or "INFORMADO" in sem_acento(cargo).upper() else f"VEREADOR - {cargo}"
    return cargo


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None, achar=por_site
            ) -> tuple[list, dict]:
    e = entidade(orgao, achar)
    s = s or Sessao(pausa=0.5, tempo=60)
    fonte = f"{API}/public-employee-payrolls?governmentEntity={e['_id']}"

    def buscar(ano: int, mes: int) -> list[dict]:
        out, pagina = [], 1
        while True:
            q = {"governmentEntity": e["_id"], "referenceMonth": mes, "referenceYear": ano, "page": pagina,
                 "limit": 100}
            st, _, corpo = s.pedir(API + "/public-employee-payrolls?" + urllib.parse.urlencode(q),
                                   cabecalhos={"Accept": "application/json"})
            if st >= 400:
                raise ConnectionError(f"{API}/public-employee-payrolls: {st}")
            j = json.loads(corpo or b"{}")
            for r in j.get("rows") or []:
                if int(r.get("referenceMonth") or 0) != mes or int(r.get("referenceYear") or 0) != ano:
                    continue
                out.append({"nome": r.get("name"), "cargo": cargo_da_linha(r, orgao["orgao"]),
                            "bruto": r.get("grossSalary"), "liquido": r.get("netSalary"),
                            "situacao": str(r.get("department") or "")})
            if pagina >= int((j.get("pages") or {}).get("lastPage") or 1) or pagina >= 50:
                return out
            pagina += 1

    return percorrer(orgao, "g3infotech", fonte, meses, buscar, hoje=hoje)
