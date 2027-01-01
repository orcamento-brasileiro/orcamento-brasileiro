"""Os pagamentos e convênios que a CGU publica sem dizer a emenda ("Sem informação") não são uma emenda só.

Eram umas 18 mil linhas com a mesma chave, e a última dava a sua área (Segurança pública) e o seu lugar a todas."""

import csv
import io
import json
import zipfile

import duckdb
import pytest

from orcamento_pipeline import comissao_destino, emendas, emendas_apoio, fns
from orcamento_pipeline import explorador_emendas as explorador

SEM, COM = "Sem informação", "202511110001"
IBGE = {"SANTOS": "3548500", "RECIFE": "2611606"}


def tabela(linhas):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=linhas[0].keys(), delimiter=";")
    w.writeheader()
    w.writerows(linhas)
    return f.getvalue().encode("latin-1")


def principal(codigo, area, uf):
    return {"Código da Emenda": codigo, "Ano da Emenda": "2020", "Nome do Autor da Emenda": "Sem informação" if codigo == SEM else "FULANO",
            "UF": uf, "Município": "Sem informação", "Nome Função": area}


def pagamento(codigo, cidade, uf, valor, mes="202505", tipo="Emenda Individual - Transferências com Finalidade Definida"):
    return {"Código da Emenda": codigo, "Tipo de Emenda": tipo, "Nome do Autor da Emenda": "Sem informação" if codigo == SEM else "FULANO",
            "Código do Favorecido": "11222333000181", "Favorecido": f"MUNICIPIO DE {cidade}", "Tipo Favorecido": "Pessoa Jurídica",
            "Natureza Jurídica": "Município", "Município Favorecido": cidade, "UF Favorecido": uf, "Ano/Mês": mes, "Valor Recebido": valor}


def convenio(codigo, objeto, lugar, area, tipo, publicado):
    return {"Código da Emenda": codigo, "Nome Função": area, "Localidade do gasto": lugar, "Tipo de Emenda": tipo, "Data Publicação Convênio": publicado,
            "Convenente": "FUNDO ESTADUAL DE SAUDE", "Objeto Convênio": objeto, "Valor Convênio": "500,00"}


@pytest.fixture
def portal(tmp_path, monkeypatch):
    """O arquivo da CGU com duas linhas sem código, de áreas diferentes: a última é a da segurança."""
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        z.writestr("EmendasParlamentares.csv", tabela([
            principal(COM, "Educação", "SÃO PAULO"), principal(SEM, "Saúde", "SÃO PAULO"), principal(SEM, "Segurança pública", "PERNAMBUCO")]))
        z.writestr("EmendasParlamentares_PorFavorecido.csv", tabela([
            pagamento(SEM, "SANTOS", "SP", "700,00"), pagamento(COM, "SANTOS", "SP", "300,00"), pagamento(SEM, "RECIFE", "PE", "50,00"),
            pagamento(SEM, "SANTOS", "SP", "20,00", tipo="Emenda de Comissão"), pagamento(COM, "SANTOS", "SP", "1,00", "202601")]))
        z.writestr("EmendasParlamentares_Convenios.csv", tabela([
            convenio(SEM, "Ponte", "SANTOS - SP", "Urbanismo", "Emenda de Relator", "27/12/2016"), convenio(COM, "Escola", "RECIFE - PE", "Saúde", "Emenda de Bancada", "10/01/2021"),
            convenio(SEM, "Hospital", "ACRE (UF)", "Saúde", "Emenda de Bancada", "05/01/2012")]))
        z.writestr("EmendasParlamentares_PlanodeTrabalhoTransferenciasEspeciais.csv", "Emenda Parlamentar\n")
        z.writestr("EmendasParlamentares_Parcerias.csv", "Emenda Parlamentar\n")
    arquivo = tmp_path / "EmendasParlamentares.zip"
    arquivo.write_bytes(saida.getvalue())
    for m in (emendas, explorador, emendas_apoio):
        monkeypatch.setattr(m, "casador", lambda: lambda nome, uf: IBGE.get(nome))
    for m in (explorador, emendas_apoio):
        monkeypatch.setattr(m, "ZIP", arquivo)
        monkeypatch.setattr(m, "nomes_ibge", dict)
    monkeypatch.setattr(emendas.c, "RAIZ", tmp_path)
    monkeypatch.setattr(fns, "ler", lambda: fns.Divisor({}, 0.0, 0.0))
    monkeypatch.setattr(comissao_destino, "ler", lambda: comissao_destino.Destinos({"fundos": [], "pagos": {}}))
    return arquivo


