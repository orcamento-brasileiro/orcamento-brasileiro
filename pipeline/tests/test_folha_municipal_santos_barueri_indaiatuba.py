"""Prefeituras de Santos, Barueri e Indaiatuba: olhadas à mão, sem consulta usável (sem rede)."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import barueri, indaiatuba, santos


class TestSemConsulta(unittest.TestCase):
    def test_cada_robo_diz_o_motivo(self):
        for robo, trecho in ((santos, "QlikView"), (barueri, "CPF"), (indaiatuba, "captcha")):
            with self.subTest(robo=robo.__name__):
                with self.assertRaises(SemConsulta) as e:
                    robo.coletar({"uf": "SP", "municipio": "X", "orgao": "prefeitura", "ibge": "1"}, 12)
                self.assertIn(trecho, str(e.exception))
                self.assertEqual(len(robo.EMPRESAS), 1)


if __name__ == "__main__":
    unittest.main()
