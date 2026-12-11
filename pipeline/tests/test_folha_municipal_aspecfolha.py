"""Robô do AspecFolha (Câmara de Vargem Grande/MA), sem rede: links e leitura do PDF."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import aspecfolha as ap

TEXTO = """CLIENTE: CAMARA MUNICIPAL DE VARGEM GRANDE Data/Hora:12/05/2026 15:35:07
SISTEMA: AspecFolha - FOLHA DE PAGAMENTO
RELATÓRIO: RELATÓRIO DE FUNCIONÁRIO PERSONALIZADO Página 1 de 2
Mês/Ano: 01/2026 Tipo de Folha: NORMAL
Cargo 0001 - SALARIO BASE Nome
VEREADOR R$ 8.978,60 ADAILSON SILVA SAMINEZ
VEREADOR R$ 0,00 DOMINGOS DOS SANTOS
SECRETARIA R$ 4.029,35 FRANCISCA KARLA ARAUJO E SILVA
Total de Registros: 41
R$ 187.568,87
"""


class PaginaFalsa:
    def extract_text(self):
        return TEXTO


class PdfFalso:
    pages = [PaginaFalsa()]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestAspecFolha(unittest.TestCase):
    def test_links_por_mes(self):
        html = ('<a href="/docs/contas_publicas/Remuneracao-Nominal-dos-Funcionarios-Maio-2026___2026.pdf?1">'
                "</a>")
        self.assertEqual(ap._links(html, "https://www.vargemgrande.legislativo.website/"),
                         {(2026, 5): "https://www.vargemgrande.legislativo.website/docs/contas_publicas/"
                                     "Remuneracao-Nominal-dos-Funcionarios-Maio-2026___2026.pdf?1"})

    def test_le_so_cargos_de_mandato(self):
        with mock.patch("pdfplumber.open", return_value=PdfFalso()):
            comp, linhas = ap.ler_pdf(b"pdf")
        self.assertEqual(comp, "2026-01")
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"]) for x in linhas],
                         [("ADAILSON SILVA SAMINEZ", "VEREADOR", 8978.6),
                          ("DOMINGOS DOS SANTOS", "VEREADOR", 0.0)])


if __name__ == "__main__":
    unittest.main()
