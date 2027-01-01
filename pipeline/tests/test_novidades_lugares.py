"""A coleta do boletim: o título curto de cada compra, o que é obra e o que é repetido no portal."""
import datetime as dt
import json
from types import SimpleNamespace

import duckdb
import pytest

from orcamento_pipeline import contratos, novidades_lugares as n


@pytest.mark.parametrize("texto, titulo", [
    ("Contratação de empresa especializada para execução de drenagem e pavimentação na Servidão Nunes Silveira, bairro Rio Vermelho, conforme projeto",
     "Drenagem e pavimentação na Servidão Nunes Silveira, bairro Rio Vermelho"),
    ("[Portal de Compras Públicas] - Contratação de empresa especializada para a elaboração de projetos executivos e reforma geral da EMEF Prof. Tito Máximo (modalidade Semi-Integrada)",
     "Elaboração de projetos executivos e reforma geral da EMEF Prof. Tito Máximo"),
    ("CONTRATAÇÃO DE EMPRESA PARA EXECUÇÃO DE OBRA DE PAVIMENTAÇÃO DA RUA XV DE NOVEMBRO, NOS TERMOS DO EDITAL", "Pavimentação da rua XV de Novembro"),
    ("Registro de preços para futura e eventual aquisição de pneus e correlatos, para atender as secretarias", "Pneus e correlatos"),
    ("Aquisição de smart TVs - LEI 14.133/2021 (RENOVADO)", "Smart TVs"),
    ("Constitui objeto do presente instrumento a contratação de empresa do ramo pertinente para execução das obras de revitalização do mirante", "Revitalização do mirante"),
    ("Contratação de empresa de engenharia, com fornecimento de materiais e mão de obra, para a construção da nova creche", "Construção da nova creche"),
    ("prestac?o de serviços de manutenc?o corretiva dos trens", "Manutenção corretiva dos trens"),
    ("Contratação emergencial da Associação Hospitalar Vila Nova", "Contratação emergencial da Associação Hospitalar Vila Nova"),
    ("Contratação integrada de empresa para a elaboração de projetos básico e executivo e execução das obras de implantação do corredor de transportes", "Implantação do corredor de transportes"),
    ("Contratação de serviços de construção do Quartel da Polícia Militar Ambiental, com fornecimento de materiais, mão de obra, equipamentos, transporte, instalações provisórias", "Construção do Quartel da Polícia Militar Ambiental"),
    ("Contratação de serviço de telefonia móvel, visando à concessão de subvenção", "Telefonia móvel"),
    ("REGISTRO DE PREÇO REFERENTE A AQUISIÇÃO DE BOMBONIERE E GELADOS", "Bomboniere e gelados"),
    ("Adesão, na condição de órgão não participante, à Ata de Registro de Preços nº 87/2026, gerenciada pelo Município de Jales/SP, para a execução de recapeamento asfáltico", "Recapeamento asfáltico"),
    ("Adesão à Ata de Registro de Preços nº 375/2026", ""),
    ("Contratação Semi-integrada para: 1) Elaboração de Projeto executivo de engenharia e 2) Execução das Obras de pavimentação da rodovia MGC-455", "Pavimentação da rodovia MGC-455"),
    ("Aquisição de 01 um veículo tipo van", "1 veículo tipo van"),
    ("Aquisição de 5 mil cestas de Natal", "5 mil cestas de Natal"),
    ("Aquisição de 3.567 (três mil, quinhentas e sessenta e sete) cestas de Natal", "3.567 cestas de Natal"),
    ("SECRETARIA MUNICIPAL DE SAÚDE - Contratação de empresa especializada para reforma do viveiro da Farmácia Viva", "Reforma do viveiro da Farmácia Viva"),
    ("Contratação de obra com fornecimento de materiais e mão de obra, objetivando a construção de prédio escolar,", "Construção de prédio escolar"),
    ("Contratação Integrada, para elaboração dos Projetos Básico e Executivo de Engenharia e execução das obras dos Sistemas de Proteção Contra Cheias", "Sistemas de Proteção Contra Cheias"),
    ("Contratação de serviços especializados de arquitetura e engenharia com fornecimento de materiais e mão de obra, objetivando a execução de serviços de reforma geral da cobertura, no prédio da EE João Perez Santos", "Reforma geral da cobertura, no prédio da EE João Perez Santos"),
    ("CONTRATAÇÃO INTEGRADA DE EMPRESA PARA ELABORAÇÃO E DESENVOLVIMENTO DO PROJETO BÁSICO E DO PROJETO EXECUTIVO DE ENGENHARIA E EXECUÇÃO DAS OBRAS DE RECUPERAÇÃO DA PONTE", "Recuperação da ponte"),
    ("REGISTRO DE PREÇOS", ""), ("Fulana de Tal, inscrita no CNPJ 47189589000181", ""),
    ("02 (dois) veículos tipo ambulância", "2 veículos tipo ambulância"),
    ("Módulos e equipamentos esportivos.Serão contemplados os seguintes itens", "Módulos e equipamentos esportivos"),
    ("1 - Perfuração e construção de um poço artesiano", "Perfuração e construção de um poço artesiano"),
])
def test_titulo_curto(texto, titulo):
    assert n.titulo_curto(texto) == titulo


