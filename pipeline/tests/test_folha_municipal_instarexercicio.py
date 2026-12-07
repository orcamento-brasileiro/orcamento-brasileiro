"""Testes do robô dos PDFs mensais nas páginas de exercício (Prefeitura de Penápolis), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_instarexercicio
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import instarexercicio as ie

HOJE = date.today()
MESES = ["janeiro", "_fevereiro", "marCo", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
B = "https://www.penapolis.sp.gov.br"
LINK = f"{B}/portal/transparencia/503/exercicio-{HOJE.year}/"
PREF = {"ibge": "3537305", "uf": "SP", "municipio": "Penápolis", "orgao": "prefeitura", "empresa": "instar-exercicio",
        "link": LINK}
PDF = """REMUNERAÇÃO DOS SERVIDORES - SETEMBRO/2026
CARLOS HENRIQUE ROSSI CATALANI PREFEITO 20.947,57 20.947,57 0,00 0,00 5.568,20 0,00 15.379,37
DANIEL BARBOSA RODRIGUEIRO CHEFE DE GABINETE DO PREFEITO MUNICIPAL 9.400,00 9.400,00 0,00 0,00 2.392,62 0,00 7.007,38
RUBENS DE MEDICI ITO BERTOLINI VICE-PREFEITO 9.435,82 9.435,82 0,00 0,00 2.402,47 0,00 7.033,35"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url == LINK:
            arq = f"transparencia_{MESES[HOJE.month - 1]}_{HOJE.year}_22013025.pdf"
            return 200, "text/html", (f'<a href="/portal/transparencia/479/exercicio-{HOJE.year - 1}/">'
                                      f'<a href="{B}/arquivos/{arq}">').encode()
        if "/exercicio-" in url:
            return 200, "text/html", b"<html></html>"
        return 200, "application/pdf", PDF.encode()


class TestInstarExercicio(unittest.TestCase):
    def test_ler_so_mandatos(self):
        r = [x for x in ie.ler(PDF) if x["nome"]]
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("CARLOS HENRIQUE ROSSI CATALANI", "PREFEITO", "20.947,57", "15.379,37"),
                          ("RUBENS DE MEDICI ITO BERTOLINI", "VICE-PREFEITO", "9.435,82", "7.033,35")])
        self.assertEqual(len(ie.ler(PDF)), 3)

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = ie.coletar(PREF, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas),
                         [("CARLOS HENRIQUE ROSSI CATALANI", "prefeito"), ("RUBENS DE MEDICI ITO BERTOLINI", "vice-prefeito")])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
