import json

import duckdb

from orcamento_pipeline import duas_esferas as d
from orcamento_pipeline import emendas_estaduais as ee
from orcamento_pipeline.politicos import REFERENCIA as POLITICOS

PAGINAS = {p["chave"]: p for p in json.loads(POLITICOS.read_text(encoding="utf-8"))["politicos"]}


def linha(uf, autor, valor=100.0, ibge=None, ano=2023):
    return ee.Linha(uf, ano, autor, False, ibge, 0, "Saúde", False, valor, valor, "1", "", "")


def test_cada_um_tem_pagina_e_no_lado_certo():
    for chave, (uf, _) in d.FOI_ESTADUAL.items():
        assert PAGINAS[chave]["casa"] in ("camara", "senado") and PAGINAS[chave]["uf"] == uf, chave
    for chave in d.FOI_FEDERAL:
        assert PAGINAS[chave]["casa"] in ("assembleia", "governo"), chave
    assert len({(uf, ee.chave_nome(n)) for uf, n in d.FOI_ESTADUAL.values()}) == len(d.FOI_ESTADUAL)


def test_zucco_nao_e_o_delegado_zucco():
    ligacao = ee.ligar([linha("RS", "Tenente Coronel Zucco"), linha("RS", "Delegado Zucco")])
    assert ligacao[("RS", "Tenente Coronel Zucco")] == "camara-220552"
    assert PAGINAS[ligacao[("RS", "Delegado Zucco")]]["nome"] == "Delegado Zucco"


def test_o_mesmo_nome_em_outro_estado_nao_liga():
    assert ("SP", "Any Ortiz") not in ee.ligar([linha("SP", "Any Ortiz")])


def test_quem_foi_para_o_congresso_entra_na_soma_mas_nao_na_lista_da_cidade():
    ls = [linha("RS", "Any Ortiz", 750.0, 4314902)]
    doc = ee.montar(ls, ee.ligar(ls), {"RS": ee.ESTADOS["RS"] if "RS" in ee.ESTADOS else {"nome": "RS", "pago": True}})
    assert doc["deputados"]["camara-220549"]["2023"]["v"] == 750
    assert doc["mun"]["4314902"]["2023"]["aut"] == [["Any Ortiz", 750, None]]


def test_soma_federal(tmp_path):
    arq = str(tmp_path / "e.parquet")
    con = duckdb.connect()
    con.execute(f"""COPY (SELECT * FROM (VALUES
        ('Bruna Furlan', 2016, 'Individual', 'Barueri', 'SP', '3505708', 'Saúde', 100.0),
        ('Bruna Furlan', 2023, 'Pix', 'Barueri', 'SP', '3505708', 'Encargos especiais', 50.0),
        ('Bruna Furlan', 2020, 'Individual', 'São Paulo', 'SP', '', NULL, 30.0),
        ('FATIMA BEZERRA', 2018, 'Individual', 'Natal', 'RN', '2408102', 'Saúde', 10.0),
        ('Outra Pessoa', 2018, 'Individual', 'Natal', 'RN', '2408102', 'Saúde', 999.0))
        t(autor, ano, tipo, municipio, uf, ibge, area, valor)) TO '{arq}' (FORMAT parquet)""")
    s = d.emendas_federais(con, arq)
    b = s["tse-250001611444"]
    assert (b["total"], b["pix"], b["lugares"], b["anos"]) == (180, 50, 2, [2016, 2023])
    assert b["onde"] == [["Barueri", "SP", "3505708", 150], ["São Paulo", "SP", None, 30]]
    assert b["area"] == [["Saúde", 100], ["Encargos especiais", 50], ["Sem área", 30]]
    assert s["tse-200001608810"]["total"] == 10 and len(s) == 2
    assert s["tse-200001608810"]["autor"] == "FATIMA BEZERRA"      # o nome dos dados, que o link da busca procura


def test_copia_de_referencia():
    doc = json.loads(d.REFERENCIA.read_text(encoding="utf-8"))
    est = json.loads(ee.REFERENCIA.read_text(encoding="utf-8"))
    assert set(doc["federal"]) == set(d.FOI_FEDERAL) and set(doc["estadual"]) == set(d.FOI_ESTADUAL)
    assert set(d.FOI_ESTADUAL) <= set(est["deputados"])
    # Todo lugar é uma cidade (ou o DF): o código do estado não aparece como se fosse uma.
    assert all(len(k) == 7 or k == "53" for k in est["mun"])
    assert all(len(str(c)) == 7 or c == 53 for a in est["deputados"].values() for x in a.values() for c, _ in x["cid"])