def test_titulo_sem_o_nome_da_cidade():
    assert n.titulo_curto("Pavimentação em via urbana no município de Barra Velha/SC", "Barra Velha", "SC") == "Pavimentação em via urbana"
    assert n.titulo_curto("Construção do Centro Cultural, em Rosário do Sul/RS", "Rosário do Sul", "RS") == "Construção do Centro Cultural"
    # o nome da cidade no meio de outro nome fica
    assert n.titulo_curto("Reforma do Hospital Rio Grande", "Rio Grande", "RS") == "Reforma do Hospital Rio Grande"


def test_titulo_cabe_e_nao_termina_no_meio():
    t = n.titulo_curto("Reconstrução de base e sub-base para pavimentação asfáltica com execução de rede de drenagem pluvial e rede de esgoto e passeios da rua principal")
    assert len(t) <= n.MAXIMO + 1 and t.endswith("…") and not t.endswith((" e…", " de…"))


def test_titulo_nao_comeca_no_meio_da_frase():
    for texto in ("Contratação de empresa a qual forneça materiais e mão de obra", "Prestação de serviços de caráter técnico-intelectual, sob demanda", ""):
        assert not n.MEIO.search(n.titulo_curto(texto) or "x")


@pytest.mark.parametrize("texto, obra", [
    ("Contratação de empresa para execução de obra de pavimentação da Rua A", True),
    ("Construção de 25 unidades habitacionais", True),
    ("Elaboração de projetos executivos e construção de nova creche", True),
    ("Elaboração de projeto executivo para a reforma dos laboratórios", False),
    ("Contratação integrada de empresa para a elaboração de projetos básico e executivo, bem como a execução de obras de drenagem", True),
    ("Contratação de obra de engenharia referente à conclusão da ETE Campinas", True),
    ("Contratação de empresa para implantação de unidade de pronto atendimento - UPA tipo I na Vila Nery", True),
    ("Contratação de empresa para implantação de sistema de gestão tributária", False),
    ("Contratação de serviços especializados de arquitetura e engenharia com fornecimento de materiais e mão de obra, objetivando a execução de serviços de reforma geral da cobertura", True),
    ("Elaboração de projeto básico e executivo de arquitetura para reforma e ampliação em 10 escolas", False),
    ("Contratação, em regime semi-integrado, para elaboração do Projeto Executivo e execução das obras de controle de inundações", True),
    ("Contratação de empresa para execução de trabalho social, no âmbito do novo PAC urbanização de favelas", False),
    ("Contratação de serviços móvel pessoal (SMP), visando à concessão de subvenção, para ampliação da infraestrutura de telecomunicações", False),
    ("Contratação de empresa para a fiscalização da execução da obra de alargamento da praia", False),
    ("Supervisão e fiscalização das obras do corredor de ônibus", False),
    ("Serviços de limpeza com dedicação exclusiva de mão de obra", False),
    ("Aquisição de pneus", False),
])
def test_obra(texto, obra):
    assert n.e_obra(texto) is obra


