"""Testes do robô da folha analítica listada nas categorias do site (Câmara de São Luiz/RR), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_categoriafolha
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import categoriafolha as cf

HOJE = date.today()
B = "https://camara.saoluiz.rr.gov.br"
CAM = {"ibge": "1400605", "uf": "RR", "municipio": "São Luiz", "orgao": "camara", "empresa": "categoria-folha",
       "link": B + "/categoria/9?sub=52"}
NOMES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def linha(titulo, pdf):
    return (f'<tr class="x"> <td class="a">{HOJE.year}</td> <td class="a">{NOMES[HOJE.month - 1]}</td> <td>{titulo}</td>'
            f'<td>RH</td><td>01/01/2026</td><td><iframe src="{B}/storage/uploads/{pdf}.pdf"></iframe>'
            f'<a href="{B}/storage/uploads/{pdf}.pdf" download> Baixar </a></td> </tr>')


PAGINA = linha("Folha Analitica 13º Salario", "decimo") + linha("FOLHA ANALÍTICA - MÊS", "mensal") \
    + linha("FOLHA COMPLEMENTAR", "compl")
PDF = """Matrícula Nome do Trabalhador Admissão Cargo
70-1 BENILSON FREITAS MOREIRA 01/01/2013 0001 - VEREADOR
P 001 SALARIO BASE 1.00D 4.850,00 D 919 PREVIDENCIA - INSS 10.07 488,58
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 4.850,00 4.850,00 4.850,00 1.988,50 2.861,50"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith(".pdf"):
            return 200, "application/pdf", PDF.encode()
        return 200, "text/html", PAGINA.encode()


class TestCategoriaFolha(unittest.TestCase):
    def test_itens_so_a_folha_mensal(self):
        self.assertEqual(cf.itens(PAGINA), {(HOJE.year, HOJE.month): f"{B}/storage/uploads/mensal.pdf"})

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = cf.coletar(CAM, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("BENILSON FREITAS MOREIRA", "vereador", 4850.0, 2861.5)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
