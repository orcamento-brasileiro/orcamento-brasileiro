"""O texto dos contratos do PNCP no site: quem é atendido não aparece, nem dado de pessoa. Os nomes e números daqui são inventados."""

import gzip
import json

import duckdb
import pytest

from orcamento_pipeline import contratos, explorador_contratos, textos_contratos
from orcamento_pipeline.cpf import tem_cpf
from orcamento_pipeline.pessoas import Pessoas
from orcamento_pipeline.textos_contratos import OCULTO, Limpador, limpo, nome_limpo, sem_dados, sem_nome

CPF = "12345678909"
REMEDIO, FAMILIA = "Remédio ou tratamento para uma pessoa", "Aluguel de casa para uma família"


@pytest.fixture(scope="module")
def quem_e():
    comuns = ("paciente remedio medicamento compra aquisicao escola casa aluguel servico empresa ambulancia transporte pacientes secretaria saude hospital show para aula danca artista praca urgencia programa "
              "crianca adolescente centro referencia profissionais medicos gestao unidade alunos estadual municipal construcao tintas idosa instituicoes credenciadas material animais silvestres tratamento "
              "ministro estado desenvolvimento assistencia social familia servicos comercio merenda congresso").split()
    return Pessoas({"fulana": 9, "beltrano": 9}, {"quixote": 9, "sicrano": 9}, {"rua": 900, "da": 9000, "de": 9000, **{p: 2000 for p in comuns}}, ["Beltrano Quixote do Sul"])


@pytest.mark.parametrize("texto, fica", [
    ("Aquisição de medicamento para a paciente Fulana Quixote, conforme processo", REMEDIO),
    ("Fornecimento de medicamento ao paciente F. Q. S., em cumprimento de decisão judicial", REMEDIO + ", por ordem da Justiça"),
    ("Acolhimento institucional do idoso Beltrano Sicrano", "Acolhimento e cuidado de uma pessoa"),
    ("Acolhimento institucional da adolescente F. Q. S.", "Acolhimento de uma criança ou adolescente"),
    ("Locação de imóvel para aluguel social da Sra. Fulana Sicrano", FAMILIA),
    # o texto cortado, sem "aluguel social"
    ("Locação de imóvel situado à Rua Tal, n° 1, com a finalidade de atender as necessidades da Sra. Fulana Sicrano, visando atender a conc", FAMILIA),
    ("Material cirúrgico para cirurgia de urgência Paciente: Zulmirete Quixote Hospital: Santa Casa", REMEDIO),
    ("Medicamentos por ordem judicial, pacienteFulana Quixote", REMEDIO + ", por ordem da Justiça"),
    # com a matrícula antes do nome, e numa lista em que o primeiro nome é raro
    ("Prótese. PACIENTES: MAT. 1234567 FULANA QUIXOTE - MAT: 7654321 BELTRANO SICRANO", REMEDIO),
    ("Prótese - PACIENTES: 1234567 - FULANA QUIXOTE, 7654321 - BELTRANO SICRANO", REMEDIO),
    ("Prótese - PACIENTES: A12345: FULANA QUIXOTE - MAT: 1234567", REMEDIO),
    ("Vaga em clínica psiquiátrica para menor de 17 anos, Beltrano Sicrano", REMEDIO),
    ("Cirurgia, conforme decisão nos autos do processo judicial, que concedeu o pedido à autora, Sra. FULANA QUIXOTE", REMEDIO + ", por ordem da Justiça"),
    ("Aquisição de medicamento para os pacientes Zulmirete Dorvanilda Fulana Quixote e outros", REMEDIO),
    ("Serviço de aula especializada para o aluno Beltrano Sicrano", "Transporte, aula ou material para um estudante"),
    ("Aquisição de tintas em favor de Fulana Quixote", "Compra ou serviço para uma pessoa"),
])
def test_texto_sobre_alguem_atendido_vira_um_neutro(quem_e, texto, fica):
    assert quem_e.neutro(texto) == fica
    assert quem_e.neutro(fica) is None   # limpar de novo não muda nada