def lic(**k):
    return {"cnpj": "1", "processo": "", "valor": 100.0, "texto": "Drenagem e pavimentação da Servidão Nunes", "publicada": "2026-12-10", "prazo": "2027-01-20", **k}


def test_processo_igual_escrito_de_dois_jeitos():
    assert n._processo({"processo": "CC 90449/2026"}) == n._processo({"processo": "90449/2026"}) == "90449/2026"
    assert n._processo({"processo": "sem número"}) == ""


def test_repetidas():
    a, b = lic(processo="90449/2026"), lic(processo="90449/2026", publicada="2026-12-02", texto="Outra redação")
    [x] = n.juntar_repetidas([a, b])
    assert x["publicada"] == "2026-12-02"                                         # a primeira vez que ela apareceu
    assert len(n.juntar_repetidas([lic(), lic(processo="7/2026")])) == 1           # mesmo valor, mesmo assunto
    assert len(n.juntar_repetidas([lic(), lic(texto="Reforma da escola municipal")])) == 2
    assert len(n.juntar_repetidas([a, {**b, "cnpj": "2"}])) == 2                  # outro órgão
    assert len(n.juntar_repetidas([lic(processo="1/2026"), lic(processo="1/2026", valor=900.0)])) == 2


def aberta(esfera="M", orgao="MUNICIPIO DE X", poder="E", situacao=1):
    return {"numeroControlePNCP": "82892282000143-1-000565/2026", "orgaoEntidade": {"esferaId": esfera, "poderId": poder, "razaoSocial": orgao},
            "unidadeOrgao": {"codigoIbge": "4205407", "ufSigla": "SC"}, "situacaoCompraId": situacao, "objetoCompra": "Contenção de encostas",
            "valorTotalEstimado": 1.4e6, "processo": "1/2026", "dataPublicacaoPncp": "2026-12-10T10:00:00", "dataEncerramentoProposta": "2027-01-10T09:00:00"}


def test_ler_aberta():
    alvo, x = n.ler_aberta(aberta())
    assert alvo == "mun-4205407" and x["url"] == "https://pncp.gov.br/app/editais/82892282000143/2026/565" and x["prazo"] == "2027-01-10"
    assert n.ler_aberta(aberta("E"))[0] == "uf-SC"
    assert n.ler_aberta(aberta("F")) is None
    assert n.ler_aberta(aberta(orgao="CAMARA MUNICIPAL DE X")) is None
    assert n.ler_aberta(aberta(orgao="CONSORCIO INTERMUNICIPAL DE SAUDE")) is None
    assert n.ler_aberta(aberta(situacao=2)) is None                               # revogada


def test_valor_errado_sai(monkeypatch):
    lista = [{"id": "a", "valor": 9e9}, {"id": "b", "valor": 2e6}, {"id": "c", "valor": 5e5}]
    monkeypatch.setattr(n, "valor_confere", lambda x, gasto: x["id"] != "a")
    assert [x["id"] for x in n.tirar_errados(lista, 1e9)] == ["b", "c"]


def test_portal_mudo_nao_vira_cidade_sem_licitacao(monkeypatch):
    def json_(url):
        if "codigoMunicipioIbge" in url:
            raise RuntimeError("sem resposta")
        return {"data": [aberta()], "totalPaginas": 1} if "Contratacao=4" in url else None
    monkeypatch.setattr(contratos, "baixar_json", json_)
    monkeypatch.setattr(n, "RITMO", 0)
    lics, falhou = n.licitacoes({"mun-4205407"}, dt.date(2026, 12, 27))
    assert falhou == {"mun-4205407"} and len(lics["mun-4205407"]) == 1


def test_abertas_le_todas_as_paginas(monkeypatch):
    monkeypatch.setattr(n, "RITMO", 0)
    monkeypatch.setattr(contratos, "baixar_json", lambda url: {"data": [url.split("pagina=")[1].split("&")[0]], "totalPaginas": 3})
    assert n.abertas(dt.date(2026, 12, 27), 4) == ["1", "2", "3"]


