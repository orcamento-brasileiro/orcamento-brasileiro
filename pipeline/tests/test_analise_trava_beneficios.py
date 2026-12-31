"""A análise da trava dos benefícios de imposto (analise_trava_beneficios.py): as contas, com números pequenos."""

from __future__ import annotations

import unittest

from orcamento_pipeline import analise_trava_beneficios as at


class Contas(unittest.TestCase):
    def test_deficit_liga_a_trava_no_ano_seguinte_ou_no_outro(self):
        res = {2024: -10.0, 2025: -20.0, 2026: -5.0}
        # 2024 não conta ("a partir do exercício de 2025").
        self.assertEqual(at.anos_com_trava(res, 1), [2026, 2027])
        self.assertEqual(at.anos_com_trava(res, 2), [2027, 2028])

    def test_sobra_desliga_a_trava(self):
        res = {2025: -20.0, 2026: 3.0, 2027: -1.0}
        self.assertEqual(at.anos_com_trava(res, 1), [2026, 2028])
        self.assertEqual(at.anos_com_trava(res, 2), [2027, 2029])

    def test_lei_de_2026_so_tem_trava_na_leitura_1(self):
        ins = {"leis_2026": {"lista": [{"data": "2026-02-13", "renuncia": 800}, {"data": "2027-01-05", "renuncia": 10}]}}
        a, b = at.leis_2026(ins, "2026-01-30", [2026], [2027])
        self.assertTrue(a["depois_da_divulgacao"] and a["com_trava_leitura_1"])
        self.assertFalse(a["com_trava_leitura_2"])
        self.assertTrue(b["com_trava_leitura_1"] is False and b["com_trava_leitura_2"])

    def test_exemplo_de_100_reais(self):
        lei = {"aliquota_cheia": [1.65, 7.6], "aliquota_antes": [1.52, 7.0], "aliquota_depois": [0.62, 2.83]}
        self.assertEqual(at.exemplo_reiq(lei), {"cheio": 9.25, "antes": 8.52, "depois": 3.45})

    def test_freio_corta_20_por_cento_fora_da_constituicao(self):
        ins = {"freio": {"limite": 0.8, "da_constituicao": {"itens": [["A", "art. 1", 30000.0], ["B", "art. 2", 10000.0]]}}}
        f = at.freio(ins, 140.0)
        self.assertEqual(f["da_constituicao_bi"], 40.0)
        self.assertEqual(f["corte_bi"], 20.0)
        self.assertEqual(f["corte_sem_excecao_bi"], 28.0)


if __name__ == "__main__":
    unittest.main()
