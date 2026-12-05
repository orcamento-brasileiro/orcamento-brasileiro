"""Robô da folha da Prefeitura de Uberlândia (MG): o painel "Servidores" do Portal da Transparência.

A página `uberlandia.mg.gov.br/portal-da-transparencia/servidor/` (o site recusa pedidos fora do navegador) só embute
um relatório público do Power BI ("publicar na web", `app.powerbi.com/view?r=...`), sem captcha nem login. O painel
consulta a API pública do Power BI com a chave do relatório no cabeçalho `X-PowerBI-ResourceKey` (achado em
05/12/2026):
- `GET .../public/reports/<chave>/modelsAndExploration`: o id do modelo, do conjunto de dados e do relatório;
- `POST .../public/reports/querydata?synchronous=true`: uma consulta semântica ao modelo, com a resposta no formato
  DSR (linhas comprimidas: `R` repete valores da linha anterior, `Ø` marca nulos).
O robô pede só: nome (`dim_servidores.nm_pessoa`), cargo comissionado e efetivo, mês (`dt_am_referencia`, AAAAMM) e as
somas de `fat_ficha_financeira.vlr_bruto` e `vlr_liquido`, filtrando o tipo de cargo "AGENTE POLÍTICO MANDATO
ELETIVO" (o prefeito é "PREFEITO MUNICIPAL" e o vice "VICE PREFEITO" no cargo comissionado). O modelo tem outras
colunas pessoais (CPF, nascimento, filiação); o robô nunca as pede.
O valor do mês é o da ficha financeira inteira: no mês do adiantamento do 13º ele entra no bruto.
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("uberlandia",)
PAINEL = "https://www.uberlandia.mg.gov.br/portal-da-transparencia/servidor/"
CHAVE = "0efe77ba-5b5c-4719-8720-43d8ec8c0368"
API = "https://wabi-brazil-south-api.analysis.windows.net/public/reports/"
TIPO = "AGENTE POLÍTICO MANDATO ELETIVO"
VOLTA = 24


def _col(fonte: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Source": fonte}}, "Property": prop}}


def consulta(modelo: dict, desde: int) -> dict:
    """O corpo do querydata: os agentes políticos eleitos com bruto e líquido por mês, de `desde` (AAAAMM) em diante."""
    sel = [{**_col("s", "nm_pessoa"), "Name": "nome"},
           {**_col("s", "ds_cargo_comissionado"), "Name": "cargo"},
           {**_col("s", "ds_cargo_efetivo"), "Name": "cargo_efetivo"},
           {**_col("s", "dt_am_referencia"), "Name": "mes"},
           {"Aggregation": {"Expression": _col("f", "vlr_bruto"), "Function": 0}, "Name": "bruto"},
           {"Aggregation": {"Expression": _col("f", "vlr_liquido"), "Function": 0}, "Name": "liquido"}]
    onde = [{"Condition": {"In": {"Expressions": [_col("s", "ds_tipo_cargo_principal")],
                                  "Values": [[{"Literal": {"Value": f"'{TIPO}'"}}]]}}},
            {"Condition": {"Comparison": {"ComparisonKind": 2, "Left": _col("s", "dt_am_referencia"),
                                          "Right": {"Literal": {"Value": f"{desde}L"}}}}}]
    q = {"Version": 2, "From": [{"Name": "s", "Entity": "dim_servidores", "Type": 0},
                                {"Name": "f", "Entity": "fat_ficha_financeira", "Type": 0}],
         "Select": sel, "Where": onde}
    return {"version": "1.0.0", "cancelQueries": [], "modelId": modelo["modelId"],
            "queries": [{"Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
                "Query": q,
                "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(sel)))}]},
                            "DataReduction": {"DataVolume": 3, "Primary": {"Window": {"Count": 3000}}},
                            "Version": 1}}}]},
                "QueryId": "", "ApplicationContext": {"DatasetId": modelo["datasetId"],
                                                      "Sources": [{"ReportId": modelo["reportId"]}]}}]}


def ler_dsr(resposta: dict) -> list[list]:
    """As linhas de uma resposta do querydata (formato DSR), na ordem do Select."""
    ds = resposta["results"][0]["result"]["data"]["dsr"]["DS"][0]
    dicts = ds.get("ValueDicts") or {}
    out, esquema, ant = [], None, None
    for ph in ds.get("PH") or []:
        for linhas in ph.values():
            for row in linhas:
                if "S" in row:
                    esquema = row["S"]
                if esquema is None:
                    continue
                if "C" in row or "R" in row or "Ø" in row:
                    rep, nul, it = row.get("R", 0), row.get("Ø", 0), iter(row.get("C", []))
                    vals = []
                    for i in range(len(esquema)):
                        if rep >> i & 1:
                            vals.append(ant[i] if ant else None)
                        elif nul >> i & 1:
                            vals.append(None)
                        else:
                            vals.append(next(it, None))
                else:
                    vals = [row.get(e["N"]) for e in esquema]
                vals = [dicts[e["DN"]][v] if "DN" in e and isinstance(v, int) else v for e, v in zip(esquema, vals)]
                out.append(vals)
                ant = vals
    if ds.get("RT"):
        raise ConnectionError("a resposta do Power BI veio cortada (há mais linhas que a janela pedida)")
    return out


def _valor(v):
    try:
        return round(float(v), 2) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o painel de servidores da Prefeitura de Uberlândia não tem a folha da Câmara")
    s = s or Sessao(pausa=1.0, tempo=120)
    h = {"X-PowerBI-ResourceKey": CHAVE, "Accept": "application/json"}
    st, _, corpo = s.pedir(f"{API}{CHAVE}/modelsAndExploration?preferReadOnlySession=true", cabecalhos=h)
    if st >= 400:
        raise ConnectionError(f"modelsAndExploration: {st}")
    mx = json.loads(_descomprimir(corpo))
    modelo = {"modelId": mx["models"][0]["id"], "datasetId": mx["models"][0]["dbName"],
              "reportId": mx["exploration"]["report"]["objectId"]}
    hoje = hoje or date.today()
    a, m = hoje.year, hoje.month - VOLTA
    while m <= 0:
        a, m = a - 1, m + 12
    st, _, corpo = s.pedir(API + "querydata?synchronous=true", json_corpo=consulta(modelo, a * 100 + m), cabecalhos=h)
    if st >= 400:
        raise ConnectionError(f"querydata: {st}")
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for nome, cargo, efetivo, mes, bruto, liquido in ler_dsr(json.loads(_descomprimir(corpo))):
        if not mes:
            continue
        mes = int(mes)
        por_mes.setdefault((mes // 100, mes % 100), []).append(
            {"nome": nome, "cargo": cargo or efetivo, "bruto": _valor(bruto), "liquido": _valor(liquido)})
    if not por_mes:
        raise SemConsulta("o painel de servidores não traz agentes políticos eleitos nos últimos meses")
    return percorrer(orgao, EMPRESAS[0], PAINEL, meses, lambda ano, mes: por_mes.get((ano, mes)), hoje=hoje,
                     vazios_max=VOLTA)


def _descomprimir(corpo: bytes) -> bytes:
    if corpo[:2] == b"\x1f\x8b":
        import gzip
        return gzip.decompress(corpo)
    return corpo
