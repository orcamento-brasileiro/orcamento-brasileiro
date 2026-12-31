"""Testes do acumulado do painel do TCU (os repasses que já saíram da janela de cinco anos), sem rede.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import duckdb

from orcamento_pipeline import painel_tcu_emendas as p

CNPJ_A, CNPJ_B = "11222333000181", "33530702000136"


def gravar(pasta: Path, carga: str, transf: list[tuple], contas: list[tuple], pagos: list[tuple], cnpjs: list[str], com_data=True,
           forma="Fundo a Fundo", nome="Empresa") -> None:
    """Uma carga: transf = (emenda, conta, data, valor); contas = (conta, receita, despesa); pagos = (conta, ano, cnpj, pago)."""
    pasta.mkdir(parents=True)
    con = duckdb.connect()

    def tabela(nome, colunas, linhas):
        con.execute(f"CREATE OR REPLACE TABLE x ({colunas})")
        if linhas:
            con.executemany(f"INSERT INTO x VALUES ({', '.join('?' * len(linhas[0]))})", linhas)
        con.execute(f"COPY x TO '{pasta / nome}.parquet' (FORMAT parquet)")

    tabela("transferencias", "emenda VARCHAR, forma VARCHAR, conta VARCHAR, siafi VARCHAR, ibge VARCHAR, cnpj_favorecido VARCHAR, ano INTEGER, "
           "data DATE, valor DOUBLE", [(e, forma, c, "0001", "2501104", "", int(d[:4]), d, v) for e, c, d, v in transf])
    if not com_data:
        con.execute(f"COPY (SELECT * EXCLUDE (data) FROM x) TO '{pasta}/transferencias.parquet' (FORMAT parquet)")
    tabela(".totais", "conta VARCHAR, receita DOUBLE, despesa DOUBLE", contas)
    tabela(".pagamentos", "conta VARCHAR, ano INTEGER, cnpj VARCHAR, pago DOUBLE", pagos)
    tabela("cnpjs", ", ".join(f"{x} VARCHAR" for x in ("cnpj", "nome", "esfera", "natureza", "atividade", "municipio_fornecedor",
                                                        "uf_fornecedor", "cpf_mascarado")) + ", pessoa BOOLEAN",
           [(c, f"{nome} {c[:2]}", "Empresarial", "", "", "", "", "", False) for c in cnpjs])
    p.ratear(con, pasta)
    (pasta / "versao.json").write_text(json.dumps({"carga": carga}), encoding="utf-8")
    con.close()


class TestLer(unittest.TestCase):
    def test_a_ultima_linha_de_uma_pagina_nao_conta_duas_vezes(self):
        paginas = [([["1", 10.0], ["2", 20.0]], ["2"]), ([["2", 20.0], ["2", 5.0], ["3", 30.0]], ["3"]), ([["3", 30.0]], None)]
        respostas = [{"results": [{"result": {"data": {"dsr": {"DS": [{"linhas": l, "RT": rt}]}}}}]} for l, rt in paginas]
        q = p.Consulta().coluna(p.C, "BAC Titular", "conta").soma(p.C, "Valor da Despesa", "pago")
        with mock.patch.object(p.powerbi, "_pedir", side_effect=respostas), \
             mock.patch.object(p.powerbi, "ler_dsr", side_effect=lambda ds: list(ds["linhas"])):
            linhas = [(r["conta"], r["pago"]) for pagina in p.ler("k", "h", 1, q, pausa=0) for r in pagina]
        self.assertEqual(linhas, [("1", 10.0), ("2", 20.0), ("2", 5.0), ("3", 30.0)])


class TestAcumular(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        self.nova = self.raiz / "nova"
        m = mock.patch.object(p, "PASTA", self.nova)
        m.start()
        self.addCleanup(m.stop)

    def ler(self, sql: str) -> list[tuple]:
        return duckdb.execute(sql.replace("@", f"{self.nova}/fundo/")).fetchall()

    def cargas(self, com_data=True, receita_nova=300.0):
        # Conta 1: a emenda E1 saiu da janela, e a E2 continua. Conta 2: só tinha a E1, e o painel não a traz mais.
        gravar(self.raiz / "velha/fundo", "2026-12-10",
               [("E1", "1", "2021-12-20", 100.0), ("E2", "1", "2022-02-01", 200.0), ("E1", "2", "2021-12-20", 50.0)],
               [("1", 300.0, 300.0), ("2", 50.0, 50.0), ("2", 50.0, 50.0)],   # a conta 2 veio em dobro
               [("1", 2022, CNPJ_A, 150.0), ("1", 2022, "", 10.0), ("1", 2022, "", 10.0), ("2", 2022, CNPJ_B, 50.0)], [CNPJ_A, CNPJ_B, ""], com_data)
        # Na carga nova, o TCU corrigiu o valor da E2: dentro da janela, vale o dela.
        gravar(self.nova / "fundo", "2026-12-31", [("E2", "1", "2022-02-01", 180.0)], [("1", receita_nova, 300.0)],
               [("1", 2022, CNPJ_A, 150.0), ("1", 2022, "", 10.0), ("1", 2022, "", 10.0), ("1", 2023, CNPJ_A, 5.0)], [CNPJ_A, ""])

    def conferir(self):
        p.acumular(self.raiz / "velha")
        self.assertEqual(self.ler("SELECT emenda, conta, valor FROM '@transferencias.parquet' ORDER BY ALL"),
                         [("E1", "1", 100.0), ("E1", "2", 50.0), ("E2", "1", 180.0)])
        # A conta 1 voltou a ser quase só de emenda; a conta 2 voltou com o seu pagamento.
        self.assertEqual(self.ler("SELECT conta, receita, emendas, n_emendas FROM '@contas.parquet' ORDER BY 1"),
                         [("1", 300.0, 280.0, 2), ("2", 50.0, 50.0, 1)])
        # Dois pagamentos iguais sem CNPJ continuam dois, em cada emenda.
        self.assertEqual(self.ler("SELECT emenda, conta, count(*), sum(pago_conta) FROM '@fornecedores.parquet' GROUP BY ALL ORDER BY ALL"),
                         [("E1", "1", 4, 175.0), ("E1", "2", 1, 50.0), ("E2", "1", 4, 175.0)])
        self.assertEqual(self.ler("SELECT pago_emenda FROM '@fornecedores.parquet' WHERE emenda = 'E1' AND pago_conta = 150"), [(50.0,)])
        self.assertEqual(self.ler("SELECT cnpj FROM '@cnpjs.parquet' ORDER BY 1"), [("",), (CNPJ_A,), (CNPJ_B,)])
        v = json.loads((self.nova / "fundo/versao.json").read_text())
        self.assertEqual((v["carga"], v["acumulada_com"], v["inicio_da_janela"]), ("2026-12-31", "2026-12-10", "2022-02-01"))
        self.assertEqual(list((self.nova / "fundo").glob(".*.parquet")), [])

    def test_traz_o_que_saiu_da_janela(self):
        self.cargas()
        self.conferir()

    def test_carga_antiga_so_com_o_ano(self):
        self.cargas(com_data=False)
        self.conferir()

    def test_nao_acumula_duas_vezes(self):
        self.cargas()
        p.acumular(self.raiz / "velha")
        with self.assertRaises(SystemExit):
            p.acumular(self.raiz / "velha")

    def test_para_se_o_extrato_encolheu(self):
        self.cargas(receita_nova=250.0)
        with self.assertRaisesRegex(SystemExit, "encolheu"):
            p.acumular(self.raiz / "velha")


class TestJuntar(unittest.TestCase):
    def test_a_mesma_emenda_por_dois_caminhos_conta_uma_vez(self):
        # A conta recebeu a E1 metade por convênio e metade por fundo a fundo, e pagou 100 a uma empresa, que tem um nome
        # em cada cadastro.
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            for pasta, forma, data, nome in (("fundo", "Fundo a Fundo", "2023-01-10", "Antiga"),
                                             ("pix-voluntaria", "Transf. Voluntária", "2022-01-10", "Nova")):
                gravar(raiz / "brutos" / pasta, "2026-12-31", [("E1", "1", data, 50.0)], [("1", 100.0, 100.0)],
                       [("1", 2023, CNPJ_A, 100.0)], [CNPJ_A], forma=forma, nome=nome)
            with mock.patch.object(p, "PASTA", raiz / "brutos"), mock.patch.object(p, "PUBLICO", raiz / "publico"), \
                 mock.patch.object(p.c, "RAIZ", raiz):
                p.juntar()
            linhas = duckdb.execute(f"SELECT forma, pago_conta, pago_emenda FROM '{raiz}/publico/PB.parquet' ORDER BY 1").fetchall()
        self.assertEqual(linhas, [("Fundo a Fundo", 100.0, 50.0), ("Transf. Voluntária", 100.0, 50.0)])


if __name__ == "__main__":
    unittest.main()
