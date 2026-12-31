"""Quem apoiou as emendas de comissão: cada empenho conta uma vez, o ano sai dos pagamentos e ninguém ganha o que é de vários."""

import pytest

from orcamento_pipeline import emendas_apoio as m
from orcamento_pipeline.cpf import conferir_json

EMENDA, FUNDO = "202550410002", "11217562000108"
PELOTAS = {"nome": "FUNDO MUNICIPAL DE SAUDE", "pf": False, "uf": "RS", "ibge": "4314407", "municipio": "Pelotas", "daqui": True,
           "grupo": "Prefeitura", "comissao": "Comissão de Saúde", "area": "Saúde"}


def linha(apoiador="AFONSO MOTTA", empenho="NE1", pago="100,00", retirada="", tipo="RP8", emenda=EMENDA, cnpj=FUNDO, acao="2E90"):
    return {"Apoiador": apoiador, "Data Retirada do Apoio": retirada, "Empenho": empenho, "Código favorecido": cnpj, "Código da Emenda": emenda,
            "Tipo de Emenda": tipo, "Código Ação": acao, "Valor Pago": pago, "Favorecido": "FUNDO MUNICIPAL DE SAUDE", "Tipo Favorecido": "Pessoa Jurídica",
            "UF Favorecido": "RS", "Município Favorecido": "PELOTAS"}


@pytest.fixture(autouse=True)
def sem_arquivos(monkeypatch):
    monkeypatch.setattr(m, "casador", lambda: lambda nome, uf: "4314407" if nome == "PELOTAS" else None)
    monkeypatch.setattr(m, "nomes_ibge", lambda: {"4314407": "Pelotas"})


def montar(linhas, pagos, quem=None):
    return m.montar(linhas, "2026-12-30", pagos, quem or {k: PELOTAS for k in pagos}, {}, "2026-12")


def itens(doc, ano="2025"):
    return [(doc["acoes"][i[2]], i[3], [doc["nomes"][n] for n in i[4]], i[6]) for i in doc["cidades"]["4314407"][ano]["i"]]


def politico(doc, nome, ano="2025"):
    return doc["politicos"][str(doc["nomes"].index(nome))][ano]


def test_empenho_com_varios_apoiadores_conta_uma_vez():
    doc = montar([linha("AFONSO MOTTA"), linha("DAIANA SANTOS")], {(EMENDA, FUNDO): {2025: 100.0}})
    assert itens(doc) == [("Dia a dia de hospitais e ambulatórios", 100, ["Afonso Motta", "Daiana Santos"], [])]
    assert doc["cidades"]["4314407"]["2025"]["t"] == 100
    # No político, vai para "junto", com o valor inteiro do lugar e o nome dos outros; nunca para o que é só dele.
    x = politico(doc, "Afonso Motta")
    assert x["so"] == [] and x["junto"][0][:3] == ["Pelotas", "RS", "4314407"] and x["junto"][0][4] == 100
    assert [doc["nomes"][n] for n in x["junto"][0][5]] == ["Daiana Santos"]


def test_apoio_retirado_relator_e_comissao_nao_contam():
    linhas = [linha("AFONSO MOTTA"), linha("OSMAR TERRA", retirada="2025-10-21 03:25:00"), linha("COM. DA SAUDE"), linha("FULANO", tipo="RP9", empenho="NE2")]
    doc = montar(linhas, {(EMENDA, FUNDO): {2025: 100.0}})
    assert doc["nomes"] == ["Afonso Motta"] and itens(doc)[0][2] == ["Afonso Motta"]
    assert politico(doc, "Afonso Motta")["so"][0][4] == 100


def test_so_a_comissao_como_apoiadora_e_sem_nome():
    doc = montar([linha("COM. DA SAUDE")], {(EMENDA, FUNDO): {2025: 100.0}})
    assert itens(doc)[0][1:3] == (100, []) and doc["cobertura"]["2025"] == [100, 0]


def test_paga_em_dois_anos_pela_mesma_pessoa():
    doc = montar([linha("MARCON", pago="300,00")], {(EMENDA, FUNDO): {2025: 100.0, 2026: 200.0}})
    assert itens(doc)[0][1:] == (100, ["Marcon"], [1, 2026, 200])
    assert politico(doc, "Marcon")["so"][0][4] == 100 and politico(doc, "Marcon", "2026")["so"][0][4] == 200


def test_grupos_diferentes_no_mesmo_ano_ficam_separados():
    doc = montar([linha("MARCON", "NE1", "60,00"), linha("PAULO PAIM", "NE2", "40,00")], {(EMENDA, FUNDO): {2025: 100.0}})
    assert [x[1:3] for x in itens(doc)] == [(60, ["Marcon"]), (40, ["Paulo Paim"])]


