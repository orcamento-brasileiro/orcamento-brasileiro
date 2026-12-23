"""Nenhum arquivo público sai com CPF (cpf.py): o texto fica sem o número, e a geração para se algum sobrar.

Os CPFs daqui são inventados: só a conta dos dois últimos dígitos fecha."""

import json
from pathlib import Path

import duckdb
import pytest

from orcamento_pipeline import contratos, explorador_contratos, explorador_emendas
from orcamento_pipeline.cpf import conferir_json, conferir_parquet, tem_cpf, texto_sem_cpf

CPF = "12345678909"
CRAS = "35123456789"   # 11 dígitos que não fecham a conta
REFERENCIA = Path(__file__).parents[1] / "referencia"


@pytest.mark.parametrize("texto, fica", [
    (f"FULANO DE TAL {CPF}", "FULANO DE TAL"),
    ("Fulano de Tal - CPF. 123.456.789-09", "Fulano de Tal"),
    ("FULANO DE TAL 123.456.789.09 - ME", "FULANO DE TAL - ME"),
    ("FULANO DE TAL 123 456 789 09", "FULANO DE TAL"),
    ("FULANO DE TAL 123.456.789/09", "FULANO DE TAL"),
    ("FULANO DE TAL 123,456,789-09", "FULANO DE TAL"),
    (f"FULANO DE TAL{CPF}", "FULANO DE TAL"),
    (f"Reforma do CRAS {CRAS}, no centro", f"Reforma do CRAS {CRAS}, no centro"),
    ("EMPRESA LTDA 12.345.678/0001-95", "EMPRESA LTDA 12.345.678/0001-95"),
    ("no valor de R$ 123.456.789,09", "no valor de R$ 123.456.789,09"),   # dinheiro, mesmo quando a conta fecha
    ("Código 11111111111", "Código 11111111111"),
])
def test_tira_o_cpf_e_deixa_os_outros_numeros(texto, fica):
    assert texto_sem_cpf(texto) == fica
    assert not tem_cpf(fica)


def test_objeto_cortado_nao_vira_cpf():
    # 14 dígitos que o corte em 600 letras deixaria com 11, e os 11 fecham a conta.
    assert not tem_cpf(explorador_emendas.objeto("x" * 588 + " " + CPF + "123"))


def test_emendas_param_com_cpf_e_nao_deixam_arquivo(tmp_path):
    destino, colunas = tmp_path / "p.parquet", {"favorecido": "VARCHAR", "valor": "DOUBLE"}
    with pytest.raises(SystemExit) as erro:
        explorador_emendas.gravar([{"favorecido": f"FULANO DE TAL {CPF}", "valor": 1.0}], destino, colunas, "valor")
    assert not destino.exists()
    assert "favorecido" in str(erro.value) and CPF not in str(erro.value) and "FULANO" not in str(erro.value)
    explorador_emendas.gravar([{"favorecido": explorador_emendas.limpo(f"FULANO  DE TAL {CPF}"), "valor": 1.0},
                               {"favorecido": f"CRAS {CRAS}", "valor": 2.0}], destino, colunas, "valor")
    assert duckdb.sql(f"SELECT favorecido FROM '{destino}' ORDER BY valor").fetchall() == [("FULANO DE TAL",), (f"CRAS {CRAS}",)]


@pytest.mark.parametrize("texto", [CPF, "123.456.789-09", "123 456 789 09", "123.456.789/09", f"TAL{CPF}"])
def test_a_trava_do_parquet_pega_todas_as_escritas(tmp_path, texto):
    arq = tmp_path / "x.parquet"
    duckdb.sql(f"COPY (SELECT 1 AS n, 'FULANO {texto}' AS nome) TO '{arq}' (FORMAT parquet)")
    with pytest.raises(SystemExit):
        conferir_parquet(arq)


def test_a_trava_do_json_olha_textos_e_chaves_mas_nao_valores():
    conferir_json({"valor": int(CPF), "nomes": ["FULANO DE TAL", CRAS]}, "x.json")
    for ruim in ({"a": [["FULANO " + CPF]]}, {CPF: 1}):
        with pytest.raises(SystemExit):
            conferir_json(ruim, "x.json")


def test_contrato_sem_cpf_no_nome_no_objeto_nem_no_lugar_do_cnpj():
    r = {"id": "x", "fornecedor": f"FULANO DE TAL {CPF}", "objeto": "Show de Fulano, CPF nº 123.456.789-09, na praça", "cnpj": CPF}
    assert explorador_contratos.sem_cpf(r) == {"id": "x", "fornecedor": "FULANO DE TAL", "objeto": "Show de Fulano, na praça", "cnpj": ""}
    assert explorador_contratos.sem_cpf(r | {"cnpj": "12345678000195"})["cnpj"] == "12345678000195"
    assert explorador_contratos.sem_cpf(r | {"fornecedor": CPF})["fornecedor"] == "Nome não informado"
    assert contratos.nome_empresa(f"FULANO  DE TAL {CPF}") == "FULANO DE TAL"
    # O portal traz pessoas cadastradas como empresa: o número delas não é guardado, nem em parte.
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PJ", "niFornecedor": CPF}) == ""
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PF", "niFornecedor": CPF}) == ""
    assert contratos.cnpj_do_fornecedor({"tipoPessoa": "PJ", "niFornecedor": "12345678000195"}) == "12345678000195"


@pytest.mark.parametrize("nome", ["contratos.json", "contratos-resumo.json", "emendas-explorador-resumo.json", "emendas-mapa-resumo.json",
                                  "emendas-notas.json", "emendas-pix-notas.json"])
def test_as_copias_que_o_site_le_estao_sem_cpf(nome):
    conferir_json(json.loads((REFERENCIA / nome).read_text(encoding="utf-8")), nome)