def test_na_cidade_o_pagamento_sem_codigo_fica_sem_area_e_o_total_nao_muda(portal, tmp_path, monkeypatch):
    monkeypatch.setattr(emendas, "PASTA", tmp_path / "zip")
    monkeypatch.setattr(emendas, "SAIDA", tmp_path / "emendas.json")
    monkeypatch.setattr(emendas.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(portal.read_bytes()))
    emendas.main()
    doc = json.loads((tmp_path / "emendas.json").read_text())
    assert doc["areas"]["3548500"]["2025"] == [["Área não informada", 720], ["Educação", 300]]
    assert doc["areas"]["2611606"]["2025"] == [["Área não informada", 50]]
    assert doc["mun"]["3548500"]["2025"][0] == 1020 and doc["mun"]["2611606"]["2025"][0] == 50


@pytest.fixture
def gravado(portal, tmp_path, monkeypatch):
    """Uma consulta aos Parquets que o explorador grava a partir do arquivo de teste."""
    monkeypatch.setattr(explorador, "PASTA", tmp_path / "publico")
    monkeypatch.setattr(explorador, "SAIDA_RESUMO", tmp_path / "site" / "resumo.json")
    monkeypatch.setattr(explorador, "REFERENCIA_RESUMO", tmp_path / "referencia" / "resumo.json")
    monkeypatch.setattr(explorador, "panorama", lambda *a: {})
    monkeypatch.setattr("sys.argv", ["explorador-emendas"])
    explorador.main()
    return lambda s: duckdb.sql(s.replace("@", str(tmp_path / "publico" / "emendas-"))).fetchall()


def test_no_explorador_a_area_do_pagamento_sem_codigo_nao_vem_de_outra_linha(gravado):
    assert gravado("SELECT emenda, area, sum(valor) FROM '@pagamentos.parquet' GROUP BY ALL ORDER BY 1") == [(COM, "Educação", 301.0), (SEM, "", 770.0)]


def test_cada_convenio_sem_codigo_tem_o_lugar_a_area_o_tipo_e_a_data_dele(gravado):
    """O autor e o ano da emenda a CGU não diz: a data é a da publicação do convênio, e não vira o ano."""
    assert gravado("SELECT objeto, uf, municipio, area, tipo, publicado, ano, autor, valor FROM '@textos.parquet' WHERE emenda = 'Sem informação' ORDER BY 1") == [
        ("Hospital", "AC", "", "Saúde", "Bancada", "2012-01-05", 0, "", 500.0),
        ("Ponte", "SP", "Santos", "Urbanismo", "Relator", "2016-12-27", 0, "", 500.0)]


def test_o_convenio_com_codigo_continua_com_o_que_a_emenda_diz(gravado):
    assert gravado(f"SELECT objeto, uf, municipio, ano, autor, area, tipo, publicado FROM '@textos.parquet' WHERE emenda = '{COM}'") == [
        ("Escola", "SÃO PAULO", "Sem Informação", 2020, "Fulano", "", "", "")]


@pytest.mark.parametrize("escrito, lugar", [
    ("BOA VISTA - RR", ("RR", "Boa Vista")), ("JI-PARANÁ - RO", ("RO", "Ji-Paraná")), ("SAO THOME DAS LETRAS - MG", ("MG", "São Thomé das Letras")),
    ("ACRE (UF)", ("AC", "")), ("DISTRITO FEDERAL (UF)", ("DF", "")), ("Nacional", ("Nacional", "")), ("Centro-Oeste", ("Centro-Oeste", "")), ("", ("", ""))])
def test_lugar_do_gasto(escrito, lugar):
    codigos, oficiais = {"SAO THOME DAS LETRAS": "1", "JI-PARANÁ": "2"}, {"1": "São Thomé das Letras", "2": "Ji-Paraná"}
    assert explorador.lugar_do_gasto(escrito, lambda nome, uf: codigos.get(nome), oficiais) == lugar


def test_na_emenda_de_comissao_sem_codigo_a_area_fica_vazia(portal):
    _, quem, *_ = emendas_apoio.ler_pagamentos()
    assert [q["area"] for q in quem.values()] == [""]
