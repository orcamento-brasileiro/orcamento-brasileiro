"""Nenhum texto público sai com o telefone ou o e-mail de alguém (contatos.py), e a geração para se algum sobrar.

Os nomes, os números e os endereços daqui são inventados. Os casos ficam em contatos.json, que o aplicativo de celular também lê."""

import json
from collections import Counter
from pathlib import Path

import duckdb
import pytest

from orcamento_pipeline import contratos, emendas_pix_notas, explorador_contratos, explorador_emendas
from orcamento_pipeline.contatos import conferir_json, conferir_parquet, sem_contato, tem_contato
from orcamento_pipeline.textos_contratos import nome_limpo, sem_dados

CASOS = json.loads((Path(__file__).parent / "contatos.json").read_text(encoding="utf-8"))
REFERENCIA = Path(__file__).parents[1] / "referencia"
FONE = "(11) 98765-4321"
EMAIL = "fulana@exemplo.com.br"


@pytest.mark.parametrize("texto, fica", CASOS["sai"])
def test_sai_o_contato_e_fica_o_resto(texto, fica):
    assert tem_contato(texto)
    assert sem_contato(texto) == fica
    assert not tem_contato(fica)


@pytest.mark.parametrize("texto", CASOS["fica"])
def test_o_que_nao_e_contato_de_ninguem_fica(texto):
    assert not tem_contato(texto)
    assert sem_contato(texto) == texto


def test_sem_texto():
    assert sem_contato(None) == sem_contato("") == ""


# ---- As travas: param a geração, e só dizem quantos são (o registro da execução no GitHub é público)

@pytest.mark.parametrize("contato", [FONE, EMAIL, "11.98765.4321", "tel. 3456-7890", "fone 3456\u20137890", "contato (11) 9876"])
def test_a_trava_do_parquet_pega_todas_as_escritas(tmp_path, contato):
    arq = tmp_path / "x.parquet"
    duckdb.connect().execute(f"COPY (SELECT 1 AS n, 'Falar com Fulana, {contato}' AS objeto) TO '{arq}' (FORMAT parquet)")
    with pytest.raises(SystemExit, match="parei: 1 textos com telefone ou e-mail de pessoa em x.parquet, coluna objeto") as erro:
        conferir_parquet(arq)
    assert contato not in str(erro.value) and "Fulana" not in str(erro.value)


@pytest.mark.parametrize("texto", CASOS["fica"])
def test_a_trava_do_parquet_deixa_passar_o_resto(tmp_path, texto):
    arq = tmp_path / "x.parquet"
    duckdb.connect().execute(f"COPY (SELECT ? AS objeto) TO '{arq}' (FORMAT parquet)", [texto])
    conferir_parquet(arq)


def test_a_trava_do_json():
    conferir_json({"valor": 11987654321, "objetos": CASOS["fica"]}, "x.json")
    for ruim in ({"a": [["Fulana " + FONE]]}, {EMAIL: 1}):
        with pytest.raises(SystemExit, match="parei") as erro:
            conferir_json(ruim, "x.json")
        assert FONE not in str(erro.value) and EMAIL not in str(erro.value)


# ---- As cargas

def test_emendas(tmp_path):
    assert explorador_emendas.limpo(f"Reforma  da escola. Contato: Fulana {FONE}") == "Reforma da escola."
    # O corte em 600 letras deixaria meio telefone no fim.
    cortado = explorador_emendas.objeto("x" * 580 + f" contato: {FONE}")
    assert cortado == "x" * 580
    destino, colunas = tmp_path / "t.parquet", {"objeto": "VARCHAR", "valor": "DOUBLE"}
    with pytest.raises(SystemExit, match="telefone ou e-mail"):
        explorador_emendas.gravar([{"objeto": f"Reforma, {EMAIL}", "valor": 1.0}], destino, colunas, "valor")
    assert not destino.exists()


def test_notas_das_emendas_pix():
    linha = emendas_pix_notas.limpar({"objeto_executor": f"Reforma da escola, contato {FONE}", "descritivo_relatorio_gestao": None})
    assert linha == {"objeto_executor": "Reforma da escola", "descritivo_relatorio_gestao": ""}
    # O órgão que só escreveu o próprio e-mail: ele fica no texto, mas não vira título.
    assert emendas_pix_notas.titulo("gabinete@cidade.sp.gov.br", "Cidade") == ""


def test_contratos():
    tirados = Counter()
    assert sem_dados(f"Aula de dança - contato Fulana {FONE}", False, tirados) == "Aula de dança"
    assert sem_dados(f"Aula de dança, CPF 123.456.789-09, e-mail {EMAIL}", True, tirados) == "Aula de dança"
    assert tirados["telefone ou e-mail"] == 2
    assert sem_dados("Aula de dança, dúvidas em escola@cidade.sp.gov.br", False) == "Aula de dança, dúvidas em escola@cidade.sp.gov.br"
    assert nome_limpo(f"FULANA DE TAL {FONE}") == contratos.nome_empresa(f"FULANA DE TAL {EMAIL}") == "FULANA DE TAL"
    assert nome_limpo(EMAIL) == "Nome não informado"


def test_o_explorador_de_contratos_nao_grava_se_sobrar_contato(tmp_path, monkeypatch):
    monkeypatch.setattr(explorador_contratos, "SAIDA_PARQUET", tmp_path / "publico" / "contratos-{ano}.parquet")
    monkeypatch.setattr(explorador_contratos, "NOMES", tmp_path / "nomes.json")
    monkeypatch.setattr(explorador_contratos, "limpar_tabela", lambda *_: Counter())
    (tmp_path / "nomes.json").write_text('{"mun": {}}', "utf-8")
    con = duckdb.connect()
    con.execute("CREATE TABLE t AS SELECT 'SP' AS uf, '1234567' AS ente, '' AS cnpj, 1.0 AS valor, ? AS objeto", [f"Aula, {FONE}"])
    with pytest.raises(SystemExit, match="telefone ou e-mail"):
        explorador_contratos.gravar(con, tmp_path, 2026)
    assert not list((tmp_path / "publico").glob("*"))


@pytest.mark.parametrize("nome", ["contratos.json", "contratos-resumo.json", "emendas-explorador-resumo.json", "emendas-mapa-resumo.json",
                                  "emendas-notas.json", "emendas-pix-notas.json"])
def test_as_copias_que_o_site_le_estao_sem_contato(nome):
    conferir_json(json.loads((REFERENCIA / nome).read_text(encoding="utf-8")), nome)
