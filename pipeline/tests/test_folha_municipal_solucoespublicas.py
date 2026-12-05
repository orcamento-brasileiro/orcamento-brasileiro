"""Robô dos sites de Câmara da Soluções Públicas (Câmara de São José de Ribamar), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import solucoespublicas as sp

ORGAO = {"uf": "MA", "municipio": "São José de Ribamar", "orgao": "camara", "ibge": "2111201",
         "link": "https://www.cmsaojosederibamar.ma.gov.br/transparencia/folha-anterior-a-2023"}


def reg(nome, cargo, bruto, liq, tipo="Folha Mensal (Normal)"):
    return {"nome": nome, "cargo": cargo, "cpf": "***.212.393-**", "matricula": "1", "tipoFolhaNome": tipo,
            "valorBruto": bruto, "valorLiquido": liq}


class SessaoFalsa:
    def __init__(self, status=200):
        self.status, self.urls = status, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        if self.status != 200:
            return self.status, "", b""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        d = {("11", "2026"): [reg("FRANCIMAR LIMA SILVA JACINTHO", "PRESIDENTE DA CAMARA", 16000, "10587.18"),
                              reg("FRANCIMAR LIMA SILVA JACINTHO", "DIRETOR DE RECURSOS HUMANOS", 0, "0.00"),
                              reg("ALANA CARDOSO LIMA", "VEREADOR", 16000, "7095.61"),
                              reg("ALANA CARDOSO LIMA", "VEREADOR", 16000, "16000.00", "Fechamento 13º"),
                              reg("FULANO", "DIRETOR DE GABINETE DE VEREADOR", 9000, "6717.38")],
             ("10", "2026"): [reg("ALANA CARDOSO LIMA", "VEREADOR", 16000, "7095.61")]}.get((q["mes"], q["ano"]), [])
        return 200, "application/json", json.dumps({"data": d}).encode()


class TestSolucoesPublicas(unittest.TestCase):
    def test_so_vereadores_da_folha_mensal(self):
        s = SessaoFalsa()
        linhas, resumo = sp.coletar(ORGAO, 2, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "FRANCIMAR LIMA SILVA JACINTHO", "PRESIDENTE DA CAMARA", 16000.0, 10587.18),
                          ("2026-11", "ALANA CARDOSO LIMA", "VEREADOR", 16000.0, 7095.61),
                          ("2026-10", "ALANA CARDOSO LIMA", "VEREADOR", 16000.0, 7095.61)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # o mês vai com dois dígitos, na raiz do site do link
        self.assertTrue(s.urls[0].startswith("https://www.cmsaojosederibamar.ma.gov.br/tce-ma-api-folha?mes=12"))
        self.assertTrue(any("mes=10&ano=2026" in u for u in s.urls))

    def test_site_sem_a_folha(self):
        with self.assertRaises(SemConsulta):
            sp.coletar(ORGAO, 2, SessaoFalsa(404), hoje=date(2026, 12, 5))


if __name__ == "__main__":
    unittest.main()
