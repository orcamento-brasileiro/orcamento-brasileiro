"""Testes do robô do analítico da folha (Titanium) no Google Drive (Prefeitura de Seritinga), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_titaniumdrive
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import titaniumdrive as td

HOJE = date.today()
B = "https://www.seritinga.mg.gov.br/index.php/transparencia/departamento-pessoal/"
PREF = {"ibge": "3166600", "uf": "MG", "municipio": "Seritinga", "orgao": "prefeitura", "empresa": "titanium-drive",
        "link": f"{B}{HOJE.year}"}
NOMES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
PAGINA = (f"<a href='https://drive.google.com/file/d/AAA1/view?usp=drive_link' target='blank' >Folha de pagamento "
          f"{NOMES[HOJE.month - 1]}</a>"
          "<a href='https://drive.google.com/file/d/BBB2/view?usp=drive_link' target='blank' >Folha de pagamento 13º</a>")
PDF = """ANALÍTICO DA FOLHA DE PAGAMENTO
FUNCIONÁRIO: 1740 - Eduardo Arantes Carvalho - Prefeito Municipal ( Admissao:01/01/2025 )
126 Subsidio 16.337,00193 INSS na Competencia 988,07Base INSS Ate Limite 8.475,55
TOTAL DE PROV. 16.337,00 TOTAL DE DESC. 11.462,59 A RECEBER 4.874,41
FUNCIONÁRIO: 577 - Edvaldo Pereira - Aux Serv Gerais ( Admissao:01/03/2008 )
TOTAL DE PROV. 2.000,00 TOTAL DE DESC. 200,00 A RECEBER 1.800,00"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if "drive.google.com" in url:
            return 200, "application/pdf", b"%PDF" + PDF.encode()
        if url.endswith(str(HOJE.year)):
            return 200, "text/html", PAGINA.encode()
        return 404, "text/html", b""


class TestTitaniumDrive(unittest.TestCase):
    def test_arquivos(self):
        self.assertEqual(td.arquivos(PAGINA), {HOJE.month: "https://drive.google.com/uc?export=download&id=AAA1"})

    def test_ler(self):
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in td.ler(PDF)],
                         [("Eduardo Arantes Carvalho", "Prefeito Municipal", "16.337,00", "4.874,41"),
                          ("Edvaldo Pereira", "Aux Serv Gerais", "2.000,00", "1.800,00")])

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = td.coletar(PREF, 1, s, ler_pdf=lambda b: b[4:].decode())
        self.assertEqual([(x.nome, x.mandato, x.liquido) for x in linhas],
                         [("Eduardo Arantes Carvalho", "prefeito", 4874.41)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
