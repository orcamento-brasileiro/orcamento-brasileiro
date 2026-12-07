"""Robô da Plenarium Digital (Câmaras do Amazonas), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_plenarium
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import plenarium as pl

HOJE = date(2026, 12, 6)
CAM = {"uf": "AM", "municipio": "Anamã", "orgao": "camara", "ibge": "1300086",
       "link": "https://cmanama.am.gov.br/servidores-remuneracao"}


def linha(nome, cargo, comp, base, vant, desc, liq):
    return {"competencia": comp, "matricula": "000097", "nome": nome, "cargo": cargo, "lotacao": "CÂMARA MUNICIPAL",
            "tipoFolha": "Normal", "remuneracaoBase": base, "vantagens": vant, "descontos": desc, "liquido": liq}


class Sessao:
    def __init__(self, competencias=("Maio/2026", "Abril/2026")):
        self.competencias, self.urls = list(competencias), []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        if u.path.endswith("/camaras/publica-por-dominio/cmanama.am.gov.br"):
            return 200, "application/json", json.dumps({"slug": "camara-municipal-de-anama",
                                                        "nome": "Câmara Municipal de Anamã"}).encode()
        if "/camaras/publica-por-dominio/" in u.path:
            return 404, "application/json", b'{"erro": "not found"}'
        q = dict(urllib.parse.parse_qsl(u.query))
        regs = []
        if q.get("competencia") == "Maio/2026":
            regs = [linha("BENEDITO", "VEREADOR (A)", "Maio/2026", "6.238,19", "", "2.966,84", "3.271,35"),
                    linha("ANA", "VEREADOR PRESIDENTE", "Maio/2026", "6.238,19", "1.000,00", "1.000,00", "6.238,19"),
                    linha("CAIO", "ASSESSOR", "Maio/2026", "2.000,00", "", "100,00", "1.900,00")]
        corpo = {"servidores": regs, "total": len(regs), "pagina": 1, "totalPaginas": 1,
                 "competencias": self.competencias, "tiposFolha": ["Normal"]}
        return 200, "application/json", json.dumps(corpo).encode()


class Plenarium(unittest.TestCase):
    def test_competencia(self):
        self.assertEqual(pl.competencia("Março/2026"), (2026, 3))
        self.assertEqual(pl.competencia("07/2026"), (2026, 7))
        self.assertIsNone(pl.competencia("13º/2026"))

    def test_bruto_e_base_mais_vantagens(self):
        self.assertEqual(pl.bruto(linha("A", "B", "07/2026", "2.436,98", "609,25", "1.046,86", "1.999,37")), 3046.23)
        self.assertEqual(pl.bruto(linha("A", "B", "07/2026", "6.238,19", "", "1", "1")), 6238.19)

    def test_camara(self):
        s = Sessao()
        linhas, resumo = pl.coletar(CAM, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-05", "vereador", "BENEDITO", 6238.19, 3271.35),
                          ("2026-05", "vereador", "ANA", 7238.19, 6238.19)])
        self.assertEqual(resumo["ultimo_mes"], "2026-05")
        self.assertFalse(any("Authorization" in u for u in s.urls))

    def test_sem_folha_publicada(self):
        with self.assertRaisesRegex(SemConsulta, "não publicou"):
            pl.coletar(CAM, 12, Sessao(competencias=()), hoje=HOJE)

    def test_outro_dominio(self):
        with self.assertRaisesRegex(SemConsulta, "não tem Câmara"):
            pl.coletar({**CAM, "link": "https://cmoutra.am.gov.br/servidores-remuneracao"}, 12, Sessao(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
