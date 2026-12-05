"""Robô do DRH Transparência: o número da unidade a partir do link, sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import drhtransparencia as drh


class SessaoFalsa:
    def __init__(self, pagina=""):
        self.pagina, self.urls = pagina, []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        return self.pagina


class TestUnidade(unittest.TestCase):
    def test_codigo_conhecido_nao_abre_a_pagina(self):
        s = SessaoFalsa()
        # Câmara de Ananindeua: o número só aparece num onclick ("servidores('unidade_15023')")
        self.assertEqual(drh.unidade("http://drhtransparencia.com.br/principal.php?un=09ee0d0176bfd7a94b7cb9a926ab74cc",
                                     s), "15023")
        self.assertEqual(drh.unidade("http://www.drhtransparencia.com.br/principal.php?un=15062", s), "15062")
        self.assertEqual(s.urls, [])

    def test_codigo_desconhecido_sem_numero_na_pagina(self):
        with self.assertRaises(SemConsulta):
            drh.unidade("http://www.drhtransparencia.com.br/principal.php?un=abc", SessaoFalsa("<html></html>"))


if __name__ == "__main__":
    unittest.main()
