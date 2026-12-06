"""Testes do robô dos sites próprios fora do ar, sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_sitefora
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sitefora as sf

ORGAO = {"ibge": "0000000", "uf": "SP", "municipio": "Teste", "orgao": "prefeitura", "empresa": "site-fora-do-ar",
         "link": "https://teste.sp.gov.br/transparencia"}


class SessaoFalsa:
    def __init__(self, st=None):
        self.st = st

    def pedir(self, url, **kw):
        if self.st is None:
            raise TimeoutError("timed out")
        return self.st, "text/html", b""


class TestSiteFora(unittest.TestCase):
    def test_continua_fora(self):
        for s in (SessaoFalsa(), SessaoFalsa(503)):
            with self.assertRaises(ConnectionError) as e:
                sf.coletar(ORGAO, 1, s)
            self.assertIn("teste.sp.gov.br", str(e.exception))

    def test_voltou(self):
        with self.assertRaises(SemConsulta) as e:
            sf.coletar(ORGAO, 1, SessaoFalsa(200))
        self.assertIn("voltou", str(e.exception))


if __name__ == "__main__":
    unittest.main()
