"""Robô do portal da Prefeitura de Porto Velho (RO): transparencia.portovelho.ro.gov.br/el/folha-pagamento.

Sem captcha nem login (achado em 05/12/2026). A página lê a API aberta api.portovelho.ro.gov.br/api/v1 (portal 12535):
- `GET /recursos-humanos/meses/12535/{ano}` lista os meses publicados do ano;
- `GET /recursos-humanos/movimentacoes/12535/{ano}/{mes}?vinculo=MANDATO ELETIVO` lista quem estava no regime de
  mandato eletivo no mês (o prefeito, a vice e os conselheiros tutelares), com nome, cargo e matrícula;
- `GET /recursos-humanos/remuneracao/12535/{matricula}/{ano}/{mes}` devolve as remunerações do ano daquela
  matrícula, mês a mês ("Janeiro", "Fevereiro", ...), em campos `valor_rem01`... `valor_rem14`: `valor_rem07` é o
  "Salario Bruto" e `valor_rem13` o "Salário Líquido".
O robô pede a lista do mês, fica com quem tem cargo de prefeito ou vice e pede a remuneração de cada um uma vez por ano.
A Câmara de Porto Velho não está neste portal.
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("portovelho",)
API = "https://api.portovelho.ro.gov.br/api/v1/recursos-humanos"
PORTAL = 12535
FONTE = "https://transparencia.portovelho.ro.gov.br/el/folha-pagamento"
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def valor(campo) -> float | None:
    v = ((campo or {}).get("valor") or {}).get("value") if isinstance(campo, dict) else None
    return float(v) if isinstance(v, (int, float)) else None


def por_mes(remuneracao: dict) -> dict[int, tuple[float | None, float | None]]:
    """{mês: (bruto, líquido)} a partir do bloco "remuneracao" (chaves com o nome do mês)."""
    out = {}
    for nome, campos in (remuneracao or {}).items():
        chave = sem_acento(str(nome)).strip().lower()
        if chave in MESES and isinstance(campos, dict):
            out[MESES.index(chave) + 1] = (valor(campos.get("valor_rem07")), valor(campos.get("valor_rem13")))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Porto Velho não tem a folha da Câmara")
    s = s or Sessao(tempo=120)
    h = {"Accept": "application/json"}
    publicados: dict[int, set[int]] = {}
    rem: dict[tuple[str, int], dict] = {}

    def meses_do_ano(ano):
        if ano not in publicados:
            d = json.loads(s.texto(f"{API}/meses/{PORTAL}/{ano}", cabecalhos=h) or "{}")
            publicados[ano] = {int(x["mes"]) for x in d.get("data") or [] if str(x.get("mes") or "").isdigit()}
        return publicados[ano]

    def eleitos(ano, mes):
        out, pag = [], 1
        while True:
            q = urllib.parse.urlencode({"vinculo": "MANDATO ELETIVO", "page": pag})
            d = json.loads(s.texto(f"{API}/movimentacoes/{PORTAL}/{ano}/{mes:02d}?{q}", cabecalhos=h) or "{}")
            out += [{"nome": x.get("nome"), "cargo": x.get("cargo"), "matricula": str(x.get("matricula") or ""),
                     "situacao": x.get("situacao")} for x in d.get("data") or [] if mandato(str(x.get("cargo") or ""))]
            if pag >= int((d.get("meta") or {}).get("last_page") or 1):
                return out
            pag += 1

    def buscar(ano, mes):
        if mes not in meses_do_ano(ano):
            return []
        out = []
        for p in eleitos(ano, mes):
            chave = (p["matricula"], ano)
            if chave not in rem:      # a primeira vez é o mês mais recente do ano: traz o ano todo até ali
                d = json.loads(s.texto(f"{API}/remuneracao/{PORTAL}/{p['matricula']}/{ano}/{mes:02d}",
                                       cabecalhos=h) or "{}")
                rem[chave] = por_mes((d.get("data") or {}).get("remuneracao") or {})
            bruto, liquido = rem[chave].get(mes, (None, None))
            if bruto is None and liquido is None:
                continue
            out.append({"nome": p["nome"], "cargo": p["cargo"], "bruto": bruto, "liquido": liquido,
                        "situacao": p["situacao"]})
        return out

    return percorrer(orgao, "portovelho", FONTE, meses, buscar, hoje=hoje)
