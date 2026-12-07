"""Robô dos portais próprios da Prefeitura e da Câmara de João Pessoa (PB).

Sem captcha nem login (achado em 05/12/2026).

Prefeitura (transparencia.joaopessoa.pb.gov.br/#/servidores/listagem): a página lê uma API JSON na porta 8080.
`GET :8080/servidores/tabelao-filtragem?limit=100&offset=0&ano=2026&cargo=PREFEITO` devolve
`{"result": [...], "result_length": [{"total": n}]}`, uma linha por pessoa e mês (`mes_ano_referencia`
"2026-10-01"), com nome, cargo, `bruto` e `liquido`. O robô pede o ano com `cargo=PREFEITO` e com
`cargo=VICE-PREFEITO` e separa por mês. Cada linha traz o CPF mascarado; o robô não lê esse campo.

Câmara (joaopessoa.pb.leg.br/transparencia/recursos-humanos/): `POST` do formulário com `data=MMAAAA` devolve a
tabela do mês (NOME, CARGO, UNIDADE, REGIME, CARGA, ADMISSÃO, VANTAGENS). Os vereadores têm regime "ELETIVO" (ou
"EFETIVO EM CARGO ELETIVO") e cargo escrito com espaços ("V E R E A D O R"); o presidente aparece como
"PRESIDENTE". Só há o total de vantagens (bruto): o líquido fica vazio.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta
from . import _tabela
from ._mensal import Sessao, percorrer

EMPRESAS = ("joaopessoa",)
API = "https://transparencia.joaopessoa.pb.gov.br:8080/servidores/tabelao-filtragem"
FONTE_PREF = "https://transparencia.joaopessoa.pb.gov.br/#/servidores/listagem"
CAMARA = "https://joaopessoa.pb.leg.br/transparencia/recursos-humanos/"
CARGOS = ("PREFEITO", "VICE-PREFEITO")
POR_PAGINA = 100


def prefeitura(meses: int, orgao: dict, s: Sessao, hoje=None):
    anos: dict[int, dict[int, list[dict]]] = {}

    def do_ano(ano):
        if ano in anos:
            return anos[ano]
        por_mes: dict[int, list[dict]] = {}
        for cargo in CARGOS:
            ofs = 0
            while True:
                q = urllib.parse.urlencode({"limit": POR_PAGINA, "offset": ofs, "ano": ano, "cargo": cargo})
                d = json.loads(s.texto(f"{API}?{q}", cabecalhos={"Accept": "application/json"}) or "{}")
                regs = d.get("result") or []
                for r in regs:
                    m = re.match(r"(\d{4})-(\d{2})", str(r.get("mes_ano_referencia") or ""))
                    if not m or int(m.group(1)) != ano:
                        continue
                    por_mes.setdefault(int(m.group(2)), []).append(
                        {"nome": r.get("nome_servidor"), "cargo": r.get("cargo"), "bruto": r.get("bruto"),
                         "liquido": r.get("liquido")})
                total = int(((d.get("result_length") or [{}])[0] or {}).get("total") or 0)
                ofs += POR_PAGINA
                if not regs or ofs >= total:
                    break
        anos[ano] = por_mes
        return por_mes

    return percorrer(orgao, "joaopessoa", FONTE_PREF, meses, lambda ano, mes: do_ano(ano).get(mes), hoje=hoje)


def cargo_camara(cargo: str, regime: str) -> str:
    c = re.sub(r"\s+", " ", cargo).strip()
    if re.fullmatch(r"(?:[A-ZÀ-Ü] )+[A-ZÀ-Ü]", c):          # "V E R E A D O R"
        c = c.replace(" ", "")
    if "ELETIVO" not in regime.upper():
        return ""                                           # só quem tem mandato
    if not re.match(r"VEREADOR|EDIL", c, re.I):
        c = f"VEREADOR - {c}" if c else "VEREADOR"         # "PRESIDENTE" e outros da Mesa
    return c


def tabela_camara(pagina: str) -> list[dict]:
    out = []
    for c in _tabela.linhas(pagina):
        if len(c) < 7:
            continue
        cargo = cargo_camara(c[1], c[3])
        if cargo:
            out.append({"nome": c[0], "cargo": cargo, "bruto": c[6], "liquido": None, "situacao": c[3]})
    return out


def camara(meses: int, orgao: dict, s: Sessao, hoje=None):
    return percorrer(orgao, "joaopessoa", CAMARA, meses,
                     lambda ano, mes: tabela_camara(s.texto(CAMARA, {"data": f"{mes:02d}{ano}"})), hoje=hoje)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    s = s or Sessao()
    if orgao.get("orgao") == "prefeitura":
        return prefeitura(meses, orgao, s, hoje)
    if orgao.get("orgao") == "camara":
        return camara(meses, orgao, s, hoje)
    raise SemConsulta(f"órgão desconhecido: {orgao.get('orgao')}")
