import datetime as dt
import json

import duckdb

from orcamento_pipeline import assembleias, autores_emendas, politicos_estaduais
from orcamento_pipeline import politicos as p


def test_slug_igual_ao_das_emendas():
    from orcamento_pipeline.fichas_emendas import slug as slug_emendas
    for nome in ["Tabata Amaral", "Acácio Favacho", "ROMÁRIO", "Pastor Henrique Vieira"]:
        assert p.slug(nome) == slug_emendas(nome)


def test_nome_da_empresa_perde_o_cpf():
    assert p.limpa_nome_empresa("FULANO DE TAL 12345678901") == "FULANO DE TAL"
    assert p.limpa_nome_empresa("FULANO 123.456.789-01 ME") == "FULANO ME"
    assert p.limpa_nome_empresa("SJR IMOVEIS LTDA") == "SJR IMOVEIS LTDA"


def test_tipo_de_fornecedor():
    nat = {"12345678": p.EMPRESARIO_INDIVIDUAL, "87654321": "2062", "22223333": "4014", "44445555": "4120"}
    assert p.tipo_fornecedor("12345678000190", "QUALQUER", nat) == "pessoa_empresa"
    assert p.tipo_fornecedor("87654321000190", "EMPRESA LTDA", nat) == "empresa"
    # Pessoas físicas com CNPJ (grupo 4): empresa individual imobiliária e produtor rural.
    assert p.tipo_fornecedor("22223333000190", "FULANO IMOVEIS", nat) == "pessoa_empresa"
    assert p.tipo_fornecedor("44445555000190", "FULANO E OUTRO", nat) == "pessoa_empresa"
    assert p.tipo_fornecedor("11111111000190", "FULANO 12345678901", nat) == "pessoa_empresa"
    assert p.tipo_fornecedor("12345678901", "FULANO", nat) == "pessoa"
    assert p.tipo_fornecedor("586.***.***-53", "FULANA", nat) == "pessoa"
    assert p.tipo_fornecedor("", "SEM DOC", nat) == "outro"


def test_categorias():
    assert p.categoria("DIVULGAÇÃO DA ATIVIDADE PARLAMENTAR.", p.CATEGORIAS_CAMARA) == "Divulgação do mandato"
    assert p.categoria("PASSAGEM AÉREA - SIGEPA", p.CATEGORIAS_CAMARA) == "Passagens"
    assert p.categoria("LOCAÇÃO OU FRETAMENTO DE AERONAVES", p.CATEGORIAS_CAMARA) == "Aluguel de avião"
    assert p.categoria("Aluguel de imóveis para escritório político", p.CATEGORIAS_SENADO) == "Aluguel do escritório"
    assert p.categoria(None, p.CATEGORIAS_SENADO) == "Outros"


def test_teto_e_subsidio():
    assert p.teto_camara("SP", "2025-06") == 42837.33
    assert p.teto_camara("SP", "2026-03") == 48727.46
    assert p.subsidio("2025-01") == 44008.52
    assert p.subsidio("2025-02") == 46366.19


def test_receitas_de_campanha():
    assert p.grupo_receita("FUNDO ESPECIAL", "Recursos de partido político") == "Fundo eleitoral"
    assert p.grupo_receita("FUNDO PARTIDARIO", "Recursos de partido político") == "Fundo partidário"
    assert p.grupo_receita("OUTROS RECURSOS", "Recursos de pessoas físicas") == "Pessoas físicas"
    assert p.grupo_receita("OUTROS RECURSOS", "Recursos próprios") == "Recursos próprios"


def _pol(chave, casa, uf, mes_ano, feminino=False, cargo="Deputado federal"):
    ano, mes = mes_ano
    meses = [0] * 12
    meses[mes - 1] = 100
    return {"chave": chave, "casa": casa, "uf": uf, "feminino": feminino, "cargo": cargo,
            "anos": {str(ano): {"cota": {"mes": meses}}}}


def test_mesma_pessoa_em_duas_casas():
    dep = _pol("camara-1", "camara", "MS", (2023, 1))
    sen = _pol("senado-2", "senado", "MS", (2025, 6), feminino=True, cargo="Senador")
    p.ligar_mesma_pessoa([dep, sen], {"camara-1": "TEREZA CRISTINA CORREA DA COSTA DIAS", "senado-2": "Tereza Cristina Corrêa da Costa Dias"})
    assert sen["atual"] and not dep["atual"]
    assert dep["cargo"] == "Deputada federal" and sen["cargo"] == "Senadora"
    assert dep["outros"][0]["chave"] == "senado-2" and dep["outros"][0]["periodo"] == "jun/2025"


def test_pai_e_filho_na_mesma_casa_nao_se_juntam():
    pai = _pol("camara-1", "camara", "PI", (2023, 1))
    filho = _pol("camara-2", "camara", "PI", (2025, 6))
    p.ligar_mesma_pessoa([pai, filho], {"camara-1": "ÁTILA FREITAS LIRA", "camara-2": "ÁTILA DE MELO LIRA"})
    assert pai["atual"] and filho["atual"] and not pai["outros"] and not filho["outros"]


