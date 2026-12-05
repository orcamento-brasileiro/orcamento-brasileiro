"""Robô dos portais próprios de Belo Horizonte (MG): a Prefeitura por uma API JSON e a Câmara, que faz uma pergunta.

Prefeitura — prefeitura.pbh.gov.br/transparencia/servidores mostra, num iframe, o app AngularJS
grp.pbh.gov.br/bh_prd_transparencia/web/servidores-iframe.html. A consulta "Remunerações" é um POST JSON aberto, sem
captcha nem login, em `servlet/app.api.agetapi`:
    {"servico": "PFolhaPagto", "formato": "", "registros": N, "pagina": P,
     "filtros": {"FolhaServExercicio": 2026, "FolhaServMes": 10, "FolhaServTipoCargoNome": "AGENTE POLITICO"}}
A resposta traz `registros` (o total) e `folha_pagamento`, uma linha por pessoa e tipo de folha, com FolhaServNome,
FolhaServTipoCargoNome (o tipo: "AGENTE POLITICO"), FolhaServTipoCargoDesc (o cargo: "PREFEITO", "SECRETARIO"),
FolhaServTipoPgto ("Mensal", "Décimo Terceiro", "Extra"), FolhaServTotalBruto, FolhaServLiquido, FolhaServSituacao e
as rubricas. O robô pede só o tipo AGENTE POLITICO, mês a mês, e guarda prefeito e vice da folha Mensal. Os dados
começam em outubro de 2019 (antes, num portal antigo).

Câmara — www.cmbh.mg.gov.br/extras/remuneracao/index.php abre com uma pergunta de verificação ("Esta é a Câmara
Municipal de ____ Horizonte") que precisa ser respondida para chegar à consulta. É um teste contra robôs: o robô
não responde, e a Câmara fica sem-consulta.
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("belohorizonte",)
API = "https://grp.pbh.gov.br/bh_prd_transparencia/servlet/app.api.agetapi"
CONSULTA = "https://prefeitura.pbh.gov.br/transparencia/servidores"
POR_PAGINA = 100


def _num(s) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def pedido(ano: int, mes: int, pagina: int) -> dict:
    return {"servico": "PFolhaPagto", "formato": "", "registros": POR_PAGINA, "pagina": pagina,
            "filtros": {"FolhaServExercicio": ano, "FolhaServMes": mes, "FolhaServTipoCargoNome": "AGENTE POLITICO"}}


def folha_do_mes(http, ano: int, mes: int) -> list[dict]:
    linhas, pagina = [], 1
    while True:
        st, corpo = http.chamar(API, pedido(ano, mes, pagina))
        if st != 200:
            raise ConnectionError(f"{API}: {st}")
        r = json.loads(corpo)
        dados = r.get("folha_pagamento") or []
        linhas += dados
        if not dados or len(linhas) >= int(r.get("registros") or 0):
            return linhas
        pagina += 1


def coletar(orgao: dict, meses: int, http=None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta de remuneração da Câmara de Belo Horizonte só abre depois de uma pergunta de "
                          "verificação contra robôs")
    http = http or Http(pausa=0.5, tempo=90)
    hoje = hoje or date.today()
    ano, mes = hoje.year, hoje.month
    out, publicados = [], []
    for _ in range(meses + 3):   # o mês corrente e o anterior podem ainda não ter folha
        if len(publicados) >= meses:
            break
        vistos = set()
        for x in folha_do_mes(http, ano, mes):
            if str(x.get("FolhaServTipoPgto") or "").strip().upper() != "MENSAL":
                continue
            cargo = str(x.get("FolhaServTipoCargoDesc") or "").strip()
            m = mandato(cargo)
            if m not in ("prefeito", "vice-prefeito"):
                continue
            nome = str(x.get("FolhaServNome") or "").strip()
            if (nome, cargo) in vistos:
                continue
            vistos.add((nome, cargo))
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="belohorizonte", mandato=m, nome=nome, cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=_num(x.get("FolhaServTotalBruto")),
                liquido=_num(x.get("FolhaServLiquido")), situacao=str(x.get("FolhaServSituacao") or "").strip(),
                fonte=CONSULTA, coletado_em=hoje.isoformat()))
        if vistos:
            publicados.append(f"{ano}-{mes:02d}")
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    if not publicados:
        raise SemConsulta("a folha dos agentes políticos não tem prefeito nem vice-prefeito nos últimos meses")
    return out, {"consulta": CONSULTA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
