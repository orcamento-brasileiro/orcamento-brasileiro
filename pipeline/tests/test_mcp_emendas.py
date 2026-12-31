"""Emendas por político para o MCP: cada valor vai para a pessoa certa, e nada de grupo nem de pessoa física aparece."""

import io
import json

import duckdb
import pytest

from orcamento_pipeline import mcp_emendas as m
from orcamento_pipeline.fns import BANCO_DO_BRASIL

COLUNAS = ("emenda VARCHAR, ano INTEGER, mes INTEGER, autor VARCHAR, tipo VARCHAR, favorecido VARCHAR, codigo VARCHAR, grupo VARCHAR, uf VARCHAR, "
           "municipio VARCHAR, ibge VARCHAR, area VARCHAR, valor DOUBLE")
JOINVILLE, CNPJ = "4209102", "83169623000110"


def pago(autor="Fulano Silva", emenda="202511110001", ano=2025, tipo="Individual", valor=100.0, favorecido="MUNICIPIO DE JOINVILLE", codigo=CNPJ,
         grupo="Prefeitura", uf="SC", municipio="Joinville", ibge=JOINVILLE, area="Saúde"):
    return (emenda, ano, 5, autor, tipo, favorecido, codigo, grupo, uf, municipio, ibge, area, valor)


def pessoa(nome, uf, camara=(), senado=()):
    return {"nome": nome, "uf": uf, "nomes": [nome], "camara": list(camara), "senado": [list(x) for x in senado]}


CADASTRO = {"pessoas": {
    "camara-1": pessoa("Fulano Silva", "SC", [57]),
    "camara-2": pessoa("Maria Souza", "RO", [55, 56]),           # a mesma de senado-9: mesmo nome e estado
    "senado-9": pessoa("Maria Souza", "RO", senado=[("2023-02-01", "")]),
    "camara-3": pessoa("Átila Pai", "PI", [54, 55]),              # pai e filho com o mesmo nome, no mesmo estado
    "camara-4": pessoa("Átila Pai", "PI", [57]),
}}


@pytest.fixture
def gerar(tmp_path):
    def rodar(*linhas, cadastro=CADASTRO, politicos=()):
        arq = tmp_path / "p.parquet"
        con = duckdb.connect()
        con.execute(f"CREATE TABLE x ({COLUNAS})")
        con.executemany(f"INSERT INTO x VALUES ({', '.join('?' * 13)})", [list(x) for x in linhas])
        con.execute(f"COPY x TO '{arq}' (FORMAT parquet)")
        return m.gerar(arq, {"ano": 2025, "panorama": {"serie": []}}, cadastro, list(politicos))
    return rodar


def linha(saida, nome):
    return next(p for p in saida["politicos.json"] if p[1] == nome)


def test_so_individual_e_pix_contam_para_a_pessoa(gerar):
    saida, _ = gerar(pago(valor=100), pago(tipo="Pix", valor=40), pago(tipo="Comissão", autor="Fulano Silva", valor=1000), pago(tipo="Bancada", autor="Bancada de Santa Catarina", valor=500))
    assert saida["politico/fulano-silva.json"]["2025"]["t"] == [100, 40]
    assert [p[1] for p in saida["politicos.json"]] == ["Fulano Silva"]
    joinville = saida["lugar/4209.json"][JOINVILLE]["2025"]
    assert joinville["p"] == [[0, 100, 40]]
    assert joinville["g"] == [["Fulano Silva", "Comissão", 1000], ["Bancada de Santa Catarina", "Bancada", 500]]     # o tipo separa


def test_homonimos_separados_pelo_ano_em_que_a_emenda_foi_feita(gerar):
    saida, avisos = gerar(pago("Atila Pai", "201611110001", ano=2016, valor=10), pago("Atila Pai", "202522220001", ano=2025, valor=7))
    assert avisos == []
    assert saida["politico/atila-pai-pi.json"]["todos"]["t"] == [10, 0]
    assert saida["politico/atila-pai-pi-2.json"]["todos"]["t"] == [7, 0]


def test_homonimo_sem_o_numero_da_emenda_fica_sem_dono(gerar):
    saida, _ = gerar(pago("Atila Pai", "S/I", valor=10), pago(valor=1))
    assert [p[1] for p in saida["politicos.json"]] == ["Fulano Silva"]
    assert saida["lugar/4209.json"][JOINVILLE]["2025"]["s"] == [10, 0]


def test_quem_passou_pelas_duas_casas_e_uma_pessoa_so(gerar):
    saida, _ = gerar(pago("Maria Souza", "202011110001", ano=2020, valor=10), pago("Maria Souza", "202511110001", valor=5))
    assert saida["politico/maria-souza.json"]["todos"]["t"] == [15, 0]
    casa = linha(saida, "Maria Souza")[3]
    assert casa == [[2020, "C"], [2023, "S"]]


def test_nome_fora_do_cadastro_avisa(gerar):
    saida, avisos = gerar(pago("Beltrano Novo"))
    assert "Beltrano Novo" in avisos[0]
    assert linha(saida, "Beltrano Novo")[2:4] == [None, None]