def test_grupos_diferentes_em_varios_anos_nao_dao_para_separar():
    doc = montar([linha("MARCON", "NE1", "60,00"), linha("PAULO PAIM", "NE2", "40,00")], {(EMENDA, FUNDO): {2025: 70.0, 2026: 30.0}})
    assert itens(doc) == [("Dia a dia de hospitais e ambulatórios", 70, ["Marcon", "Paulo Paim"], [2])]
    assert politico(doc, "Marcon") == {"so": [], "junto": [], "fora": 1}


def test_pago_que_nao_esta_na_lista_fica_sem_nome():
    doc = montar([linha("MARCON", pago="60,00")], {(EMENDA, FUNDO): {2025: 100.0}, ("202560060003", FUNDO): {2025: 50.0}})
    assert [x[1:3] for x in itens(doc)] == [(90, []), (60, ["Marcon"])]   # os R$ 40 e os R$ 50 sem nome, da mesma comissão e área, viram um item
    assert doc["cobertura"]["2025"] == [150, 60] and doc["cidades"]["4314407"]["2025"]["t"] == 150


def test_lista_mais_nova_que_os_pagamentos_nao_aumenta_o_total():
    doc = montar([linha("MARCON", pago="100,00")], {(EMENDA, FUNDO): {2025: 80.0}})
    assert itens(doc)[0][1:3] == (80, ["Marcon"]) and doc["cidades"]["4314407"]["2025"]["t"] == 80


def test_ate_2024_o_que_passou_pelo_banco_do_brasil_vai_para_quem_a_lista_diz():
    banco = {**PELOTAS, "nome": "BANCO DO BRASIL SA", "ibge": "5300108", "municipio": "Brasília", "uf": "DF", "daqui": False, "grupo": "Outros órgãos públicos"}
    doc = montar([linha("MARCON", pago="100,00")], {(EMENDA, m.BANCO_DO_BRASIL): {2024: 100.0}}, {(EMENDA, m.BANCO_DO_BRASIL): banco})
    x = politico(doc, "Marcon", "2024")["so"][0]
    assert x[:3] == ["Pelotas", "RS", "4314407"] and x[4] == 100
    assert doc["cobertura"]["2024"] == [100, 100]
    # De 2025 em diante, o banco é quem recebeu mesmo: o nome da lista não muda de lugar.
    doc = montar([linha("MARCON", pago="100,00")], {(EMENDA, m.BANCO_DO_BRASIL): {2025: 100.0}}, {(EMENDA, m.BANCO_DO_BRASIL): banco})
    assert doc["politicos"] == {} and doc["cidades"] == {}


def test_pago_a_uma_empresa_sai_marcado():
    empresa = {**PELOTAS, "nome": "MAQUINAS LTDA", "grupo": "Empresa"}
    doc = montar([linha("MARCON", acao="00SX")], {(EMENDA, FUNDO): {2025: 100.0}}, {(EMENDA, FUNDO): empresa})
    assert doc["cidades"]["4314407"]["2025"]["i"][0][5] == m.EMPRESA and "MAQUINAS" not in str(doc)
    assert doc["acoes"][politico(doc, "Marcon")["so"][0][3]] == "Projetos de desenvolvimento local" + m.DE_EMPRESA


def test_sem_numero_da_emenda_nao_junta():
    assert m.numero_emenda("Sem informação") is None and m.numero_emenda(" 202550410002 ") == EMENDA


@pytest.mark.parametrize("escrito, nome", [("C?LIA XAKRIAB?", "Célia Xakriabá"), ("WEVERTON ROCHA MARQUES", "Weverton"), ("PAULO PAIM", "Paulo Paim")])
def test_a_mesma_pessoa_tem_um_nome_so(escrito, nome):
    assert m.nome_da_pessoa(escrito) == nome


def test_a_carga_do_repositorio():
    """A cópia versionada: sem CPF, a soma de cada cidade fecha com o total e os índices existem."""
    import json
    doc = json.loads(m.REFERENCIA.read_text(encoding="utf-8"))
    conferir_json(doc, "emendas-apoio.json")
    assert not [n for n in doc["nomes"] if "?" in n] and len(set(doc["nomes"])) == len(doc["nomes"])
    for cidade in doc["cidades"].values():
        for x in cidade.values():
            assert abs(x["t"] - sum(i[3] for i in x["i"])) <= len(x["i"]) + 1
            assert all(max(i[4], default=0) < len(doc["nomes"]) for i in x["i"])
    assert all(0 <= n <= t for t, n in doc["cobertura"].values())
