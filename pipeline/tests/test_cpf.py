"""Nenhum arquivo público sai com CPF (cpf.py): o texto fica sem o número, e a geração para se algum sobrar.

Os CPFs daqui são inventados: só a conta dos dois últimos dígitos fecha."""

import json
from pathlib import Path

import duckdb
import pytest

from orcamento_pipeline import contratos, explorador_contratos, explorador_emendas, obras_tcesp, pagamentos_mg, pagamentos_qlik, pagamentos_saida
from orcamento_pipeline import pagamentos as pb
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


CNPJ = "06981180000116"
ESCRITAS = [CPF, "123.456.789-09", "123.456.789.09", "123 456 789 09", "123.456.789 - 09", "123.456.789/09"]


@pytest.mark.parametrize("cpf", ESCRITAS)
def test_microempreendedor_com_cpf_no_nome_conta_como_pessoa(cpf):
    """Nas contas das prefeituras, o nome do microempreendedor é o de uma pessoa: entra só no total, sem nome."""
    nome = f"FULANO DE TAL {cpf}"
    linhas = [pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0),
              pagamentos_mg.linha("2", ["02", "2", "3.3.90.39.99 - X", CNPJ, nome, 5.0, 5.0, None])]
    resumo, _ = pagamentos_qlik.resumir(linhas)
    assert resumo["credores"] == [] and resumo["tipos"][pb.PESSOA] == 15
    assert "FULANO" not in json.dumps(resumo)


@pytest.mark.parametrize("nome", ["EMPRESA LTDA 12.345.678/0001-95", "EMPRESA LTDA 2025", "RADIO 0800 123 4567 LTDA"])
def test_nome_de_empresa_com_outros_numeros_continua_fornecedor(nome):
    resumo, _ = pagamentos_qlik.resumir([pagamentos_qlik.Linha("1", "PREFEITURA", CNPJ, nome, False, "3", "90", "39", 10.0, 10.0)])
    assert resumo["credores"] == [[nome, CNPJ, 10, 1]]


@pytest.mark.parametrize("lista", pagamentos_qlik.LISTAS)
def test_a_carga_dos_pagamentos_para_sem_dizer_o_nome(lista):
    with pytest.raises(SystemExit) as erro:
        pagamentos_saida.conferir_credores("XX", {"1": {"credores": [], lista: [["FULANO DE TAL 123.456.789.09", CNPJ, 1]]}})
    assert lista in str(erro.value) and "FULANO" not in str(erro.value) and "123" not in str(erro.value)


def test_nome_do_cadastro_com_cpf_sai_das_listas(tmp_path, monkeypatch):
    monkeypatch.setattr(pagamentos_qlik, "CACHE_CNPJ", tmp_path / "nomes.json")
    monkeypatch.setattr(pagamentos_qlik, "nome_do_cnpj", lambda cnpj, cache: f"FULANO DE TAL {CPF}")
    mun = {"1": {"credores": [["", CNPJ, 5, 1], ["EMPRESA LTDA", CNPJ, 3, 1]], "deEmenda": [["", CNPJ, 5]]}}
    pagamentos_qlik.completar_nomes(mun)
    assert mun == {"1": {"credores": [["EMPRESA LTDA", CNPJ, 3, 1]], "deEmenda": []}}


def test_obra_sem_descricao_fica_sem_o_cpf_de_quem_faz(monkeypatch):
    monkeypatch.setattr(obras_tcesp, "_municipios", dict)
    def linha(nome, objeto):
        return ["Exemplo", "Em execução - no prazo", "MUNICIPAL", 1.0, nome, "", "Prefeitura Municipal de Exemplo", 2025, objeto]
    tabela = [linha(f"FULANO DE TAL {CPF}", ""), linha(CPF, None), linha("X LTDA", "Reforma da praça, CPF 123.456.789-09")]
    doc = obras_tcesp.montar({"periodo": [["1", "Data Base: 17/10/2026"]], "municipios": [["3500000", "Exemplo"]], "tabela": tabela, "fontes": {}})
    assert sorted(o[0] for o in doc["obras"]) == ["Obra sem descrição", "Obra sem descrição, contratada com Fulano de Tal", "Reforma da praça"]
    doc["obras"][0][0] += f" {CPF}"
    with pytest.raises(SystemExit):
        obras_tcesp.juntar({"uf": {}, "setores": [], "quem_paga": []}, doc)


@pytest.mark.parametrize("nome", ["contratos.json", "contratos-resumo.json", "emendas-explorador-resumo.json", "emendas-mapa-resumo.json",
                                  "emendas-notas.json", "emendas-pix-notas.json", "obras-tcesp.json", "pagamentos-mg.json",
                                  "pagamentos-sp.json"])
def test_as_copias_que_o_site_le_estao_sem_cpf(nome):
    conferir_json(json.loads((REFERENCIA / nome).read_text(encoding="utf-8")), nome)