@pytest.mark.parametrize("texto", [
    "Aquisição de medicamentos para os pacientes do SUS",
    "Transporte de pacientes em ambulância para o hospital",
    # nome de rua, escola, hospital, programa e órgão
    "Reforma da Escola Fulana Quixote",
    "Merenda para os alunos da EEFM Dona Fulana Quixote",
    "Aquisição de gêneros alimentícios em favor da E.E.M. Fulana Quixote", "Manuais dos testes psicológicos SRS-2 e BDEFS itens 2 e 4",
    "Adequação do imóvel que abriga a Delegacia, Idoso e Necrim", "Conserto da cadeira odontológica no Posto Fulano Quixote Filho Posto Beltrano Sicrano, para a saúde bucal",
    "Aquisição de merenda para a escola da rua Beltrano Sicrano",
    "Locação de imóvel na Rua Dona Fulana Quixote, para o funcionamento do CRAS",
    "Gestão do Hospital Municipal da Mulher e da Criança Fulana Quixote",
    "Consultas no Hospital Municipal de Beltrano Quixote do Sul Fulana Sicrano, para pacientes carentes",
    "Construção da unidade de acolhimento Fulana Quixote Sicrano",
    "Curso na Escola Judicial Desembargador Beltrano Quixote",
    "Tratamento de esgoto do R.U. do campus, S.E. 12/2026",
    # quem trabalha, quem vende e quem estuda
    "Plantões dos profissionais médicos Sr. Beltrano Sicrano e Sra. Fulana Quixote, para atendimento de pacientes no hospital",
    "Tradução para a participação do Sr. Ministro de Estado do Desenvolvimento e Assistência Social, Família, Sr. Beltrano Quixote",
    "Empenho em favor da empresa Fulana Quixote Comércio Ltda, serviços de saúde",
    "Taxa de inscrição em favor de Beltrano Sicrano, no congresso de saúde",
    # a urna de votar
    "Transporte de urnas eletrônicas para as eleições, responsável Beltrano Sicrano",
    "Tratamento e reabilitação de fauna silvestre por clínica veterinária",
])
def test_nome_de_lugar_e_de_quem_trabalha_fica(quem_e, texto):
    assert quem_e.neutro(texto) is None


def test_dos_outros_textos_sai_so_o_que_e_da_pessoa(quem_e):
    for texto, fica in [
        ("Oficina de dança, contato (11) 91234-5678", "Oficina de dança"),
        ("Oficina de dança. E-mail fulana@exemplo.com.br", "Oficina de dança."),
        ("Pagamento a Fulana, RG nº 12.345.678-9, por aula", "Pagamento a Fulana, por aula"),
        ("Aula, CPF 123.456.789-09, banco 001 agência 1234 conta 56789-0", "Aula"),
        ("Compra por ordem judicial, processo 1234567-89.2026.8.26.0001", "Compra por ordem judicial, processo"),
        ("Pregão 12/2026, processo 1234/2026, valor R$ 1.234.567,89", "Pregão 12/2026, processo 1234/2026, valor R$ 1.234.567,89"),
    ]:
        assert sem_dados(texto, True) == fica
        assert Limpador(quem_e).texto(texto, "FULANA QUIXOTE", True) == (fica, False)
    # No aplicativo, o nome de quem foi contratado como pessoa também sai do texto; no site, fica.
    assert sem_nome("Contratação da Sra. Fulana de Quixote para aula de dança", "FULANA DE QUIXOTE", quem_e) == "Contratação de uma pessoa para aula de dança"
    for tirar, fica in ((True, "Show do artista na praça"), (False, "Show do artista Beltrano Sicrano na praça")):
        assert Limpador(quem_e).texto("Show do artista Beltrano Sicrano na praça", "BELTRANO SICRANO", True, tirar_nome=tirar) == (fica, False)


@pytest.mark.parametrize("texto, fica", [
    ("AquisiÃ§Ã£o de Ã³culos â€“ entrega Ã\u00a0 vista", "Aquisição de óculos – entrega à vista"),
    ("CONSÃ“RCIO PÃšBLICO", "CONSÓRCIO PÚBLICO"),
    ("MAÇÃ” e pera para SÃO JOÃO", "MAÇÃ” e pera para SÃO JOÃO"),
    ("Coração &amp; pulm&#227;o", "Coração & pulmão"),
])
def test_acento_quebrado_volta_a_ser_letra(texto, fica):
    assert limpo(texto) == fica


