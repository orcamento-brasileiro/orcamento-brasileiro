"""As emendas na página do político são da pessoa, e não do nome: homônimos separados, nomes diferentes somados."""

import json

import duckdb
import pytest

from orcamento_pipeline import autores_emendas, politicos as p, rfb

COLUNAS = ("emenda VARCHAR, ano INTEGER, mes INTEGER, autor VARCHAR, tipo VARCHAR, favorecido VARCHAR, codigo VARCHAR, grupo VARCHAR, uf VARCHAR, "
           "municipio VARCHAR, ibge VARCHAR, area VARCHAR, valor DOUBLE")


def pago(autor, emenda, valor, ano=2024, tipo="Individual", uf="SC", municipio="Joinville", ibge="4209102", area="Saúde"):
    return (emenda, ano, 5, autor, tipo, "MUNICIPIO", "83169623000110", "Prefeitura", uf, municipio, ibge, area, valor)


def pessoa(nome, uf, camara=(), senado=(), nomes=()):
    return {"nome": nome, "uf": uf, "nomes": [nome, *nomes], "camara": list(camara), "senado": [list(x) for x in senado]}


def pagina(chave, nome, uf, atual=True, outros=(), **anos):
    return {"chave": chave, "casa": chave.split("-")[0], "id": chave.split("-")[1], "nome": nome, "uf": uf, "partido": "PX", "slug": f"{p.slug(nome)}-{chave}",
            "atual": atual, "outros": list(outros), "tse": None, "autor": "Nome Velho", "anos": {a[1:]: x for a, x in anos.items()} or {"2024": {"cota": {"total": 1}}}}


CADASTRO = {"pessoas": {
    "camara-1": pessoa("Mariana Carvalho", "RO", [55, 56]),
    "camara-2": pessoa("Mariana Carvalho", "MA", [57]),
    "camara-3": pessoa("Átila Lira", "PI", [54, 55, 56]),                                  # pai e filho, no mesmo estado
    "camara-4": pessoa("Átila Lira", "PI", [57]),
    "camara-5": pessoa("Paulinho da Força", "SP", [56, 57], nomes=["Paulo Pereira da Silva"]),
    "camara-6": pessoa("Reinhold Stephanes", "PR", [54, 55]),
    "camara-7": pessoa("Reinhold Stephanes", "PR", [56, 57], nomes=["Reinhold Stephanes Junior"]),
    "camara-8": pessoa("Dorinha", "TO", [56]),                                                    # a mesma de senado-8
    "senado-8": pessoa("Dorinha", "TO", senado=[("2023-02-01", "")]),
}}


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    def f(politicos, *linhas):
        cadastro, arq, con = tmp_path / "cadastro.json", tmp_path / "p.parquet", duckdb.connect()
        cadastro.write_text(json.dumps(CADASTRO), encoding="utf-8")
        monkeypatch.setattr(autores_emendas, "CADASTRO", cadastro)
        con.execute(f"CREATE TABLE x ({COLUNAS})")
        con.executemany(f"INSERT INTO x VALUES ({', '.join('?' * 13)})", [list(x) for x in linhas])
        con.execute(f"COPY x TO '{arq}' (FORMAT parquet)")
        p.por_emendas(con, politicos, str(arq))
        return politicos
    return f


def totais(x):
    return {a: y["emendas"]["total"] for a, y in x["anos"].items() if "emendas" in y}


def test_homonima_sem_emendas_nao_fica_com_as_da_outra(rodar):
    ro, ma = rodar([pagina("camara-1", "Mariana Carvalho", "RO"), pagina("camara-2", "Mariana Carvalho", "MA")],
                   pago("Mariana Carvalho", "202337250001", 100, uf="RO", municipio="Porto Velho", ibge="1100205"))
    assert totais(ro) == {"2024": 100} and ro["autor"] == "Mariana Carvalho" and "homonimos" not in ro
    assert totais(ma) == {} and ma["autor"] is None
    assert ma["homonimos"] == [{"nome": "Mariana Carvalho", "uf": "RO", "pagina": "/politicos/ro/mariana-carvalho-camara-1",
                                "anos": [2024], "feitas": [2023, 2023], "junto": False}]


def test_pai_e_filho_com_o_mesmo_nome_e_estado(rodar):
    pai, filho = rodar([pagina("camara-3", "Átila Lira", "PI"), pagina("camara-4", "Átila Lira", "PI")],
                       pago("Atila Lira", "202019350001", 10), pago("Atila Lira", "202319350002", 5), pago("Atila Lira", "202443090001", 70))
    assert totais(pai) == {"2024": 15} and totais(filho) == {"2024": 70}
    assert pai["feitas"] == [2020, 2023] and pai["homonimos"][0]["feitas"] == [2024, 2024]
    assert pai["homonimos"][0]["junto"] and filho["homonimos"][0]["junto"]      # a busca pelo nome soma os dois
    assert (filho["anos"]["2024"]["emendas"]["posicao"], pai["anos"]["2024"]["emendas"]["posicao"], pai["anos"]["2024"]["emendas"]["de"]) == (1, 2, 2)


