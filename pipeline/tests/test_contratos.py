"""Contratos do PNCP (contratos.py): quais valores ficam fora da soma porque não podem estar certos."""

from __future__ import annotations

import unittest

from orcamento_pipeline import contratos as k

SP = 371.2e9   # gasto do governo de São Paulo no ano


class MotivoFora(unittest.TestCase):
    def test_granadas_de_178_bilhoes_numa_licitacao_de_166_milhoes(self):
        # 46377800000127-2-001153/2026: 5.000 parcelas de R$ 35,7 milhões, uma por granada
        conferido = [178_491_000_000.0, 0.58, 166_210_235.0, True]
        self.assertEqual(k.motivo_fora("x", 178_491_000_000.0, SP, conferido), "licitacao")

    def test_licitacao_de_outra_coisa_so_vale_se_a_diferenca_for_exata(self):
        # 100 ônibus elétricos de BH ligados no portal a uma compra de água mineral de R$ 159,60
        self.assertIsNone(k.motivo_fora("x", 307_680_000.0, 15e9, [307_680_000.0, 1.66, 159.6, False]))
        # centavos digitados como reais: exatamente 1.000 vezes, mesmo sem palavra em comum
        self.assertEqual(k.motivo_fora("x", 6_350_400_000.0, 76e9, [6_350_400_000.0, 1.0, 6_350_400.0, False]), "licitacao")

    def test_licitacao_com_preco_de_uma_unidade_nao_serve_de_regua(self):
        # agente de integração do estado do RJ: a licitação traz R$ 27,17 por estagiário, o contrato soma as bolsas
        self.assertIsNone(k.motivo_fora("x", 127_869_804.0, 98e9, [127_869_804.0, 3.0, 27.17, True]))
        # mas a diferença exata continua valendo: publicidade de R$ 1 bilhão numa licitação de R$ 1,00
        self.assertEqual(k.motivo_fora("x", 1e9, 48.9e9, [1e9, 1.0, 1.0, True]), "licitacao")

    def test_concessao_longa_divide_pelos_anos(self):
        # PPP de 20 anos: a licitação estima um ano, o contrato soma os 20
        self.assertIsNone(k.motivo_fora("x", 1_611_282_070.0, 10.3e9, [1_611_282_070.0, 20.0, 22_120_000.0, True]))

    def test_mais_que_metade_do_gasto_do_ano(self):
        self.assertEqual(k.motivo_fora("x", 200e9, SP, None), "gasto")
        self.assertIsNone(k.motivo_fora("x", 150e9, SP, None))

    def test_conferido_a_mao(self):
        ident = next(iter(k.VALOR_ERRADO))
        self.assertEqual(k.motivo_fora(ident, 17e9, SP, [17e9, 1.0, 17e9, True]), "mao")


class Licitacao(unittest.TestCase):
    def test_soma_dos_itens_e_orcamento_sigiloso(self):
        self.assertEqual(k.valor_licitacao([{"valorTotal": 10.5}, {"valorTotal": 4.5}]), 15.0)
        self.assertIsNone(k.valor_licitacao([{"valorTotal": 10.0}, {"valorTotal": None, "orcamentoSigiloso": True}]))
        self.assertIsNone(k.valor_licitacao([]))

    def test_palavras_em_comum(self):
        self.assertTrue(k.palavras("5000 GRANADAS LACRIMOGÊNEAS") & k.palavras("Granada"))
        self.assertFalse(k.palavras("AQUISICAO DE 100 ONIBUS ELETRICOS.") & k.palavras("AGUA MINERAL NATURAL, SEM GAS"))


if __name__ == "__main__":
    unittest.main()
