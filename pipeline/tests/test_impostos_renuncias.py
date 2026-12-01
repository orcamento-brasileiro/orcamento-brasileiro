"""A carga tributária e as renúncias (impostos_renuncias.py): as contas do arquivo de referência fecham."""

from __future__ import annotations

import copy
import json
import unittest

from orcamento_pipeline import impostos_renuncias as ir


class ImpostosRenuncias(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(ir.REFERENCIA.read_text(encoding="utf-8"))

    def test_o_arquivo_de_referencia_fecha(self):
        self.assertEqual(ir.conferir(self.doc), [])

    def test_a_carga_de_2025_e_a_soma_dos_tres_governos(self):
        c = self.doc["carga"]
        self.assertEqual(c["ano"], 2025)
        self.assertEqual(c["total"][3], 32.40)
        self.assertEqual([l[0] for l in c["esferas"]], ["federal", "estados", "prefeituras"])
        self.assertAlmostEqual(sum(l[2] for l in c["esferas"]), 4127.232, places=3)

    def test_o_consumo_e_a_maior_base(self):
        bases = self.doc["carga"]["bases"]
        self.assertEqual(max(bases, key=lambda l: l[2])[0], "consumo")

    def test_cada_imposto_e_de_um_dos_tres_governos(self):
        esferas = {l[0] for l in self.doc["carga"]["esferas"]}
        self.assertTrue(all(quem in esferas for _, quem, _ in self.doc["carga"]["impostos"]))

    def test_em_2027_o_pis_e_a_cofins_aparecem_zerados(self):
        linhas = {n: (a, d) for n, a, d in self.doc["seguinte"]["linhas"]}
        self.assertEqual(linhas["PIS e Cofins"], (176.722, 0.0))
        self.assertEqual(linhas["CBS, o imposto novo"], (None, 0.0))
        self.assertLess(self.doc["seguinte"]["total"], self.doc["diretrizes"]["total"])

    def test_a_meta_e_de_dois_por_cento_e_tem_excecoes(self):
        m = self.doc["meta"]
        self.assertEqual((m["pib_pct"], m["anos"], m["desde"]), (2, 8, 2021))
        self.assertIn("Simples Nacional", m["fora"])

    def test_o_resumo_cabe_em_tres_linhas(self):
        texto = ir.resumo(self.doc)
        self.assertEqual(len(texto.splitlines()), 3)
        self.assertIn("32.4% do PIB", texto)

    def test_a_conferencia_pega_soma_que_nao_fecha(self):
        doc = copy.deepcopy(self.doc)
        doc["carga"]["esferas"][0][2] += 1
        doc["diretrizes"]["tributos"][0][1] += 1
        doc["diretrizes"]["pib_pct"] = 5.0
        erros = ir.conferir(doc)
        self.assertEqual(len(erros), 3)
        self.assertIn("esferas", erros[0])
        self.assertIn("tributos somam", erros[1])
        self.assertIn("PIB", erros[2])

    def test_a_conferencia_pega_imposto_maior_que_o_governo(self):
        doc = copy.deepcopy(self.doc)
        doc["carga"]["impostos"][-1][2] = 10_000.0
        self.assertTrue(any("passa de tudo" in e for e in ir.conferir(doc)))

    def test_a_conferencia_pega_ano_seguinte_errado(self):
        doc = copy.deepcopy(self.doc)
        doc["seguinte"]["ano"] += 1
        self.assertTrue(any("ano seguinte" in e for e in ir.conferir(doc)))


if __name__ == "__main__":
    unittest.main()
