"""Índice de gestão municipal: notas, letra, contas de três anos, regras descumpridas, quadro de pessoal e a junção.

    uv run -q python -m unittest tests.test_indice_gestao
"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import indice_gestao as ig


def ano(rc=100.0, receita=120.0, pessoal=45.0, juros=1.0, custeio=35.0, inv=10.0, caixa=20.0, rp=5.0, emp=30.0):
    return {"rc": rc, "receita": receita, "pessoal_liq": pessoal, "juros": juros, "custeio": custeio,
            "investimentos": inv, "inversoes": 0.0, "caixa": caixa, "rp_processados": rp, "rp_nao_processados": 0.0,
            "emprestimos_curto": 0.0, "emprestimos_longo": emp}


class TestNotaELetra(unittest.TestCase):
    def test_nota_presa_entre_zero_e_um(self):
        self.assertEqual(ig.nota(0.85, 1.05, 0.85), 1.0)
        self.assertEqual(ig.nota(0.80, 1.05, 0.85), 1.0)   # passar da meta não dá ponto a mais
        self.assertEqual(ig.nota(1.10, 1.05, 0.85), 0.0)
        self.assertAlmostEqual(ig.nota(0.95, 1.05, 0.85), 0.5)
        self.assertIsNone(ig.nota(None, 0, 1))

    def test_letra_e_sinal(self):
        self.assertEqual(ig.letra(0.90, False), "A")
        self.assertEqual(ig.letra(0.8999, False), "B")
        self.assertEqual(ig.letra(0.5, True), "C−")
        self.assertEqual(ig.letra(0.1, False), "D")
        self.assertEqual(ig.letra(None, True), "")

    def test_media_geometrica_puxa_para_baixo(self):
        self.assertAlmostEqual(ig.media_geometrica([1.0, 1.0, 1.0]), 1.0)
        # uma parte zerada vira 0,01: a média cai muito mais que a simples (0,67)
        self.assertLess(ig.media_geometrica([1.0, 1.0, 0.0]), 0.25)


class TestContas(unittest.TestCase):
    def test_tres_anos_somados_e_ano_corrente(self):
        r = ig.indicadores([ano(), ano(), ano(caixa=15.0)])
        self.assertAlmostEqual(r["poupanca"], 0.81)            # (45 + 1 + 35) ÷ 100, nos três anos
        self.assertAlmostEqual(r["pessoal"], 0.45)
        self.assertAlmostEqual(r["investimento"], 10 / 120)
        self.assertAlmostEqual(r["caixa_livre"], 0.10)         # (15 − 5) ÷ 100, só o último ano
        self.assertAlmostEqual(r["divida"], 0.30)

    def test_ano_que_nao_fecha_fica_sem_indicador(self):
        self.assertIsNone(ig.indicadores([ano(), ano(), ano(rc=40.0)]))    # receita corrente < metade da total
        self.assertIsNone(ig.indicadores([ano(), ano(), ano(pessoal=10.0)]))  # pessoal abaixo de 15%
        self.assertIsNone(ig.indicadores([ano(), ano(), None]))

    def test_ano_anterior_faltando_tira_so_as_somas(self):
        r = ig.indicadores([None, ano(), ano()])
        self.assertIsNone(r["poupanca"])
        self.assertIsNone(r["investimento"])
        self.assertAlmostEqual(r["pessoal"], 0.45)

    def test_parte_contas_pede_tres_notas(self):
        cheia = {k: v for k, v in zip(ig.METAS_CONTAS, (0.85, 0.45, 0.12, 0.10, 0.30))}
        self.assertEqual(ig.parte_contas(cheia)[0], 1.0)
        self.assertIsNone(ig.parte_contas({"poupanca": 0.9, "pessoal": 0.5})[0])
        self.assertIsNone(ig.parte_contas({**cheia, "marca": "contas-inconsistentes"})[0])


class TestRegras(unittest.TestCase):
    def base(self, **kw):
        return {"educacao": 26.0, "saude": 18.0, "pessoal_lrf": 0.45, "isp": "", "dca": "ok",
                "prazo_rreo": 1.0, "prazo_dca": 1.0, "prazo_rgf": 1.0, "qualidade": 0.95} | kw

    def test_tudo_cumprido(self):
        nota, notas, desc = ig.parte_regras(self.base())
        self.assertEqual(nota, 1.0)
        self.assertEqual(desc, [])
        self.assertIsNone(notas["previdencia"])   # sem fundo próprio, a regra não se aplica

    def test_descumpriu_poe_na_lista(self):
        _, notas, desc = ig.parte_regras(self.base(educacao=24.0, pessoal_lrf=0.57))
        self.assertEqual(desc, ["educacao", "pessoal"])
        self.assertAlmostEqual(notas["educacao"], 0.8)    # régua de 20% a 25%
        self.assertEqual(notas["pessoal_lrf"], 0.0)

    def test_minimo_da_lei_vale_para_todas(self):
        # o mínimo declarado não entra: 25% e 15% para todas
        self.assertEqual(ig.parte_regras(self.base(educacao=25.0, saude=15.0))[2], [])

    def test_prazo_e_media_dos_tres_relatorios(self):
        _, notas, _ = ig.parte_regras(self.base(prazo_rreo=0.5, prazo_dca=1.0, prazo_rgf=None))
        self.assertAlmostEqual(notas["prazo"], 0.75)

    def test_dca_nao_entregue(self):
        nota, notas, desc = ig.parte_regras(self.base(dca="nao-entregue"))
        self.assertEqual(notas["dca"], 0.0)
        self.assertIn("dca", desc)


class TestQuadro(unittest.TestCase):
    def test_vinculos_e_folha_parcial(self):
        campos = ["orgao", "situacao", "ibge", "mes", "detalhe", "bruto_soma", "acima_prefeito", "admitidos_12m",
                  "campo_admissao", *ig.ATIVOS]
        linhas = [
            {"orgao": "prefeitura", "situacao": "contado", "ibge": "1", "mes": "2026-11", "detalhe": "",
             "bruto_soma": "700", "acima_prefeito": "2", "admitidos_12m": '{"temporario": 10, "politico": 1}',
             "campo_admissao": "Admissão", "efetivo": "60", "efetivo_comissao": "5", "comissionado": "10",
             "temporario": "20", "clt": "5"},
            {"orgao": "prefeitura", "situacao": "contado", "ibge": "2", "mes": "2026-11",
             "detalhe": "valor zerado no portal: 100", "bruto_soma": "0", "acima_prefeito": "0", "admitidos_12m": "",
             "campo_admissao": "", "efetivo": "10"},
            {"orgao": "camara", "situacao": "contado", "ibge": "1", "mes": "2026-11", "efetivo": "9"},
        ]
        with tempfile.TemporaryDirectory() as d:
            with (Path(d) / "x.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=campos)
                w.writeheader()
                w.writerows({c: l.get(c, "") for c in campos} for l in linhas)
            with mock.patch.object(ig, "QUADRO", Path(d)):
                q = ig.ler_quadro({"1": {"pessoal_rs": 13000.0}})
        self.assertEqual(set(q), {"1", "2"})
        self.assertEqual(q["1"]["ativos"], 100)
        self.assertEqual(q["1"]["vinculos"], [60, 15, 5, 20, 5, 0])
        self.assertEqual(q["1"]["folha"], 0.7)            # 700 × 13 ÷ 13.000
        self.assertEqual(q["1"]["admitidos"], 10)         # o prefeito não conta entre os ativos
        self.assertTrue(q["2"]["parcial"])
        self.assertIsNone(q["2"]["acima_prefeito"])


class TestSite(unittest.TestCase):
    def test_letra_so_com_as_tres_partes_e_posicao(self):
        boa = {"marca": "", "poupanca": 0.85, "pessoal": 0.45, "investimento": 0.12, "caixa_livre": 0.10,
               "divida": 0.30, "educacao": 26.0, "saude": 18.0, "pessoal_lrf": 0.45, "isp": "", "dca": "ok",
               "prazo_rreo": 1.0, "prazo_dca": 1.0, "prazo_rgf": 1.0, "qualidade": 0.95, "pessoal_rs": 100.0}
        contas = {"1": boa, "2": boa | {"pessoal_lrf": 0.60}, "3": boa}
        tema = [100, 100, 100, 100, 100, "", [12, "2026-11", "aberto", "", 3]]
        transp = {
            "1": ["SP", "Uma", 1, "p", "", 100, "", "", [tema], "A", ""],
            "2": ["SP", "Duas", 2, "p", "", 100, "", "", [tema], "A", ""],
            "3": ["RJ", "Três", 3, "p", "", None, "m", "Ainda não achamos a folha", [None], "", ""],
            "5300108": ["DF", "Brasília", 5300108, "p", "", None, "m", "", [None], "", ""],
        }
        with mock.patch.object(ig, "ler_contas", return_value=(2025, contas)), \
             mock.patch.object(ig, "prefeituras_transparencia", return_value=("2026-12", transp)), \
             mock.patch.object(ig, "ler_quadro", return_value={}):
            doc = ig.montar_site()
        lista = {l[0]: l for l in doc["lista"]}
        self.assertEqual(lista[1][3:6], [100, "A", 1])
        self.assertTrue(lista[2][4].endswith("−"))       # passou do limite de pessoal
        self.assertEqual(lista[2][5], 2)
        self.assertEqual(lista[3][3:6], [None, "", None])   # sem portal, sem letra
        self.assertEqual(doc["resumo"]["com_letra"], 2)
        self.assertEqual(doc["resumo"]["descumpriu"], {"pessoal": 1})
        self.assertEqual(doc["resumo"]["sem_portal"], 1)
        self.assertNotIn(5300108, lista)                   # Brasília não tem prefeitura
        self.assertEqual(doc["ufs"]["SP"][0], 2)
        self.assertEqual(doc["cidades"]["3"]["portal"], [None, None, "m", "Ainda não achamos a folha"])


if __name__ == "__main__":
    unittest.main()
