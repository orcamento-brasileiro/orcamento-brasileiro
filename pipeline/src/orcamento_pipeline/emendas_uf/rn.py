"""Emendas dos deputados estaduais do Rio Grande do Norte.

O portal da transparência (https://www.transparencia.rn.gov.br/emendas-estado) só embute um painel Power BI público, de
2023 em diante. O que o painel tem de difícil:
- a mesma emenda se repete: uma linha por beneficiário, por documento ou por link, cada uma com o valor inteiro. Somar
  tudo dá quase o dobro. Aqui cada valor conta uma vez por emenda, órgão, tipo e natureza da despesa; com isso, os
  deputados ficam com totais quase iguais em cada ano (R$ 3,5 mi em 2023, R$ 4,1 mi em 2024, R$ 4,6 mi em 2025), que é
  como a cota individual funciona;
- em 2026, treze emendas individuais não cabem na cota (R$ 147,96 milhões para 24 deputados, ou R$ 6,17 milhões cada):
  doze têm de R$ 7 milhões a R$ 50 milhões, e três da Secretaria da Tributação (uma delas de R$ 3 milhões) vêm sem o tipo
  da emenda. Nenhuma tem valor empenhado. Parecem mudanças na lei do orçamento, e ficam de fora. Sem elas, nenhum
  deputado passa muito da cota;
- as colunas do empenhado e do pago estão quase todas zeradas (R$ 4,7 milhões pagos no total, só em 2026): o estado
  entra só com o valor indicado.
O documento de quem recebe não é guardado, nem o nome quando é uma pessoa: na leitura viram só o tipo (prefeitura, entidade
ou estado) e a cidade.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

from .. import emendas_estaduais as ee
from .. import powerbi
from ..cidade_no_texto import _nomes, cidade_no_texto, limpo

META = {"nome": "Rio Grande do Norte", "fonte": "Portal da Transparência do Rio Grande do Norte, painel de emendas parlamentares estaduais",
        "url": "https://www.transparencia.rn.gov.br/emendas-estado", "pago": False, "pix": True}
NOTA = ("O Rio Grande do Norte publica o valor indicado de cada emenda, mas quase não preenche quanto já foi pago. O painel repete "
        "a mesma emenda em várias linhas, e aqui cada uma conta uma vez só. Ficaram fora treze emendas de 2026 que não cabem na cota "
        "de um deputado (a maior é de R$ 50 milhões) e não têm nenhum valor empenhado.")
APELIDOS = {"dr-kerginaldo": "Dr Keginaldo Jacome"}      # no TSE o nome de urna está escrito assim

CHAVE = "82f61cf7-abf7-4532-89be-965826abf79d"
# O endereço que serve este painel. A rota que powerbi.host_do_link consulta responde 401 para ele.
HOST = "https://wabi-brazil-south-d-primary-api.analysis.windows.net"
TETO_INDIVIDUAL = 7_000_000
COLUNAS = ["Exercicio", "Codigo Emenda", "Tipo de autoria", "Tipo de Emenda", "Nome Deputado Padronizado", "Orgao", "Area temática",
           "Natureza da Despesa", "Localidade beneficiada", "Descrição", "Objeto da Despesa", "Beneficiário", "Valor alocado"]


# Quem recebe e é do estado, ou da prefeitura, sem o nome dizer.
DO_ESTADO = re.compile(r"^(RIO GRANDE DO NORTE )?(SECRETARIA D[AEO]|SEEC|SESAP|SETHAS)\b|FUNDACAO JOSE AUGUSTO|EMPROTUR|EMPRESA POTIGUAR|BATALHAO|"
                       r"EMATER|FUNDASE|CENTRO ESTADUAL")
ENTIDADE = re.compile(r"ASSOC|INSTITUTO|FUNDACAO|LIGA|CLUBE|SINDICATO|COOPERATIVA|DIOCESE|PAROQUIA|IGREJA|CENTRO|CASA|GRUPO|HOSPITAL|"
                      r"MATERNIDADE|UNIAO|FEDERACAO|CAIXA ESCOLAR|APAE|ABRIGO|SOCIEDADE|SERVICO DE ASSISTENCIA|PROJETO|CONSELHO|ONG\b")
DA_PREFEITURA = re.compile(r"MUNIC|PREFEITURA|CAPITANIA DAS ARTES")


def uma_cidade(texto: str) -> int | None:
    """A cidade de uma descrição longa, só quando ela não cita nenhuma outra nem o estado todo."""
    t = limpo(texto)
    nomes, busca = _nomes("RN")
    if re.search(r"TODO (O )?ESTADO", t) or len({nomes[n] for n in busca.findall(t)}) > 1:
        return None
    return cidade_no_texto(texto, "RN")


def cidade(localidade: str, beneficiario: str, textos: list[str], ibge_de) -> int | None:
    """ "CAICÓ/RN" na coluna; se ela diz "em processo de coleta", o nome de quem recebe ou a descrição, quando citam uma só."""
    m = re.fullmatch(r"\s*([^/]+?)\s*/\s*RN\s*", localidade)
    if m:
        return ibge_de(m.group(1), "RN")
    if re.search(r"ESTADO|MUNIC[IÍ]PIOS|/RN.*/RN", localidade, re.I):
        return None
    return cidade_no_texto(localidade, "RN") or cidade_no_texto(beneficiario, "RN") or next((i for i in map(uma_cidade, textos) if i), None)


def grupo(tipo: str, natureza: str, beneficiario: str) -> int | None:
    if "Especiais" in tipo or "Fundo a Fundo" in tipo or "Munic" in natureza:
        return 0
    nome = limpo(re.sub(r"^[\d./\s-]+", "", beneficiario))
    if nome and "COLETA" not in nome:
        if nome.startswith("ASSOCIACAO"):
            return 1
        if DA_PREFEITURA.search(nome) or DO_ESTADO.search(nome):
            return 0 if DA_PREFEITURA.search(nome) else 2
        # Uma empresa paga por serviço, compra, obra ou sentença: é gasto do próprio estado.
        direto = not ENTIDADE.search(nome) and not re.search(r"Priv|Contribui|Aux[ií]lios$|Subven", natureza)
        return 2 if direto else ee.grupo_pelo_nome(nome)
    return 1 if re.search(r"Priv", natureza) else None


def baixar(ibge_de) -> list[dict]:
    def pedir(caminho: str, corpo: dict | None = None) -> dict:
        return powerbi._pedir(CHAVE, caminho, corpo, HOST)
    modelo = pedir(f"/public/reports/{CHAVE}/modelsAndExploration?preferReadOnlySession=true")["models"][0]["id"]
    sel = [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}, "Name": f"t.{c}"} for c in COLUNAS]
    linhas: list[list] = []
    reinicio = None
    while True:
        janela: dict = {"Count": 30000, **({"RestartTokens": reinicio} if reinicio else {})}
        d = pedir("/public/reports/querydata?synchronous=true", {"version": "1.0.0", "modelId": modelo, "queries": [{"Query": {
            "Commands": [{"SemanticQueryDataShapeCommand": {
                "Query": {"Version": 2, "From": [{"Name": "t", "Entity": "Emendas Parlamentares", "Type": 0}], "Select": sel},
                "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(sel)))}]},
                            "DataReduction": {"DataVolume": 3, "Primary": {"Window": janela}}, "Version": 1}}}]}}]})
        ds = d["results"][0]["result"]["data"]["dsr"]["DS"][0]
        linhas += powerbi.ler_dsr(ds)
        reinicio = ds.get("RT")
        if not reinicio:
            break
    saida = []
    for l in linhas:
        r = {k: ("" if v is None else v) for k, v in zip(COLUNAS, l)}
        benef, textos = str(r.pop("Beneficiário")), [str(r.pop("Descrição")), str(r.pop("Objeto da Despesa"))]
        r["ibge"] = cidade(str(r["Localidade beneficiada"]), benef, textos, ibge_de)
        r["grupo"] = grupo(str(r["Tipo de Emenda"]), str(r["Natureza da Despesa"]), benef)
        r["quem"], r["que"] = ee.recebedor(benef), ee.finalidade(textos[1])
        r["Valor alocado"] = float(r["Valor alocado"] or 0)
        saida.append(r)
    return saida


def montar(linhas: list[dict]) -> list[ee.Linha]:
    coletivas = {(r["Exercicio"], r["Codigo Emenda"]) for r in linhas if r["Tipo de autoria"] == "Coletivo"}
    partes: dict[tuple, list[dict]] = defaultdict(list)
    for r in linhas:
        if not str(r["Exercicio"]).isdigit() or r["Valor alocado"] <= 0 or "REMANEJADA" in r["Localidade beneficiada"].upper():
            continue
        coletiva = (r["Exercicio"], r["Codigo Emenda"]) in coletivas
        autor = "Emenda coletiva" if coletiva else r["Nome Deputado Padronizado"]
        partes[(int(r["Exercicio"]), r["Codigo Emenda"], autor, coletiva, r["Orgao"], r["Tipo de Emenda"], r["Natureza da Despesa"],
                r["Valor alocado"])].append(r)
    saida = []
    for (ano, numero, autor, coletiva, _, tipo, _, valor), rs in partes.items():
        if not coletiva and (valor >= TETO_INDIVIDUAL or not tipo):
            continue
        coletiva = coletiva or autor in ("Sessão Plenária", "Mandato Coletivo")
        cidades = {r["ibge"] for r in rs if r["ibge"]}
        pix = tipo == "Transferências Especiais"
        tipos = {r["grupo"] for r in rs if r["grupo"] is not None}
        nomes, fins = {r.get("quem", "") for r in rs}, {r.get("que", "") for r in rs}
        area = "" if rs[0]["Area temática"] == "Em Fase de Inicialização" else rs[0]["Area temática"]
        saida.append(ee.Linha("RN", ano, autor, coletiva, cidades.pop() if len(cidades) == 1 else None,
                              tipos.pop() if len(tipos) == 1 else None, "Transferência especial" if pix else ee.area_sp(area, None), pix, valor, None,
                              numero, nomes.pop() if len(nomes) == 1 else "", fins.pop() if len(fins) == 1 else ""))
    return saida


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    destino = ee.PASTA / "RN" / "emendas.json"
    if forcar or not destino.exists():
        ee.guardar_json(baixar(ibge_de), destino)
    return montar(json.loads(destino.read_text(encoding="utf-8")))
