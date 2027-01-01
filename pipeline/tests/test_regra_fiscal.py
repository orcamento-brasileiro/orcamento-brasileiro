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

    def test_o_maximo_com_a_divida_subindo_e_o_da_analise_da_emenda(self):
        analise = json.loads((rf.RAIZ / "analises" / "pec-ajuste-fiscal" / "resultados.json").read_text(encoding="utf-8"))
        medida = next(m for m in analise["aprovado"]["medidas"] if m["id"] == "limite")
        freio = self.doc["regra"]["freio"]
        self.assertEqual(f"{freio['teto']}%".replace(".", ","), medida["aprovado"])
        self.assertIn(f"{freio['teto']}%".replace(".", ","), self.doc["historico"][-1]["texto"])
        # O orçamento aprovado: as duas páginas dizem o mesmo crescimento, do mesmo relatório.
        aprovado = analise["orcamento_2027"]
        self.assertEqual(
            (freio["orcamento"]["data"], freio["orcamento"]["crescimento"], freio["orcamento"]["relatorio"]),
            (aprovado["aprovado_em"], aprovado["crescimento_real_pct"], aprovado["relatorio"]),
        )

    def test_o_ano_com_a_divida_subindo_pode_crescer_menos(self):
        # 2027: 70% de 5,36% daria 3,8%; o máximo é 2,5% no projeto e 1,8% com a emenda. Antes de 2027 ela não valia.
        doc = copy.deepcopy(self.doc)
        doc["anos"][-1]["crescimento"] = doc["regra"]["freio"]["teto"]
        self.assertEqual(rf.conferir(doc), [])
        doc["anos"][1]["crescimento"] = doc["regra"]["freio"]["teto"]
        self.assertTrue(any("não sai da receita" in e for e in rf.conferir(doc)))

    def test_a_conferencia_pega_maximo_menor_que_nao_e_menor(self):
        errado = copy.deepcopy(self.doc)
        errado["regra"]["freio"]["teto"] = 2.5
        self.assertTrue(any("dívida subindo" in e for e in rf.conferir(errado)))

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
