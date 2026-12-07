"""Testes do robô da folha em PDF listada em tabela do WordPress (Câmaras de Caroebe e Normandia), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_jetfolhapdf
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import jetfolhapdf as jf

HOJE = date.today()
B = "https://transparencia.camaranormandia.rr.gov.br"
CAM = {"ibge": "1400407", "uf": "RR", "municipio": "Normandia", "orgao": "camara", "empresa": "jet-folha-pdf",
       "link": B + "/servidores-2/"}
NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
             "Novembro", "Dezembro"]


def linha(ano, mes, desc, pdf):
    return (f'<tr class="jet-dynamic-table__row" data-item-object="1"><td class="jet-dynamic-table__col '
            f'jet-dynamic-table__col--ano" style="">{ano}</td><td class="jet-dynamic-table__col jet-dynamic-table__col--ms"'
            f' style="">{mes}</td><td class="jet-dynamic-table__col jet-dynamic-table__col--descrio" style="">{desc}</td>'
            f'<td class="jet-dynamic-table__col jet-dynamic-table__col--arquivo" style=""><a href="{B}/{pdf}">PDF</a></td></tr>')


PAGINA = (linha(HOJE.year, NOMES_MES[HOJE.month - 1], "CÂMARA MUNICIPAL", "mensal.pdf")
          + linha(HOJE.year, NOMES_MES[HOJE.month - 1], "CÂMARA MUNICIPAL - 13º", "decimo.pdf"))
PDF = """Matrícula Nome do Trabalhador Admissão Cargo
194-1 ALDENES PINHEIRO MARTINS 01/01/2025 0001 - VEREADOR
P 001 SALARIO BASE 30.00D 5.250,00 D 919 PREVIDENCIA - INSS 10.22 536,50
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 5.250,00 5.250,00 5.250,00 644,37 4.605,63
Matrícula Nome do Trabalhador Admissão Cargo
114-2 EDUARDO VICTOR DE LIMA ROSAS 01/01/2025 0031 - PRESIDENTE DA CAMARA
Camara Municipal de Normandia Mês/Ano
Página 2 de 5
P 001 SALARIO BASE 30.00D 6.000,00
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 6.000,00 6.000,00 6.000,00 1.000,00 5.000,00
Matrícula Nome do Trabalhador Admissão Cargo
222-1 ANA PAULA 01/04/2025 0012 - ASSISTENTE ADMINISTRATIVO
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 2.000,00 2.000,00 2.000,00 100,00 1.900,00"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith(".pdf"):
            return 200, "application/pdf", PDF.encode()
        return 200, "text/html", PAGINA.encode()


class TestJetFolhaPdf(unittest.TestCase):
    def test_arquivos_sem_13(self):
        self.assertEqual(jf.arquivos(PAGINA), {(HOJE.year, HOJE.month): [f"{B}/mensal.pdf"]})

    def test_ler(self):
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in jf.ler(PDF)],
                         [("ALDENES PINHEIRO MARTINS", "VEREADOR", "5.250,00", "4.605,63"),
                          ("EDUARDO VICTOR DE LIMA ROSAS", "PRESIDENTE DA CAMARA", "6.000,00", "5.000,00"),
                          ("ANA PAULA", "ASSISTENTE ADMINISTRATIVO", "2.000,00", "1.900,00")])

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = jf.coletar(CAM, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted(x.nome for x in linhas), ["ALDENES PINHEIRO MARTINS", "EDUARDO VICTOR DE LIMA ROSAS"])
        self.assertNotIn(f"{B}/decimo.pdf", s.urls)
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
