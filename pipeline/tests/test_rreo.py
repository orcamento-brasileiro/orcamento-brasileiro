"""O ano em andamento (rreo.py): qual bimestre a publicação mostra."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline import rreo


class BimestreAPublicar(unittest.TestCase):
    def test_em_1_de_dezembro_a_referencia_passa_para_o_quinto_bimestre(self):
        self.assertEqual(rreo.bimestre_de_referencia(date(2026, 11, 30)), (2026, 4))
        self.assertEqual(rreo.bimestre_de_referencia(date(2026, 12, 1)), (2026, 5))

    def test_sem_os_municipios_do_bimestre_novo_fica_o_anterior(self):
        # como estava na publicação de 1/12/2026: 11 estados no bimestre novo, 5.309 entes no anterior
        cache = {(2026, 5): 11, (2026, 4): 5309}
        self.assertEqual(rreo.bimestre_a_publicar((2026, 5), lambda a, b: cache[(a, b)]), (2026, 4))

    def test_com_ao_menos_metade_dos_entes_passa_para_o_novo(self):
        cache = {(2026, 5): 2655, (2026, 4): 5309}
        self.assertEqual(rreo.bimestre_a_publicar((2026, 5), lambda a, b: cache[(a, b)]), (2026, 5))
        cache[(2026, 5)] = 2654
        self.assertEqual(rreo.bimestre_a_publicar((2026, 5), lambda a, b: cache[(a, b)]), (2026, 4))

    def test_sem_cache_do_anterior_vale_a_referencia(self):
        self.assertEqual(rreo.bimestre_a_publicar((2026, 5), lambda a, b: 0), (2026, 5))

    def test_o_anterior_ao_primeiro_bimestre_e_o_sexto_do_ano_passado(self):
        cache = {(2027, 1): 3, (2026, 6): 5000}
        self.assertEqual(rreo.bimestre_a_publicar((2027, 1), lambda a, b: cache[(a, b)]), (2026, 6))


if __name__ == "__main__":
    unittest.main()
