"""Testes do robô da Imprensa Oficial Municipal (São Paulo: a consulta é o SCPI da Fiorilli), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_imprensaoficial
"""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import fiorilli, imprensaoficial as io_

PREFEITURA = {"ibge": "3520103", "uf": "SP", "municipio": "Icém", "orgao": "prefeitura",
              "empresa": "outra:imprensaoficialmunicipal.com.br", "link": "https://www.icem.sp.gov.br/transparencia"}
SCPI = "https://transparencia.icem.sp.gov.br:5655/transparencia/?AcessoIndividual=LnkServidores"
PAGINAS = {
    "https://www.icem.sp.gov.br/transparencia": '<a href="/contas">Contas</a><a href="/pessoal">Pessoal</a>',
    "https://www.icem.sp.gov.br/pessoal": '<a href="/pagina/servidores">Servidores</a><a href="https://x.com/pessoal">X</a>',
    "https://www.icem.sp.gov.br/pagina/servidores": f'<iframe src="{SCPI.replace("&", "&amp;")}"></iframe>',
}


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas, self.url_final, self.pedidos = paginas, None, []

    def pedir(self, url, tentativas=3, tempo=60, **kw):
        self.pedidos.append(url)
        self.url_final = url
        if url not in self.paginas:
            raise ConnectionError(f"{url}: timed out")
        return 200, self.paginas[url]


class TestImprensaOficial(unittest.TestCase):
    def test_scpi(self):
        self.assertEqual(io_.scpi("https://a", f'<iframe src="{SCPI}">'), SCPI)
        url = "https://transparencia.santoexpedito.sp.gov.br/transparencia/"
        self.assertEqual(io_.scpi(url, "<a onclick=\"ProcessaDados('LnkServidores')\">"), url)
        self.assertIsNone(io_.scpi(url, "<html>nada</html>"))

    def test_acha_o_iframe_seguindo_as_paginas_de_pessoal(self):
        s = SessaoFalsa(PAGINAS)
        self.assertEqual(io_.achar(PREFEITURA["link"], s), SCPI)
        self.assertNotIn("https://www.icem.sp.gov.br/contas", s.pedidos)
        self.assertNotIn("https://x.com/pessoal", s.pedidos)

    def test_passa_ao_robo_da_fiorilli(self):
        visto = {}

        def robo(orgao, meses):
            visto["link"] = orgao["link"]
            return [Linha(ibge=1, uf="SP", municipio="I", orgao="prefeitura", empresa="fiorilli", mandato="prefeito",
                          nome="N", cargo="PREFEITO", competencia="2026-11", bruto=1.0, liquido=1.0, situacao="",
                          fonte="f", coletado_em="d")], {"consulta": "scpi"}

        with mock.patch.object(fiorilli, "coletar", robo):
            linhas, resumo = io_.coletar(PREFEITURA, 12, SessaoFalsa(PAGINAS))
        self.assertEqual(visto["link"], SCPI)
        self.assertEqual(linhas[0].empresa, "imprensaoficial")
        self.assertTrue(resumo["consulta"].startswith("SCPI da Fiorilli ("))

    def test_portal_fora_do_ar_e_erro(self):
        with self.assertRaises(ConnectionError):
            io_.coletar(PREFEITURA, 12, SessaoFalsa({}))

    def test_sem_scpi(self):
        with self.assertRaises(SemConsulta):
            io_.coletar(PREFEITURA, 12, SessaoFalsa({PREFEITURA["link"]: "<html>nada</html>"}))


if __name__ == "__main__":
    unittest.main()