def test_mes_fechado():
    assert n.mes_fechado(dt.date(2026, 12, 27)) == (2026, 11)
    assert n.mes_fechado(dt.date(2027, 1, 27)) == (2026, 12)


@pytest.mark.parametrize("objetos, tipo, area, para", [
    (["PISO DA ATENÇÃO PRIMÁRIA"], "Individual", "Saúde", "Postos de saúde"),
    ([], "Pix", "Encargos especiais", "Emenda Pix, sem uso informado"),
    ([], "Individual", "Urbanismo", "Ruas e obras urbanas"),
    (["Praça", "Escola"], "Pix", "", "Vários usos"),
    (["AQUISIÇÃO DE EQUIPAMENTO E MATERIAL PERMANENTE"], "Individual", "Saúde", "Equipamentos e móveis para a saúde"),
    (["EM ATENDIMENTO À DILIGÊNCIA DE 29/04/2026, ajustamos metas"], "Pix", "", "Emenda Pix, sem uso informado"),
])
def test_para_que(objetos, tipo, area, para):
    assert n.para_que(objetos, tipo, area, "", "") == para


def test_pagamento_sem_numero_nao_ganha_o_objeto_de_outro_fundo_com_o_mesmo_nome(tmp_path, monkeypatch):
    """Sem o número da emenda, o convênio do fundo de outro estado teria a mesma chave: o nome. Com o número, o objeto continua."""
    duckdb.execute(f"""COPY (SELECT *, 2026 ano, 12 mes, 'Governo estadual' grupo, '' ibge, 'SE' uf, 'Bancada' tipo, 'FUNDO ESTADUAL DE SAUDE' favorecido, '11222333000181' codigo
        FROM (VALUES ('Sem informação', 'Sem Informação', '', 900.0::DOUBLE), ('202511110001', 'BANCADA DE SERGIPE', 'Saúde', 500.0::DOUBLE)) v(emenda, autor, area, valor)) TO '{tmp_path}/p.parquet' (FORMAT parquet)""")
    duckdb.execute(f"""COPY (SELECT emenda, '' codigo, 'FUNDO ESTADUAL DE SAUDE' beneficiario, objeto, '' situacao
        FROM (VALUES ('Sem informação', 'Reforma do hospital de Vitória'), ('202511110001', 'Compra de ambulância')) v(emenda, objeto)) TO '{tmp_path}/t.parquet' (FORMAT parquet)""")
    (tmp_path / n.RESUMO).write_text(json.dumps({"copias": {}, "pagamentos": f"{tmp_path}/p.parquet", "textos": f"{tmp_path}/t.parquet"}), encoding="utf-8")
    con = duckdb.connect()
    monkeypatch.setattr(n.duckdb, "connect", lambda: SimpleNamespace(execute=lambda sql, *a: None if "httpfs" in sql else con.execute(sql, *a)))   # sem internet
    monkeypatch.setattr(n.aplicativo, "REFERENCIA", tmp_path)
    monkeypatch.setattr(n.aplicativo, "autores", lambda: ({}, ""))
    d = n.emendas({"uf-SE": {"nome": "Sergipe", "esfera": "est", "uf": "SE"}}, dt.date(2027, 1, 27))["uf-SE"]
    assert (d["total"], [(x["valor"], x["para"]) for x in d["maiores"]]) == (1400, [(900, ""), (500, "Ambulância")])


def test_teto_repetido_conta_uma_vez():
    def c(i, quem, valor=2.7e6, cnpj="1"):
        return {"id": i, "cnpj": cnpj, "texto": "Credenciamento de clínicas", "valor": valor, "quem": quem}
    assert n.tetos_repetidos([c("a", "A"), c("b", "B"), c("c", "C")]) == {"b", "c"}
    assert n.tetos_repetidos([c("a", "A"), c("b", "A")]) == set()            # a mesma empresa duas vezes são dois contratos
    assert n.tetos_repetidos([c("a", "A", 2e3), c("b", "B", 2e3)]) == set()    # dois professores com o mesmo cachê
    assert n.tetos_repetidos([c("a", "A"), c("b", "B", cnpj="2")]) == set()