def test_nome_de_quem_foi_contratado(quem_e):
    assert nome_limpo(f"FULANA  QUIXOTE {CPF}") == nome_limpo("FULANA QUIXOTE 1234567890") == "FULANA QUIXOTE"
    assert nome_limpo("12.345.678 FULANA QUIXOTE") == "12.345.678 FULANA QUIXOTE"   # a raiz do CNPJ
    assert nome_limpo(CPF) == "Nome não informado" and nome_limpo("") == nome_limpo(None) == ""


@pytest.mark.parametrize("texto, pessoa, fica", [
    ("Ajuda de custo (TFD) para tratamento fora de domicílio, conforme comprovantes", True, OCULTO),
    ("Auxílio de vulnerabilidade temporária em forma de pecúnia", True, OCULTO),
    ("Acolhimento em família acolhedora, destinado ao menor F. Q. S.", True, OCULTO),
    ("Locação de imóvel para aluguel social da família da Sra. Beltrano Sicrano", True, OCULTO),
    # o dono da casa, o agricultor, quem dá aula e a empresa
    ("Aluguel social para a família de Fulana Quixote, imóvel de propriedade de Beltrano Sicrano", True, "BELTRANO SICRANO"),
    ("Credenciamento de táxi para pacientes, com ajuda de custo para tratamento", True, "BELTRANO SICRANO"),
    ("Aula de dança na praça", True, "BELTRANO SICRANO"),
    ("Acolhimento institucional do idoso F. Q. S.", False, "BELTRANO SICRANO"),
])
def test_o_nome_de_quem_recebe_a_ajuda_nao_aparece(quem_e, texto, pessoa, fica):
    assert Limpador(quem_e).fornecedor(texto, "BELTRANO SICRANO", pessoa) == fica
    assert Limpador(quem_e).fornecedor(texto, OCULTO, pessoa) == OCULTO


def test_para_se_sobrar_dado_de_uma_pessoa(quem_e, monkeypatch):
    monkeypatch.setattr(textos_contratos, "sem_dados", lambda s, *_: s)
    for resto in (f"CPF {CPF}", "telefone (11) 91234-5678"):
        with pytest.raises(SystemExit, match="parei") as erro:
            Limpador(quem_e).texto(f"Aula de dança, {resto}", "FULANA QUIXOTE", True)
        assert resto not in str(erro.value)   # o registro da execução é público


COLUNAS = "id esfera ente uf quem tipo pessoa cnpj fornecedor objeto valor data teto".split()
LINHAS = [
    ("a", "M", "PF", "", f"FULANA QUIXOTE {CPF}", f"Aula de dança, CPF {CPF}, telefone (11) 91234-5678"),
    ("b", "M", "PJ", "12345678000195", "FARMACIA TAL LTDA", "Medicamento para a paciente Maria Quixote Sicrano"),
    ("c", "E", "PJ", "12345678000195", "FARMACIA TAL LTDA", "Internação do paciente J. S. Q., por ordem judicial"),
    ("d", "F", "PJ", CPF, "BELTRANO SICRANO", "Credenciamento de médicos"),
    ("e", "M", "PJ", "98765432000198", "OBRAS TAL LTDA", "Reforma da Escola Maria Quixote"),
]


def _publicado(destino):
    """Um Parquet como o que já foi publicado, com os textos do portal."""
    con = duckdb.connect()
    con.execute("CREATE TABLE t (id VARCHAR, esfera VARCHAR, ente VARCHAR, uf VARCHAR, quem VARCHAR, tipo VARCHAR, pessoa VARCHAR, cnpj VARCHAR, "
                "fornecedor VARCHAR, objeto VARCHAR, valor DOUBLE, data DATE, teto BOOLEAN)")
    for i, (ident, esfera, pessoa, cnpj, quem, oque) in enumerate(LINHAS):
        con.execute("INSERT INTO t VALUES (?, ?, '1234567', 'SP', 'Prefeitura Tal', 'Serviços', ?, ?, ?, ?, ?, '2026-01-02', ?)",
                    [ident, esfera, pessoa, cnpj, quem, oque, 100.0 - i, ident == "d"])
    con.execute(f"COPY t TO '{destino}' (FORMAT parquet)")
    return destino


