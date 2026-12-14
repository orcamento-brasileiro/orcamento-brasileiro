"""Robô da folha dos municípios do Maranhão no painel público (Metabase) do TCE-MA.

O TCE-MA publica, num Metabase aberto, o painel "Contas de Gestão" de cada ano, com a folha que prefeituras e Câmaras
mandam ao tribunal. O cartão "Remuneração Servidores" traz uma linha por vínculo, folha e mês: ente, ug, matriz
("PREFEITURA MUNICIPAL", "CAMARA MUNICIPAL"), mes, nome_folha ("Folha Mensal (Normal)", "Folha Adiantamento 13º",
"Folha Rescisão"...), nome, cargo, ocupacao (só em 2026), salario_contribuicao e remuneracao_bruta (e um cpf, que o
robô nunca lê nem guarda). Só há 2025 e 2026, cada ano num painel (uuid) próprio; o de 2027 terá de entrar em
PAINEIS.

A consulta é a API pública do próprio painel, por GET, sem login:
`/api/public/dashboard/<uuid>/dashcard/<id>/card/<id>?parameters=<json>`. Os ids do cartão e dos filtros mudam de um
painel para outro e saem de `/api/public/dashboard/<uuid>`. Os filtros usados são o ente (o nome do município, como
na lista do painel) e o cargo, que busca por trecho e sem distinguir maiúsculas: "PREFEIT" traz o prefeito, o vice e
o gabinete inteiro; "VEREAD", os vereadores e os assessores. O robô reconhece o mandato com `comum.mandato(cargo)` e,
se o cargo não disser (ex.: "AGENTE POLITICO"), pela ocupação padronizada ("Prefeito", "Vice-prefeito", "Vereador").
O nome vem na folha: não é preciso casar com a lista do TSE. A resposta corta em 2.000 linhas; se chegar ao corte, o
robô pede mês a mês.

O valor do mês é a `remuneracao_bruta` das folhas normais ("Folha Mensal (Normal)", "Folha Normal", "Folha Mensal -
vereadores"...). 13º, férias, rescisão, adiantamento e folha complementar ficam de fora. Se a pessoa aparece em mais
de uma folha normal no mês, vale a maior. O líquido não é publicado: fica vazio (None).
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento, so_letras

EMPRESAS = ("tcema",)
EMPRESA = "tcema"
BASE = "https://metabase.apps.tcema.tc.br"
# Um painel por ano ("Dashboard - Contas de Gestão - AAAA").
PAINEIS = {2026: "2ff81b82-7741-4464-987a-49df968abada", 2025: "739f0682-739f-4d2b-bcd9-3003d2f5de1d"}
CARTAO = "Remuneração Servidores"
LIMITE = 2000   # o Metabase público não devolve mais que isso por consulta
# Trechos de cargo pedidos ao painel para cada órgão (a busca é por trecho).
TERMOS = {"prefeitura": ("PREFEIT", "POLITIC"), "camara": ("VEREAD", "PRESIDENTE", "POLITIC")}
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# Colunas lidas (o cpf nunca entra: a leitura é por nome de coluna, só destas).
COLUNAS = ("ente", "ug", "matriz", "mes", "nome_folha", "nome", "cargo", "ocupacao", "remuneracao_bruta")
OCUPACAO = {"PREFEITO": "prefeito", "VICE-PREFEITO": "vice-prefeito", "VEREADOR": "vereador"}
_EXTRA = re.compile(r"\b13\b|13\s*[ºOª°]|DECIMO|FERIAS|RESCIS|COMPLEMENT|ADIANT|RETROAT|DIFEREN")

_cache: dict = {}
_trava = threading.Lock()


def folha_extra(nome_folha: str) -> bool:
    """13º, férias, rescisão, adiantamento, complementar: não são o valor do mês."""
    return bool(_EXTRA.search(sem_acento(nome_folha or "")))


def _json(http: Http, caminho: str) -> dict:
    status, corpo = http.chamar(BASE + caminho)
    if status not in (200, 202):
        raise RuntimeError(f"TCE-MA respondeu {status} em {caminho[:120]}")
    d = json.loads(corpo)
    if isinstance(d, dict) and (d.get("status") == "failed" or d.get("error")):
        raise RuntimeError(f"consulta do TCE-MA falhou: {str(d.get('error'))[:200]}")
    return d


def painel(http: Http, ano: int) -> dict:
    """{"uuid", "dashcard", "card", "filtros": {tag: (id, tipo)}, "entes": {so_letras(nome): nome}} do painel do ano."""
    with _trava:
        if ano in _cache:
            return _cache[ano]
        uuid = PAINEIS[ano]
        d = _json(http, f"/api/public/dashboard/{uuid}")
        dc = next((x for x in d.get("dashcards", []) if (x.get("card") or {}).get("name") == CARTAO), None)
        if not dc:
            raise RuntimeError(f"o painel {ano} do TCE-MA não tem mais o cartão '{CARTAO}'")
        tipos = {p["id"]: p["type"] for p in d.get("parameters", [])}
        filtros = {}
        for m in dc.get("parameter_mappings", []):
            alvo = m.get("target") or []
            if len(alvo) == 2 and alvo[0] == "variable":
                filtros[alvo[1][1]] = (m["parameter_id"], tipos.get(m["parameter_id"], "string/="))
        if "ente" not in filtros or "cargo" not in filtros:
            raise RuntimeError(f"o cartão '{CARTAO}' do painel {ano} não filtra mais por ente e cargo")
        vals = _json(http, f"/api/public/dashboard/{uuid}/params/{filtros['ente'][0]}/values")
        entes = {so_letras(v[0]): v[0] for v in vals.get("values", []) if v and v[0]}
        p = {"uuid": uuid, "dashcard": dc["id"], "card": dc["card"]["id"], "filtros": filtros, "entes": entes}
        _cache[ano] = p
        return p


def consultar(http: Http, p: dict, **filtros) -> list[dict]:
    """As linhas do cartão com estes filtros ({tag: valor}), só com as COLUNAS (sem o cpf)."""
    params = []
    for tag, valor in filtros.items():
        pid, tipo = p["filtros"][tag]
        params.append({"id": pid, "type": tipo, "value": [valor], "target": ["variable", ["template-tag", tag]]})
    url = (f"/api/public/dashboard/{p['uuid']}/dashcard/{p['dashcard']}/card/{p['card']}"
           f"?parameters={urllib.parse.quote(json.dumps(params, ensure_ascii=False))}")
    data = _json(http, url).get("data") or {}
    nomes = [c["name"] for c in data.get("cols", [])]
    i = {c: nomes.index(c) for c in COLUNAS if c in nomes}
    return [{c: r[k] for c, k in i.items()} for r in data.get("rows", [])]


def linhas_do_ano(http: Http, p: dict, ente: str, termo: str) -> list[dict]:
    regs = consultar(http, p, ente=ente, cargo=termo)
    if len(regs) >= LIMITE and "mes" in p["filtros"]:   # chegou ao corte: mês a mês
        regs = [r for mes in range(1, 13) for r in consultar(http, p, ente=ente, cargo=termo, mes=mes)]
    return regs


def classificar(cargo: str, ocupacao: str | None) -> str | None:
    m = mandato(cargo)
    if m:
        return m
    return OCUPACAO.get(sem_acento(ocupacao or "").strip())


def da_camara(r: dict) -> bool:
    return "CAMARA" in sem_acento(f"{r.get('matriz') or ''} {r.get('ug') or ''}")


def link_painel(uuid: str, ente: str) -> str:
    return f"{BASE}/public/dashboard/{uuid}?ente={urllib.parse.quote(ente)}"


def coletar(orgao: dict, meses: int, hoje: date | None = None, http: Http | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    http = http or Http(pausa=1.5, tentativas=2, tempo=150)
    quero = DO_ORGAO[orgao["orgao"]]
    camara = orgao["orgao"] == "camara"
    # competência -> {(nome, cargo): (bruto, nome_folha, uuid, mandato)}
    por_mes: dict[str, dict[tuple[str, str], tuple[float, str, str, str]]] = {}
    cargos: set[str] = set()
    entes: dict[str, str] = {}   # uuid do painel -> nome do ente nele
    incompleto = False
    for ano in sorted((a for a in PAINEIS if a <= hoje.year), reverse=True):
        if len(por_mes) >= meses:
            break
        try:
            p = painel(http, ano)
            ente = p["entes"].get(so_letras(orgao["municipio"]))
            regs = [r for t in TERMOS[orgao["orgao"]] for r in linhas_do_ano(http, p, ente, t)] if ente else []
        except (ConnectionError, RuntimeError):
            if not por_mes:
                raise
            # o painel do ano anterior só completa a janela (e às vezes não responde): fica o que já veio
            incompleto = True
            break
        if not ente:
            continue
        entes[p["uuid"]] = ente
        vistos = set()
        for r in regs:
            cargo = re.sub(r"\s+", " ", r.get("cargo") or "").strip()
            nome = re.sub(r"\s+", " ", r.get("nome") or "").strip()
            folha = re.sub(r"\s+", " ", r.get("nome_folha") or "").strip()
            chave = (r.get("mes"), folha, nome, cargo, r.get("remuneracao_bruta"))
            if chave in vistos:   # os termos se sobrepõem ("VEREADOR PRESIDENTE")
                continue
            vistos.add(chave)
            m = classificar(cargo, r.get("ocupacao"))
            if m not in quero or da_camara(r) != camara or not nome or folha_extra(folha):
                continue
            try:
                mes = int(r.get("mes"))
                bruto = float(r.get("remuneracao_bruta") or 0)
            except (TypeError, ValueError):
                continue
            if not 1 <= mes <= 12 or bruto <= 0:
                continue
            comp = f"{ano}-{mes:02d}"
            atual = por_mes.setdefault(comp, {}).get((nome, cargo))
            if not atual or bruto > atual[0]:
                por_mes[comp][(nome, cargo)] = (bruto, folha, p["uuid"], m)
    if not entes:
        raise SemConsulta(f"{orgao['municipio']} não está entre os entes do painel do TCE-MA")
    competencias = sorted(por_mes, reverse=True)[:meses]
    out: list[Linha] = []
    for comp in competencias:
        for (nome, cargo), (bruto, folha, uuid, m) in sorted(por_mes[comp].items()):
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA,
                mandato=m, nome=nome, cargo=cargo, competencia=comp, bruto=round(bruto, 2), liquido=None,
                situacao=folha, fonte=link_painel(uuid, entes[uuid]), coletado_em=hoje.isoformat()))
    ente = next(iter(entes.values()))
    consulta = f"TCE-MA, painel Contas de Gestão (Metabase público), cartão '{CARTAO}', ente {ente}"
    if incompleto:
        consulta += " (o painel do ano anterior não respondeu)"
    return out, {"consulta": consulta,
                 "ultimo_mes": competencias[0] if competencias else "", "meses_publicados": len(competencias),
                 "cargos": "; ".join(sorted(cargos))}
