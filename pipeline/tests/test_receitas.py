"""Receitas da DCA: a origem do dinheiro em cada formato da tabela.

    uv run -q python -m unittest tests.test_receitas
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.receitas import receita

BRUTA, FUNDEB = "Receitas Brutas Realizadas", "Deduções - FUNDEB"


def linhas(*itens):
    return [{"conta": conta, "coluna": coluna, "valor": valor} for conta, coluna, valor in itens]


NOVA = linhas(
    ("RECEITAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)", BRUTA, 1100.0),
    ("RECEITAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)", FUNDEB, 100.0),
    ("1.7.1.0.00.0.0 - Transferências da União e de suas Entidades", BRUTA, 400.0),
    ("1.7.1.0.00.0.0 - Transferências da União e de suas Entidades", FUNDEB, 60.0),
    ("1.7.2.0.00.0.0 - Transferências dos Estados e do Distrito Federal", BRUTA, 300.0),
    ("1.7.2.0.00.0.0 - Transferências dos Estados e do Distrito Federal", FUNDEB, 40.0),
    ("1.7.5.0.00.0.0 - Transferências de Outras Instituições Públicas", BRUTA, 150.0),
)
ORIGEM = [1000.0, 250.0, 340.0, 260.0, 150.0, 0.0]   # total, própria, União, estado, FUNDEB, empréstimos


class TestOrigem(unittest.TestCase):
    def test_formato_novo(self):
        self.assertEqual(receita(NOVA)[:6], ORIGEM)

    def test_traco_grudado_no_codigo_nao_vira_formato_antigo(self):
        """O caso de Mariana (MG) em 2025: uma conta sem o espaço antes do traço zerava os repasses da cidade."""
        multa = linhas(("1.9.4.4.03.0.0- Multas e Juros de Mora de Amortização de Empréstimos", BRUTA, 5.0))
        self.assertEqual(receita(NOVA + multa)[:6], ORIGEM)
        self.assertEqual(receita(multa + NOVA)[:6], ORIGEM)

    def test_formato_antigo(self):
        antiga = linhas(
            ("Total Receitas", BRUTA, 1000.0),
            ("1.7.2.1.00.00.00 - Transferências da União", BRUTA, 340.0),
            ("1.7.2.2.00.00.00 - Transferências dos Estados", BRUTA, 260.0),
            ("1.7.2.4.00.00.00 - Transferências Multigovernamentais", BRUTA, 150.0),
        )
        self.assertEqual(receita(antiga)[:6], ORIGEM)

    def test_so_o_total(self):
        """Quem não separa a origem fica com os repasses zerados; o site avisa em vez de mostrar a divisão."""
        so_total = linhas(("RECEITAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)", BRUTA, 1000.0),
                          ("1.0.0.0.00.0.0 - Receitas Correntes", BRUTA, 1000.0))
        self.assertEqual(receita(so_total)[:6], [1000.0, 1000.0, 0.0, 0.0, 0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
