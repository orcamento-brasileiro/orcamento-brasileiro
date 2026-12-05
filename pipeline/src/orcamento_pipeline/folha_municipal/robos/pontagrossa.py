"""Robô do Portal do Servidor da Prefeitura de Ponta Grossa (PR): rh.pontagrossa.pr.gov.br/estatisticas/holerites/1.

Sem captcha nem login. A página "Demonstrativos de pagamento" é uma tabela DataTables que lê, com
`X-Requested-With: XMLHttpRequest`, a mesma URL: `{"aaData": [{numemp, numcad, nomfun, titcar, nomloc, sitafa,
datafa, perref, total_prov, total_desc}]}` com todos os servidores (≈30 mil linhas, 10 MB) no último mês. O botão
"Histórico" de cada linha faz:
1. `POST estatisticas/holerites_preview` com `numemp` e `numcad`: guarda a matrícula na sessão (cookie);
2. `GET estatisticas/holerites_historico` (XHR): `{"aaData": [...]}` com uma linha por mês daquela matrícula.
O robô pega na lista as matrículas de cargo de mandato (`comum.mandato` em `titcar`: "PREFEITO", "VICE-PREFEITO")
que estão ativas (`sitafa` diferente de 7) ou saíram há pouco, e lê o histórico de cada uma.
`total_prov` vira o bruto e `total_prov - total_desc` o líquido. Não há CPF nas respostas. A Câmara de Ponta
Grossa é da Elotech (robô `elotech`).
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("pontagrossa",)
BASE = "https://rh.pontagrossa.pr.gov.br/"
LISTA = BASE + "estatisticas/holerites/1"
XHR = {"X-Requested-With": "XMLHttpRequest"}


def matriculas(lista: dict, quero: set[str], desde: str) -> list[tuple[int, int]]:
    """(numemp, numcad) das linhas de mandato ativas ou que saíram depois de `desde` ("AAAA-MM-DD")."""
    out = []
    for x in (lista or {}).get("aaData") or []:
        if mandato(str(x.get("titcar") or "")) not in quero:
            continue
        if str(x.get("sitafa")) == "7" and str(x.get("datafa") or "")[:10] < desde:
            continue
        par = (int(x["numemp"]), int(x["numcad"]))
        if par not in out:
            out.append(par)
    return out


def por_mes(historico: dict) -> dict[tuple[int, int], list[dict]]:
    out: dict[tuple[int, int], list[dict]] = {}
    for x in (historico or {}).get("aaData") or []:
        p = str(x.get("perref") or "")
        if len(p) < 7:
            continue
        prov, desc = num(x.get("total_prov")), num(x.get("total_desc"))
        out.setdefault((int(p[:4]), int(p[5:7])), []).append({
            "nome": x.get("nomfun"), "cargo": x.get("titcar"), "bruto": prov,
            "liquido": round(prov - desc, 2) if prov is not None and desc is not None else None,
            "situacao": "desligado" if str(x.get("sitafa")) == "7" else ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o Portal do Servidor de Ponta Grossa não tem a folha da Câmara")
    hoje = hoje or date.today()
    s = s or Sessao(tempo=240)
    s.texto(BASE + "estatisticas/demonstrativos")   # a sessão (cookie), como o navegador
    i = hoje.year * 12 + hoje.month - 1 - meses   # o primeiro dia da janela de `meses` meses
    desde = f"{i // 12}-{i % 12 + 1:02d}-01"
    alvos = matriculas(json.loads(s.texto(LISTA, cabecalhos=XHR)), DO_ORGAO["prefeitura"], desde)
    if not alvos:
        raise SemConsulta("a lista de servidores não tem prefeito nem vice-prefeito")
    folha: dict[tuple[int, int], list[dict]] = {}
    for numemp, numcad in alvos:
        s.texto(BASE + "estatisticas/holerites_preview", {"numemp": numemp, "numcad": numcad}, cabecalhos=XHR)
        for k, v in por_mes(json.loads(s.texto(BASE + "estatisticas/holerites_historico", cabecalhos=XHR))).items():
            folha.setdefault(k, []).extend(v)
    return percorrer(orgao, "pontagrossa", LISTA, meses, lambda ano, mes: folha.get((ano, mes)), hoje=hoje)