def test_banco_do_brasil_nao_e_destino(gerar):
    saida, _ = gerar(pago(valor=10, favorecido="BANCO DO BRASIL SA", codigo=BANCO_DO_BRASIL, grupo="Empresa", uf="DF", municipio="Brasília", ibge="5300108"), pago(valor=1))
    d = saida["politico/fulano-silva.json"]["2025"]
    assert d["l"] == [["BB", 10, 0], [JOINVILLE, 1, 0]] and d["u"] == [["BB", 10, 0], ["SC", 1, 0]]
    assert [r[0] for r in d["r"]] == ["MUNICIPIO DE JOINVILLE"]
    assert saida["lugar/53.json"]["53"]["2025"] == {"b": 10}


def test_cidade_com_o_nome_antigo_ganha_o_codigo(gerar):
    saida, _ = gerar(pago(uf="RN", municipio="Presidente Juscelino", ibge="", favorecido="MUNICIPIO DE SERRA CAIADA"))
    assert saida["lugar/2410.json"]["2410306"]["2025"]["p"] == [[0, 100, 0]]
    assert saida["politico/fulano-silva.json"]["2025"]["l"] == [["2410306", 100, 0]]


@pytest.mark.parametrize("nome, grupo, sai", [
    ("MUNICIPIO DE JOINVILLE", "Prefeitura", True),
    ("ASSOCIACAO DE PAIS E AMIGOS DOS EXCEPCIONAIS", "Entidade sem fins lucrativos", True),
    ("CLARO S.A.", "Empresa", True),
    ("VIACAO COMETA S A", "Empresa", True),
    ("CONSTRUTORA EXEMPLO LTDA", "Empresa", True),
    ("FULANA ESCOLASTICA ALVES", "Empresa", False),
    ("FULANO DE TAL COMERCIO E SERVICOS", "Empresa", False),
    ("FULANO FRANCA FREIRE DE SA", "Empresa", False),
    ("FULANA DE TAL EIRELI", "Empresa", False),
    ("12.345.678 FULANO DE TAL", "Empresa", False),
    ("12.345.678 FULANO DE TAL LTDA", "Empresa", False),
    ("FULANO ALVES PEREIRA FILHO", "Entidade sem fins lucrativos", False),
])
def test_nome_que_pode_ser_de_uma_pessoa_nao_sai(nome, grupo, sai):
    assert bool(m.quem(nome, CNPJ, grupo)) is sai


def test_pessoa_fisica_so_na_soma(gerar):
    saida, _ = gerar(pago(favorecido="FULANO DE TAL", codigo="", grupo="Pessoa física", valor=9), pago(valor=1))
    d = saida["politico/fulano-silva.json"]["2025"]
    assert d["g"] == [["Pessoas físicas", 9, 0], ["Prefeitura", 1, 0]]
    assert "FULANO DE TAL" not in json.dumps(saida)


def test_cpf_ou_contato_param_a_gravacao(tmp_path):
    with pytest.raises((SystemExit, ValueError, AssertionError)):
        m.gravar({"politico/x.json": {"r": [["FULANO 529.982.247-25"]]}}, tmp_path)
    assert not list(tmp_path.rglob("*.json"))


def test_arquivo_que_sobrou_da_geracao_anterior_sai(tmp_path):
    m.gravar({"politico/antigo.json": {}, "meta.json": {}}, tmp_path)
    m.gravar({"meta.json": {}}, tmp_path)
    assert [p.name for p in tmp_path.rglob("*.json")] == ["meta.json"]


def test_ano_fechado_muito_diferente_do_site_para(tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE p AS SELECT 2024 AS ano, 'Pix' AS tipo, 50e6 AS valor")
    serie = {"ano": 2024, "parcial": False, "Individual": 0, "Bancada": 0, "Comissão": 0, "Relator": 0}
    assert m.conferir_com_o_site(con, {"ano": 2025, "panorama": {"serie": [{**serie, "Pix": 50_000_000}]}}) is True
    assert m.conferir_com_o_site(con, {"ano": 2025, "panorama": {"serie": [{**serie, "Pix": 51_000_000}]}}) is False
    with pytest.raises(SystemExit, match="Pix em 2024"):
        m.conferir_com_o_site(con, {"ano": 2025, "panorama": {"serie": [{**serie, "Pix": 90_000_000}]}})


def test_download_cortado_tenta_de_novo(tmp_path, monkeypatch):
    class Resposta(io.BytesIO):
        headers = {"Content-Length": "10", "x-bz-upload-timestamp": "1798502400000"}
    respostas = [Resposta(b"12345"), TimeoutError("parado"), Resposta(b"1234567890")]

    def abrir(*_, **__):
        r = respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(m.urllib.request, "urlopen", abrir)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    assert m.baixar_parquet("https://exemplo", tmp_path / "p") == "2026-12-29"
    assert (tmp_path / "p").read_bytes() == b"1234567890"
