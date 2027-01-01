"""Testes do ônibus anotado noutra área (onibus_area.py), sem rede.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import unittest

from orcamento_pipeline import onibus_area as m


def linha(valor, funcao="4", sub="453", nd="33903999", conta="622130400", nat="C"):
    return {"conta_contabil": conta, "valor": valor, "natureza_conta": nat, "funcao": funcao, "subfuncao": sub,
            "natureza_despesa": nd}


class Compactar(unittest.TestCase):
    def test_empenhado_por_area(self):
        out = m.compactar([
            linha(100.0), linha(20.0, conta="622130100"), linha(5.0, nat="D"),          # estorno
            linha(50.0, sub="122"), linha(30.0, funcao="26"),
            linha(900.0, nd="33913900"),                                                 # intraorçamentária: fora
            linha(900.0, conta="622110000"), linha(900.0, conta="631400000"),            # não é empenho do ano
        ])
        self.assertEqual(out, {"f": {"04": 165.0, "26": 30.0}, "b": {"04": 115.0, "26": 30.0}})


class Consultar(unittest.TestCase):
    cidade = {"total": [1000, 900], "s": {"04.122": 100, "04.FU": 6, "26.FU": 300}}

    def test_pelo_liquidado(self):
        self.assertTrue(m.precisa_consultar(self.cidade, [["04", "453", "39039", 1.0]]))
        self.assertFalse(m.precisa_consultar(self.cidade, [["26", "453", "39039", 1.0], ["04", "122", "39039", 1.0]]))
        self.assertFalse(m.precisa_consultar(self.cidade, [["04", "453", "39139", 1.0]]))

    def test_sem_a_matriz_de_encerramento(self):
        self.assertTrue(m.precisa_consultar(self.cidade, []))
        self.assertTrue(m.precisa_consultar(self.cidade, None))
        # As "demais subfunções" do Transporte não contam: ali o ônibus está no lugar de sempre.
        self.assertFalse(m.precisa_consultar({**self.cidade, "s": {"04.FU": 4, "26.FU": 300}}, None))


class Resumir(unittest.TestCase):
    cidade = {"total": [1000, 900], "f": {"04": [140, 130], "08": [60, 50], "26": [40, 40]}}

    def test_so_outra_area_que_bate_com_a_dca(self):
        msc = {"f": {"04": 141.0, "08": 30.0, "26": 40.0}, "b": {"04": 43.4, "08": 20.0, "26": 40.0}}
        self.assertEqual(m.resumir(self.cidade, msc), {"04": 43})    # na 08 a MSC não bate; a 26 é o lugar de sempre

    def test_pouco_dinheiro_fica_fora(self):
        self.assertEqual(m.resumir(self.cidade, {"f": {"04": 140.0}, "b": {"04": 0.9}}), {})


if __name__ == "__main__":
    unittest.main()
