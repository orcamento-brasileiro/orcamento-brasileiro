"""O índice da busca de contratos (indice_contratos.py): dele tem de sair cada texto inteiro, senão a busca acharia outra coisa."""

import gzip
import json

import duckdb
import numpy as np
import pytest

from orcamento_pipeline import indice_contratos
from orcamento_pipeline.indice_contratos import COLA, POSICOES, gerar

LINHAS = [   # id, esfera, ente, uf, quem, tipo, fornecedor, objeto, valor
    ("a", "Prefeitura", "2304400", "CE", "Prefeitura de Fortaleza", "Compras", "PADARIA SÃO JOÃO LTDA", "Aquisição de gêneros alimentícios para a merenda escolar", 10.5),
    ("b", "Prefeitura", "2304400", "CE", "Prefeitura de Fortaleza", "Serviços", "LIMPA TUDO S/A", "Coleta de lixo e de resíduos", 300.0),
    ("c", "Governo federal", "", "SP", "Comando do Exercito", "Serviços", "LIMPA TUDO S/A", "de  a  de", 20.25),   # espaços em dobro e só palavras comuns
    ("d", "Governo federal", "", "CE", "Comando do Exercito", "Compras", "", "- (merenda) -", 20.25),
    ("e", "Governo estadual", "23", "CE", "Governo do Ceará", "Obras", "ÁGUA & CIA", "", 1.0),
]


@pytest.fixture
def pasta(tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE t (id VARCHAR, esfera VARCHAR, ente VARCHAR, uf VARCHAR, quem VARCHAR, tipo VARCHAR, fornecedor VARCHAR, objeto VARCHAR, valor DOUBLE)")
    con.executemany("INSERT INTO t VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", LINHAS)
    con.execute(f"COPY (SELECT *, 'PJ' AS pessoa, '12345678000195' AS cnpj, DATE '2026-01-02' AS data, false AS teto FROM t) TO '{tmp_path}/c.parquet' (FORMAT parquet)")
    return gerar(tmp_path / "c.parquet", 2026, tmp_path / "publico")


def abrir(pasta, nome, tipo=None):
    dados = gzip.decompress((pasta / f"{nome}.bin").read_bytes())
    return np.frombuffer(dados, tipo) if tipo else dados.decode()


def sem_acento(s):
    return duckdb.connect().execute("SELECT strip_accents(lower(?))", [s]).fetchall()[0][0]   # conexão própria: a comum é de todos os testes


ORDEM = [LINHAS[i] for i in (1, 2, 3, 0, 4)]   # do maior valor para o menor; no empate, a ordem do arquivo


def test_cada_texto_sai_inteiro_do_indice(pasta):
    onde, contagens = np.fromfile(pasta / "ocorrencias.bin", "<u4"), abrir(pasta, "contagens", "<u4")
    unidades = np.repeat(np.array(abrir(pasta, "palavras").split("\n"), dtype=object), contagens)
    assert len(unidades) == len(onde)
    textos = [{} for _ in LINHAS]
    for x, u in zip(onde.tolist(), unidades, strict=True):
        textos[x // POSICOES][x % POSICOES] = u
    for (*_, fornecedor, objeto, _valor), t in zip(ORDEM, textos, strict=True):
        meio = next(i for i in range(len(t) + 1) if i not in t)   # a posição vazia separa o objeto do fornecedor
        assert " ".join(t[i] for i in range(meio)) == sem_acento(objeto)
        assert " ".join(t[i] for i in range(meio + 1, len(t) + 1)) == sem_acento(fornecedor)


def test_palavra_comum_fica_presa_a_seguinte(pasta):
    unidades = set(abrir(pasta, "palavras").split("\n"))
    assert {"coleta", "de lixo", "e de residuos", "para a merenda", "- (merenda)", "s/a"} <= unidades
    assert not unidades & (set(COLA) - {"de", "-"})   # sozinhas, só no fim de um texto
    assert json.loads(abrir(pasta, "indice"))["cola"] == COLA


def test_valores_lugares_e_textos(pasta):
    indice, n = json.loads(abrir(pasta, "indice")), len(LINHAS)
    contratos = gzip.decompress((pasta / "contratos.bin").read_bytes())
    assert np.frombuffer(contratos, "<f8", n).tolist() == [30000, 2025, 2025, 1050, 100]
    lugares = [indice["lugares"][i] for i in np.frombuffer(contratos, "<u2", n, n * 8)]
    assert [x[:2] for x in lugares] == [[r[2], r[4]] for r in ORDEM]
    assert lugares[1] == lugares[2] == ["", "Comando do Exercito", "", "Governo federal"]   # o órgão federal é um só em todo estado
    assert [indice["tipos"][i] for i in abrir(pasta, "tipos", "u1")] == [r[5] for r in ORDEM]
    assert abrir(pasta, "fornecedores", "<u4").tolist() == [0, 0, 1, 2, 3]
    blocos = (pasta / "textos.bin").read_bytes()
    assert indice["blocos"] == [len(blocos)]
    assert [x[0] for x in json.loads(gzip.decompress(blocos))] == [r[0] for r in ORDEM]
    assert json.loads(gzip.decompress(blocos))[0] == ["b", "CE", "Coleta de lixo e de resíduos", "LIMPA TUDO S/A", "PJ", "12345678000195", "2026-01-02", 0]


def test_so_liga_no_resumo_do_mesmo_ano(pasta, tmp_path, monkeypatch):
    resumo = tmp_path / "resumo.json"
    monkeypatch.setattr(indice_contratos, "RESUMOS", (resumo, tmp_path / "nao-existe.json"))
    resumo.write_text('{"ano":2025}', "utf-8")
    with pytest.raises(SystemExit, match="2025"):
        indice_contratos.ligar(pasta, 2026)
    resumo.write_text('{"ano":2026,"fora":3}', "utf-8")
    indice_contratos.ligar(pasta, 2026)
    assert json.loads(resumo.read_text("utf-8")) == {"ano": 2026, "fora": 3, "busca": f"{indice_contratos.ENDERECO}/{pasta.name}/"}
