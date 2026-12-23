import pytest

from orcamento_pipeline import aplicativo as a


def test_nome_proprio_poe_maiusculas_e_acentos():
    assert a.nome_proprio("FUNDACAO DE APOIO UNIVERSITARIO") == "Fundação de Apoio Universitário"
    assert a.nome_proprio("FUNDO MUNICIPAL DE SAUDE") == "Fundo Municipal de Saúde"
    assert a.nome_proprio("12.345.678 ASSOCIACAO DOS MORADORES") == "Associação dos Moradores"
    assert a.nome_proprio("Ação Moradia") == "Ação Moradia"   # o que já tem acento não muda
    assert a.nome_proprio("ACAO MORADIA") == "Ação Moradia"


def test_acentos_nao_mexe_em_palavra_dentro_de_outra():
    assert a.acentos("Saudeira, areal e Mediar") == "Saudeira, areal e Mediar"
    assert a.acentos("saúde e SAUDE") == "saúde e SAÚDE"
    assert a.acentos("Solucoes, construcao e assistencia") == "Soluções, construção e assistência"
    assert a.acentos("Secretaria da ciencia") == "Secretaria da ciência"


def test_nome_da_cidade_so_onde_e_a_cidade():
    assert a.com_a_cidade("Festival em Uberlandia/MG", "Uberlândia", "MG") == "Festival em Uberlândia/MG"
    assert a.com_a_cidade("ponte no município de sao joao del rei", "São João del Rei", "MG") == "ponte no município de São João del Rei"
    assert a.com_a_cidade("Projeto Esperanca para todos", "Esperança", "PB") == "Projeto Esperança para todos"
    assert a.com_a_cidade("levar esperanca a todos", "Esperança", "PB") == "levar esperanca a todos"
    assert a.com_a_cidade("Quadrilhas de Uberlandia", "Uberlândia", "MG") == "Quadrilhas de Uberlândia"
    assert a.com_a_cidade("Obra em Olho-d'Água", "Olho-d'Água do Borges", "RN") == "Obra em Olho-d'Água"


@pytest.mark.parametrize("objetos, esperado", [
    (["AQUISIÇÃO DE EQUIPAMENTO E MATERIAL PERMANENTE PARA A SAÚDE BUCAL"],
     ("Equipamentos de saúde bucal", "Aquisição de equipamento e material permanente para a saúde bucal")),
    (["REFORMA DA PRAÇA.", "Reforma da  praça"], ("Reforma da praça", "Reforma da praça")),   # o mesmo pedido, escrito de dois jeitos
    (["Asfalto", "Ambulância"], ("", "varios")),
    (["SEM INFORMAÇÃO", ""], ("", "")),
    ([], ("", "")),
])
def test_finalidade(objetos, esperado):
    assert a.finalidade(objetos) == esperado


def test_de_cada_cem_sempre_soma_cem():
    assert a.de_cada_cem([1, 1, 1]) == [34, 33, 33]
    assert sum(a.de_cada_cem([30.4, 21.3, 10.4, 10.3, 9.9, 9.2, 8.5])) == 100
    assert a.de_cada_cem([0, 0]) == [0, 0]


def test_prefeitura_junta_as_areas_menores():
    ficha = {"pop": 1000, "total": [1_200_000], "f": {c: [v] for c, v in {"10": 400, "12": 300, "04": 100, "15": 80, "17": 60, "09": 30, "27": 20, "01": 10}.items()}}
    p = a.prefeitura(ficha, 2025)
    assert p["porMes"] == 100 and p["ano"] == 2025
    assert [x[2] for x in p["areas"]] == [40, 30, 10, 8, 6, 3, 3]
    assert p["areas"][-1][:2] == ["Outras 2 áreas", "como esporte e lazer e Câmara de Vereadores"]
    assert a.prefeitura({"pop": 1000, "f": {}}, 2025) is None


def test_cpf_nunca_sai():
    # 123.456.789-09 é o CPF de exemplo de sempre; 52183002230 é código de CRAS
    assert a.nome_proprio("FULANO DE TAL 12345678909") == "Fulano de Tal"
    assert a.nome_proprio("12.345.678 FULANO DE TAL") == "Fulano de Tal"
    assert a.frase("Entregar a Fulano, CPF 123.456.789-09, na sede") == "Entregar a Fulano, CPF , na sede"
    assert a.frase("Reforma do CRAS (nº 52183002230)") == "Reforma do CRAS (nº 52183002230)"
    assert not a.e_cpf("11111111111")
