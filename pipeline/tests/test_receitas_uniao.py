"""Receitas da União (receitas_uniao.py): na publicação diária, um ano que não baixou não pode sumir do site."""

from __future__ import annotations

import unittest

from orcamento_pipeline import receitas_uniao


def doc(*anos: int) -> dict:
    return {"anos": [{"ano": a, "linhas": []} for a in anos]}


class AnosFaltando(unittest.TestCase):
    def test_todos_os_anos_da_referencia(self):
        self.assertEqual(receitas_uniao.anos_faltando(doc(2014, 2015, 2016), doc(2014, 2015, 2016)), [])

    def test_ano_novo_nao_e_falta(self):
        # virou o ano: o novo aparece e a referência ainda não o tem
        self.assertEqual(receitas_uniao.anos_faltando(doc(2025, 2026, 2027), doc(2025, 2026)), [])

    def test_ano_que_nao_baixou(self):
        self.assertEqual(receitas_uniao.anos_faltando(doc(2014, 2016), doc(2014, 2015, 2016)), [2015])

    def test_referencia_vazia(self):
        self.assertEqual(receitas_uniao.anos_faltando(doc(2014), {}), [])


if __name__ == "__main__":
    unittest.main()
