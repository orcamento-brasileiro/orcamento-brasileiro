"""O nome da cidade nas emendas é o do IBGE, com acento, e não o que a CGU escreve."""

from orcamento_pipeline import emendas_mapa as m
from orcamento_pipeline import explorador_emendas as e
from orcamento_pipeline.nomes_ibge import nomes_ibge

OFICIAIS = nomes_ibge()


def test_a_lista_tem_todos_os_municipios_com_acento():
    assert len(OFICIAIS) >= 5570
    assert OFICIAIS["2705309"] == "Minador do Negrão"
    assert OFICIAIS["3548807"] == "São Caetano do Sul"


def test_o_codigo_vale_mais_do_que_a_grafia_da_base():
    # A mesma cidade, escrita de dois jeitos pela CGU, sai com um nome só.
    assert {e.nome_da_cidade("2806701", n, OFICIAIS) for n in ("SAO CRISTOVAO", "SÃO CRISTÓVÃO")} == {"São Cristóvão"}
    # Sem código, fica o que a base escreve.
    assert e.nome_da_cidade("", "PRESIDENTE JUSCELINO", OFICIAIS) == "Presidente Juscelino"


def test_mapa_usa_o_nome_oficial_e_guarda_o_da_pagina_da_cidade():
    r = m.nomes_das_cidades({"2705309": ("Minador do Negrao", "AL"), "2400208": ("Assu", "RN"), "9999999": ("Cidade Nova", "XX")},
                            OFICIAIS, {"2705309": "Minador do Negrão", "2400208": "Açu"})
    assert r == {"2705309": {"n": "Minador do Negrão", "u": "AL"},   # o mesmo nome no site: não repete
                 "2400208": {"n": "Assú", "a": "Açu", "u": "RN"},    # o link é /cidades/rn/acu
                 "9999999": {"n": "Cidade Nova", "u": "XX"}}
