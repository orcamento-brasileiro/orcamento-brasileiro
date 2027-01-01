"""A análise da trava dos benefícios de imposto (analise_trava_beneficios.py): as contas, com números pequenos."""

from __future__ import annotations

import json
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
        a, b = at.marcar([{"data": "2026-02-13"}, {"data": "2027-01-05"}], "2026-01-30", [2026], [2027])
        self.assertTrue(a["depois_da_divulgacao"] and a["com_trava_leitura_1"])
        self.assertFalse(a["com_trava_leitura_2"])
        self.assertTrue(b["com_trava_leitura_1"] is False and b["com_trava_leitura_2"])

    def test_contagem_separa_a_lista_do_governo_da_nossa(self):
        lei = lambda norma, cita, um: {"norma": norma, "cita_6a": cita, "com_trava_leitura_1": um, "com_trava_leitura_2": not um}  # noqa: E731
        n = at.contar([lei("A", False, True)], [lei("B", True, True), lei("C", False, False)])
        self.assertEqual((n["total"], n["governo"], n["nossas"]), (3, 1, 2))
        self.assertEqual(n["falam_da_trava"], ["B"])
        self.assertEqual((n["com_trava_leitura_1"], n["com_trava_leitura_2"]), (2, 1))

    def test_as_leis_da_nossa_lista(self):
        ins = json.loads(at.INSUMOS.read_text(encoding="utf-8"))
        nossas, governo = ins["leis_2026_nossa"]["lista"], ins["leis_2026"]["lista"]
        datas = [l["data"] for l in nossas]
        self.assertEqual(datas, sorted(datas))
        # Só as de 2026 que saíram depois de o Banco Central divulgar o déficit, sem repetir a lista do governo.
        self.assertTrue(all(ins["banco_central"]["divulgado_em"] < d <= ins["leis_2026_nossa"]["ate"] for d in datas))
        self.assertEqual(len({l["norma"] for l in nossas + governo}), len(nossas) + len(governo))
        for l in nossas:
            self.assertIn(l["como"], ("concede", "amplia", "prorroga"))
            # Quem fala da trava traz o trecho da lei que fala.
            self.assertEqual(l["cita_6a"], "art. 6º-A" in l.get("texto", ""), l["norma"])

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