@pytest.fixture
def refeito(tmp_path, monkeypatch):
    monkeypatch.setattr(explorador_contratos, "SAIDA_PARQUET", tmp_path / "publico" / "contratos-{ano}.parquet")
    monkeypatch.setattr(explorador_contratos, "NOMES", tmp_path / "nomes.json")
    (tmp_path / "nomes.json").write_text(json.dumps({"mun": {"1234567": ["Tal", "SP"]}}), "utf-8")

    def refazer():
        explorador_contratos.refazer(_publicado(tmp_path / "antigo.parquet"), 2026)
        por = {}
        for nome in ("contratos-2026", "contratos-2026-por-cnpj"):
            r = duckdb.connect().execute(f"SELECT * FROM '{tmp_path}/publico/{nome}.parquet'")
            assert [d[0] for d in r.description] == COLUNAS
            por[nome] = {x[0]: dict(zip(COLUNAS, x)) for x in r.fetchall()}
        return por["contratos-2026"], por["contratos-2026-por-cnpj"]
    return refazer


@pytest.mark.parametrize("lote", [20_000, 2])   # num processo só, e repartido em vários
def test_o_explorador_limpa_todas_as_esferas_nos_dois_arquivos(refeito, monkeypatch, lote):
    monkeypatch.setattr(textos_contratos, "_LOTE", lote)
    tudo, por_cnpj = refeito()
    assert {k: (v["fornecedor"], v["objeto"], v["cnpj"]) for k, v in tudo.items()} == {
        "a": ("FULANA QUIXOTE", "Aula de dança", ""),
        "b": ("FARMACIA TAL LTDA", REMEDIO, "12345678000195"),
        "c": ("FARMACIA TAL LTDA", REMEDIO + ", por ordem da Justiça", "12345678000195"),
        "d": ("BELTRANO SICRANO", "Credenciamento de médicos", ""),
        "e": ("OBRAS TAL LTDA", "Reforma da Escola Maria Quixote", "98765432000198"),
    }
    assert por_cnpj == {k: tudo[k] for k in "bce"}
    assert [tudo[k]["teto"] for k in "ad"] == [False, True] and [tudo[k]["valor"] for k in "abcde"] == [100, 99, 98, 97, 96]
    assert not any(tem_cpf(str(x)) for v in tudo.values() for x in v.values())


def test_o_explorador_nao_grava_se_sobrar_cpf(refeito, tmp_path, monkeypatch):
    monkeypatch.setattr(explorador_contratos, "limpar_tabela", lambda *_: textos_contratos.Counter())
    with pytest.raises(SystemExit):
        refeito()
    assert not list((tmp_path / "publico").glob("*"))


def test_os_maiores_contratos_da_cidade_e_do_estado_saem_limpos(tmp_path, monkeypatch):
    monkeypatch.setattr(contratos, "PASTA", tmp_path)
    for nome in ("CONFERIDOS", "ESTADOS"):
        monkeypatch.setattr(contratos, nome, tmp_path / "nao-existe.json")
    monkeypatch.setattr(contratos, "MUNICIPIOS", tmp_path / "municipios.json")
    (tmp_path / "municipios.json").write_text(json.dumps({"cidades": [{"ibge": 1234567, "nome": "Tal", "total": [1000.0]}]}), "utf-8")
    linhas = [["a", "1234567", "2026", 2, "PJ", "12345678", "CLÃNICA TAL LTDA", "Acolhimento do idoso José Quixote Sicrano", 80],
              ["b", "1234567", "2026", 2, "PF", "", "FULANA QUIXOTE", f"Aula de dança, CPF {CPF}, telefone (11) 91234-5678", 70],
              ["c", "1234567", "2026", 2, "PJ", "12345678", "FARMACIA TAL LTDA", "Medicamento para a paciente Maria Quixote", 900],
              ["d", "35", "2026", 2, "PJ", "12345678", "FARMACIA TAL LTDA", "Internação da menor F. Q. S.", 50]]
    (tmp_path / "20260102.json.gz").write_bytes(gzip.compress(json.dumps(linhas).encode()))
    d = contratos.agregar(2026, consultar=False)
    m = d["mun"]["1234567"]
    assert [x[:2] for x in m["maiores"]] == [["Acolhimento e cuidado de uma pessoa", 80], ["Aula de dança", 70]]
    assert m["foraMaiores"] == [[REMEDIO, 900, None, "gasto", None]]
    assert d["uf"]["35"]["maiores"] == [[REMEDIO, 50, "FARMACIA TAL LTDA", "12345678"]]