def test_votos_so_dos_arquivos_por_estado():
    nomes = ["leiame.pdf", "votacao_candidato_munzona_2022_SP.csv", "votacao_candidato_munzona_2022_AC.csv",
             "votacao_candidato_munzona_2022_BR.csv", "votacao_candidato_munzona_2022_BRASIL.csv"]
    assert p.arquivos_de_votos(nomes) == ["votacao_candidato_munzona_2022_SP.csv", "votacao_candidato_munzona_2022_AC.csv"]


def test_nome_de_urna_curto():
    assert p.nome_proprio("ZEMA", pessoa=True) == "Zema"
    assert p.nome_proprio("JOÃO", pessoa=True) == "João"
    assert p.nome_proprio("TAM") == "TAM"


def test_tipos_de_bem():
    assert p.nome_bem("VGBL - Vida Gerador de Benefício Livre") == "Dinheiro e aplicações"
    assert p.nome_bem("Ouro, ativo financeiro") == "Dinheiro e aplicações"
    assert p.nome_bem("Terra nua") == "Imóveis"
    assert p.nome_bem("Benfeitorias") == "Imóveis"
    assert p.nome_bem("Outros bens imóveis") == "Imóveis"
    assert p.nome_bem("Outras aplicações e Investimentos") == "Dinheiro e aplicações"
    assert p.nome_bem("Ações (inclusive as provenientes de linha telefônica)") == "Participação em empresas"


# ---- senador que exerceu o mandato e não usou a cota (o Senado só publica quem gastou)

def _parlamentar(cod, nome, uf, participacao, exercicio):
    mandato = {"UfParlamentar": uf, "DescricaoParticipacao": participacao}
    if exercicio is not None:
        mandato["Exercicios"] = {"Exercicio": exercicio}
    return {"IdentificacaoParlamentar": {"CodigoParlamentar": cod, "NomeParlamentar": nome, "NomeCompletoParlamentar": nome, "SexoParlamentar": "Masculino",
                                         "SiglaPartidoParlamentar": "XX", "UfParlamentar": uf}, "Mandatos": {"Mandato": mandato}}


LEGISLATURAS = {
    "56": [_parlamentar("4", "Saiu Em Janeiro", "PR", "Titular", {"DataInicio": "2015-02-01", "DataFim": "2023-01-31"}),
           _parlamentar("5", "Saiu Antes", "PR", "Titular", {"DataInicio": "2015-02-01", "DataFim": "2022-12-30"}),
           _parlamentar("6", "Reeleito", "PR", "Titular", {"DataInicio": "2015-02-01", "DataFim": "2023-01-31"})],
    "57": [_parlamentar("1", "Sem Cota", "GO", "Titular", {"DataInicio": "2019-02-01"}),
           _parlamentar("2", "Com Cota", "GO", "Titular", [{"DataInicio": "2023-02-01"}]),
           _parlamentar("3", "Nunca Assumiu", "GO", "1º Suplente", None),
           _parlamentar("6", "Reeleito", "PR", "Titular", {"DataInicio": "2023-02-01"}),
           _parlamentar("7", "Assumiu Dois Dias", "MA", "2º Suplente", [{"DataInicio": "2025-02-28", "DataFim": "2025-03-01"}])],
}


def _lista_do_senado(url, **_):
    return json.dumps({"ListaParlamentarLegislatura": {"Parlamentares": {"Parlamentar": LEGISLATURAS[url[-2:]]}}}).encode()


def test_senador_sem_cota_entra_e_suplente_que_nunca_assumiu_nao(monkeypatch):
    monkeypatch.setattr(p, "abrir", _lista_do_senado)
    sens = p.senadores()
    assert sens["1"]["exercicio"] == [("2019-02-01", None)] and sens["3"]["exercicio"] == []
    assert sens["6"]["exercicio"] == [("2015-02-01", "2023-01-31"), ("2023-02-01", None)]
    sem = p.senadores_sem_cota(sens, {"2"}, dt.date(2026, 11, 30))
    assert set(sem) == {"1", "4", "6", "7"}   # fora: quem tem cota, quem nunca assumiu e quem saiu antes de 2023
    assert [sum(sem["1"][a]) for a in (2023, 2024, 2025, 2026)] == [365, 366, 365, 334]
    assert {a: sum(d) for a, d in sem["4"].items()} == {2023: 31}
    assert sem["7"] == {2025: [0, 1, 1] + [0] * 9}


