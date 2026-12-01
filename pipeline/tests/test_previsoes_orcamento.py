"""As previsões do orçamento (previsoes_orcamento.py): a leitura das séries do Banco Central e as contas do arquivo."""

from __future__ import annotations

import copy
import json
import unittest

from orcamento_pipeline import previsoes_orcamento as po


class Realizado(unittest.TestCase):
    def test_o_crescimento_vem_um_ponto_por_ano(self):
        pontos = [{"data": "01/01/2024", "valor": "3.42"}, {"data": "01/01/2025", "valor": "2.29"}]
        self.assertEqual(po.pib_por_ano(pontos), {2024: 3.42, 2025: 2.29})

    def test_a_inflacao_do_ano_e_a_de_dezembro(self):
        pontos = [{"data": "01/11/2025", "valor": "4.46"}, {"data": "01/12/2025", "valor": "4.26"},
                  {"data": "01/10/2026", "valor": "4.63"}]
        self.assertEqual(po.ipca_por_ano(pontos), {2025: 4.26})


class Referencia(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(po.REFERENCIA.read_text(encoding="utf-8"))

    def test_o_arquivo_de_referencia_fecha(self):
        self.assertEqual(po.conferir(self.doc), [])

    def test_o_manual_guardado_e_o_que_esta_no_arquivo(self):
        manual = json.loads(po.MANUAL.read_text(encoding="utf-8"))
        for bloco in manual:
            self.assertEqual(self.doc[bloco], manual[bloco], bloco)

    def test_a_comparacao_so_traz_ano_fechado(self):
        linhas = po.comparar(self.doc)
        self.assertEqual(linhas[0]["ano"], self.doc["historico"][0][0])
        self.assertEqual(linhas[-1]["ano"], self.doc["realizado"]["anos"][-1])
        self.assertNotIn(self.doc["aposta"]["ano"], [l["ano"] for l in linhas])

    def test_2020_cresceu_menos_e_2021_teve_mais_inflacao_que_o_previsto(self):
        por_ano = {l["ano"]: l for l in po.comparar(self.doc)}
        self.assertLess(por_ano[2020]["pib"], por_ano[2020]["pib_previsto"])
        self.assertGreater(por_ano[2021]["ipca"], por_ano[2021]["ipca_previsto"])

    def test_conta_os_anos_abaixo_do_previsto(self):
        doc = copy.deepcopy(self.doc)
        doc["historico"] = [[2023, 2.5, 4.5], [2024, 2.3, 3.3], [2025, 2.6, 3.3]]
        doc["realizado"] = {"anos": [2023, 2024, 2025], "pib": [3.2, 3.4, 2.3], "ipca": [4.6, 4.8, 3.0]}
        self.assertEqual(po.abaixo_do_previsto(doc, "pib"), 1)
        self.assertEqual(po.abaixo_do_previsto(doc, "ipca"), 1)

    def test_a_arrecadacao_de_2025_ficou_abaixo_da_prevista(self):
        r = self.doc["receita"]
        self.assertEqual(r["ano"], 2025)
        self.assertAlmostEqual(r["total"][1] - r["total"][0], -50.909, places=3)

    def test_a_conferencia_pega_soma_que_nao_fecha(self):
        doc = copy.deepcopy(self.doc)
        doc["receita"]["linhas"][0][1] += 1
        doc["sensibilidade"]["pib"] += 1
        doc["congresso"]["emendas"]["comissao"] += 1
        erros = po.conferir(doc)
        self.assertEqual(len(erros), 3)
        self.assertIn("receita prevista", erros[0])
        self.assertIn("sensibilidade", erros[1])
        self.assertIn("emendas", erros[2])

    def test_a_conferencia_pega_ano_fora_de_ordem_e_previsao_divergente(self):
        doc = copy.deepcopy(self.doc)
        doc["historico"][1][0] += 5
        self.assertTrue(any("sequência" in e for e in po.conferir(doc)))
        doc = copy.deepcopy(self.doc)
        doc["corrente"]["projeto"]["pib"] += 0.5
        self.assertTrue(any("difere" in e for e in po.conferir(doc)))


if __name__ == "__main__":
    unittest.main()
