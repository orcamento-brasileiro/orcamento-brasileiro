"""A regra fiscal (regra_fiscal.py): as contas do arquivo de referência fecham e a conferência pega erro de soma."""

from __future__ import annotations

import copy
import json
import unittest

from orcamento_pipeline import regra_fiscal as rf


class RegraFiscal(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(rf.REFERENCIA.read_text(encoding="utf-8"))
        self.por_ano = {a["ano"]: a for a in self.doc["anos"]}

    def test_o_arquivo_de_referencia_fecha(self):
        self.assertEqual(rf.conferir(self.doc), [])

    def test_o_que_conta_para_a_meta_e_o_resultado_mais_os_descontos(self):
        self.assertEqual(rf.para_a_meta(self.por_ano[2024]), -13479.7)
        self.assertEqual(rf.para_a_meta(self.por_ano[2025]), -10003.7)
        self.assertEqual(rf.para_a_meta(self.por_ano[2026]), -12321.8)

    def test_2024_e_2025_cumpriram_e_a_previsao_de_2026_fica_abaixo_do_minimo(self):
        self.assertTrue(rf.cumpriu(self.por_ano[2024]))
        self.assertTrue(rf.cumpriu(self.por_ano[2025]))
        self.assertFalse(rf.cumpriu(self.por_ano[2026]))

    def test_o_contingenciamento_em_vigor_e_o_que_falta_para_o_minimo_da_meta(self):
        ultimo = self.doc["contencao"][-1]
        ano = self.por_ano[ultimo["ano"]]
        self.assertAlmostEqual(ultimo["contingenciamento"], ano["faixa"][0] - rf.para_a_meta(ano), places=1)

    def test_o_crescimento_do_limite_sai_da_receita(self):
        # 2024: 70% de 2,43% dá 1,7%; 2025: 70% de 5,78% daria 4,0%, e o teto corta para 2,5%.
        self.assertEqual(self.por_ano[2024]["crescimento"], 1.7)
        self.assertEqual(self.por_ano[2025]["crescimento"], self.doc["regra"]["teto"])
        errado = copy.deepcopy(self.doc)
        errado["anos"][0]["receita"] = 1.0
        self.assertTrue(any("não sai da receita" in e for e in rf.conferir(errado)))

    def test_a_conferencia_pega_desconto_que_nao_soma(self):
        errado = copy.deepcopy(self.doc)
        errado["anos"][0]["descontos"][0][1] += 100
        self.assertTrue(any("descontos somam" in e for e in rf.conferir(errado)))

    def test_a_conferencia_pega_faixa_fora_do_centro(self):
        errado = copy.deepcopy(self.doc)
        errado["anos"][2]["faixa"][1] += 1000
        self.assertTrue(any("centrada" in e for e in rf.conferir(errado)))


if __name__ == "__main__":
    unittest.main()