def test_salario_de_quem_nao_usou_a_cota():
    ano_todo = p.dias_por_mes([("2019-02-01", None)], 2025, dt.date(2026, 11, 30))
    assert p.salario_por_dias(2025, ano_todo) == p.salario_do_ano(2025, 12)
    assert p.salario_por_dias(2025, [0] * 12) == 0
    # Dois dias de fevereiro: 2/28 do salário, com a parte do 13º e das férias.
    assert p.salario_por_dias(2023, [0, 2] + [0] * 10) == round(39293.32 * 2 / 28 * (1 + 4 / 3 / 12))


def test_montar_inclui_o_senador_sem_cota_sem_mudar_os_outros(monkeypatch, tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE cam (id VARCHAR, nome VARCHAR, uf VARCHAR, partido VARCHAR, cat VARCHAR, forn VARCHAR, doc VARCHAR, v DOUBLE, ano INTEGER, mes INTEGER)")
    con.execute("CREATE TABLE sen (id VARCHAR, nome VARCHAR, cat VARCHAR, forn VARCHAR, doc_bruto VARCHAR, doc VARCHAR, v DOUBLE, ano INTEGER, mes INTEGER)")
    con.executemany("INSERT INTO sen VALUES ('2', 'COM COTA', 'Passagens', 'EMPRESA LTDA', '87654321000190', '87654321000190', 1000, 2025, ?)", [[m] for m in range(1, 13)])
    monkeypatch.setattr(p, "abrir", _lista_do_senado)
    monkeypatch.setattr(p, "REFERENCIA", tmp_path / "nao-existe.json")
    monkeypatch.setattr(p, "anos", lambda: [2023, 2024, 2025])
    monkeypatch.setattr(p, "natureza_fornecedores", lambda *_: {"87654321": "2062"})
    monkeypatch.setattr(p, "assessores_camara", lambda *_: {})
    monkeypatch.setattr(p, "assessores_senado", lambda *_: {"1": 30})
    # As emendas passam pela conta de verdade (por_emendas): ela não pode apagar a cota zerada nem os dias no cargo.
    pagas = tmp_path / "pagas.parquet"
    con.execute(f"""COPY (SELECT '202512340001' AS emenda, 2025 AS ano, 5 AS mes, 'Sem Cota' AS autor, 'Individual' AS tipo, 'Joinville' AS municipio,
                    'SC' AS uf, '4209102' AS ibge, 'Saúde' AS area, 10.0 AS valor) TO '{pagas}' (FORMAT parquet)""")
    cadastro = tmp_path / "cadastro.json"
    cadastro.write_text('{"pessoas": {}}', encoding="utf-8")
    monkeypatch.setattr(autores_emendas, "CADASTRO", cadastro)
    monkeypatch.setattr(p, "fonte_das_emendas", lambda *_: str(pagas))
    monkeypatch.setattr(p, "nomes_civis_camara", dict)
    monkeypatch.setattr(assembleias, "carregar", lambda **_: ([], {}))
    monkeypatch.setattr(politicos_estaduais, "montar", lambda *_: ([], {}))
    pols = {q["nome"]: q for q in p.montar(con, {}, com_verba=False, completa=False)["politicos"]}
    assert set(pols) == {"Sem Cota", "Com Cota", "Saiu Em Janeiro", "Reeleito", "Assumiu Dois Dias"}

    sem = pols["Sem Cota"]
    assert sem["slug"] == "sem-cota" and sem["autor"] == "Sem Cota" and sem["assessores"] == 30
    assert sem["exercicio"] == [("2019-02-01", None)]
    ano = sem["anos"]["2025"]
    assert ano["cota"]["total"] == 0 and ano["cota"]["mes"] == [0] * 12
    assert ano["emendas"]["total"] == 10 and ano["emendas"]["onde"] == [["Joinville", "SC", "4209102", 10]]
    assert ano["noCargo"] == {"dias": 365, "meses": 12, "ate": 12} and ano["salario"] == p.salario_do_ano(2025, 12)
    assert ano["cota"]["comparacao"]["pares"] == [["Com Cota", "com-cota", 12000], ["Sem Cota", "sem-cota", 0]]
    # Dois dias no cargo não bastam para comparar com os colegas.
    assert pols["Assumiu Dois Dias"]["anos"]["2025"]["noCargo"]["dias"] == 2
    assert "comparacao" not in pols["Assumiu Dois Dias"]["anos"]["2025"]["cota"]

    # A página de quem usou a cota fica como era: sem os campos novos e com a mesma comparação.
    com = pols["Com Cota"]
    assert "exercicio" not in com and "noCargo" not in com["anos"]["2025"]
    assert com["anos"]["2025"]["cota"]["comparacao"] == {"mediana": 1000, "n": 1, "colegas": None, "pares": [["Com Cota", "com-cota", 12000]]}


def test_periodo_de_quem_nao_usou_a_cota():
    q = {"casa": "senado", "exercicio": [("2019-02-01", "2023-01-31"), ("2024-02-01", "2024-02-20")], "anos": {"2023": {"cota": {"mes": [0] * 12}}}}
    assert p.periodo(q) == (202301, 202402)