def test_pagina_do_filho_nao_mostra_as_do_pai(rodar):
    """A página é "Reinhold Stephanes", o nome do pai na CGU; as emendas do filho estão em nome de "Reinhold Stephanes Junior"."""
    [filho] = rodar([pagina("camara-7", "Reinhold Stephanes", "PR")],
                    pago("Reinhold Stephanes", "201618740001", 9), pago("Reinhold Stephanes Junior", "202141920001", 40))
    assert totais(filho) == {"2024": 40} and filho["autor"] == "Reinhold Stephanes Junior"
    assert [(h["feitas"], h["junto"]) for h in filho["homonimos"]] == [([2016, 2016], False)]


def test_nomes_da_mesma_pessoa_sao_somados(rodar):
    [x] = rodar([pagina("camara-5", "Paulinho da Força", "SP")],
                pago("Paulinho da Forca", "202311110001", 32), pago("Paulo Pereira da Silva", "202011110001", 11, tipo="Pix"),
                pago("Paulo Pereira da Silva", "202011110001", 8, ano=2022), pago("Paulinho da Forca", "202311110001", 6, ano=2025))
    e = x["anos"]["2024"]["emendas"]
    assert (e["total"], e["pix"], e["lugares"], e["onde"], e["area"]) == (43, 11, 1, [["Joinville", "SC", "4209102", 43]], [["Saúde", 43]])
    assert e["nomes"] == [["Paulinho da Forca", 32], ["Paulo Pereira da Silva", 11]]
    assert "nomes" not in x["anos"]["2025"]["emendas"]                      # só um nome nesse ano, o da página
    assert "2022" not in x["anos"]                                          # a página começa em PRIMEIRO_ANO
    assert x["autor"] == "Paulinho da Forca" and x["nomes"] == ["Paulinho da Forca", "Paulo Pereira da Silva"]


def test_so_a_pagina_do_cargo_atual_recebe_as_emendas_das_duas_casas(rodar):
    outro = lambda chave, atual: {"chave": chave, "cargo": "x", "periodo": None, "atual": atual, "slug": f"dorinha-{chave}"}
    antiga, atual = rodar([pagina("camara-8", "Dorinha", "TO", atual=False, outros=[outro("senado-8", True)]),
                           pagina("senado-8", "Dorinha", "TO", outros=[outro("camara-8", False)])],
                          pago("Dorinha", "202255550001", 3), pago("Dorinha", "202466660001", 4))
    assert totais(antiga) == {} and antiga["autor"] is None
    assert totais(atual) == {"2024": 7}


def test_emenda_de_grupo_e_a_sem_autor_nao_contam(rodar):
    [x] = rodar([pagina("camara-4", "Átila Lira", "PI")], pago("Atila Lira", "202443090001", 70), pago("Atila Lira", "202443090002", 500, tipo="Comissão"),
                pago("Bancada do Piauí", "202471190001", 900, tipo="Bancada"), pago("Sem Informação", "S/I", 800))
    e = x["anos"]["2024"]["emendas"]
    assert (e["total"], e["posicao"], e["de"]) == (70, 1, 1)


def test_refazer_tira_o_que_havia_antes(rodar):
    velha = pagina("camara-2", "Mariana Carvalho", "MA", a2024={"cota": {"total": 1}, "emendas": {"total": 999}}, a2026={"emendas": {"total": 999}})
    [x] = rodar([velha | {"nomes": ["x"], "homonimos": ["x"], "feitas": [1, 2]}], pago("Átila Lira", "202443090001", 1))
    assert x["anos"] == {"2024": {"cota": {"total": 1}}}
    assert x["autor"] is None and not {"nomes", "homonimos", "feitas"} & x.keys()


@pytest.mark.parametrize("antigo, uf, ibge", [
    ("PRESIDENTE JUSCELINO", "RN", "2410306"), ("AUGUSTO SEVERO", "RN", "2401305"), ("JANUÁRIO CICCO", "RN", "2405306"), ("SERIDÓ", "PB", "2515401"),
    ("SERRA CAIADA", "RN", "2410306"), ("PRESIDENTE JUSCELINO", "MA", "2109205"), ("CAMPO GRANDE", "MS", "5002704"),
])
def test_cidade_com_o_nome_antigo_tem_codigo(antigo, uf, ibge, tmp_path, monkeypatch):
    nomes = tmp_path / "nomes.json"
    nomes.write_text(json.dumps({"mun": {
        "2410306": ["Serra Caiada", "RN"], "2401305": ["Campo Grande", "RN"], "2405306": ["Boa Saúde", "RN"], "2515401": ["São Vicente do Seridó", "PB"],
        "2109205": ["Presidente Juscelino", "MA"], "5002704": ["Campo Grande", "MS"]}}), encoding="utf-8")
    monkeypatch.setattr(rfb, "NOMES", nomes)
    assert rfb.casador()(antigo, uf) == ibge
