"""O CPF que vem no nome do microempreendedor sai em todas as escritas, e a trava da rotina procura as mesmas. Os números são inventados."""

import importlib.util
import json
from pathlib import Path

import duckdb
import pytest

from orcamento_pipeline import emendas_notas
from orcamento_pipeline import painel_tcu_emendas as p

RAIZ = Path(__file__).parents[2]
ESCRITAS = ["12345678909", "123.456.789-09", "Cpf 123.456.789-09", "Cpf 123.456.789 - 09", "Cpf: 123.456.789 – 09", "123 456 789 09"]
FICAM = ["Empresa Ltda", "12.345.678 Fulano De Tal", "Empresa 12.345.678/0001-95", "Radio 0800 123 4567", "Loja 123.456.789 - Filial 09"]


@pytest.fixture(scope="module")
def trava():
    spec = importlib.util.spec_from_file_location("sem_cpf", RAIZ / ".github" / "scripts" / "sem-cpf.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("escrita", ESCRITAS)
def test_o_cpf_sai_do_nome_e_a_trava_o_ve(tmp_path, trava, escrita):
    nome = f"Fulano De Tal {escrita}"
    assert p.tirar_cpf(nome) == ("Fulano De Tal", "12345678909")
    duckdb.execute(f"COPY (SELECT ? AS nome) TO '{tmp_path / 'x.parquet'}' (FORMAT parquet)", [nome])
    assert len(trava.no_parquet(tmp_path / "x.parquet", duckdb.connect())) == 1
    (tmp_path / "x.json").write_text(json.dumps({"top": [[nome, ""]]}), "utf-8")
    assert len(trava.no_json(tmp_path / "x.json")) == 1
    assert "09" not in emendas_notas.cortar(nome)


@pytest.mark.parametrize("nome", FICAM)
def test_os_outros_numeros_ficam(tmp_path, trava, nome):
    assert p.tirar_cpf(nome) == (nome, "")
    duckdb.execute(f"COPY (SELECT ? AS nome) TO '{tmp_path / 'x.parquet'}' (FORMAT parquet)", [nome])
    assert trava.no_parquet(tmp_path / "x.parquet", duckdb.connect()) == []
