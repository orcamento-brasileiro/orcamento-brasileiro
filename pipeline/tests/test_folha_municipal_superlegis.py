"""Testes do robô da folha sintética nos sites de Câmara da Superlegis (Câmara de Tarumirim), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_superlegis
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import superlegis as sl

HOJE = date.today()
B = "https://cmtarumirim.mg.gov.br"
CAM = {"ibge": "3168408", "uf": "MG", "municipio": "Tarumirim", "orgao": "camara", "empresa": "superlegis",
       "link": B + "/tce/folha-pagamento"}
LISTA = (f'<span class="status-badge status-badge--info">{HOJE.month:02d}/{HOJE.year}</span> <h3> <a href="{B}/media/'
         'camaras/5/transparencia/69/abc.pdf" target="_blank">Folha de Pagamento Sintético</a> </h3>')
PDF = """MATRÍCULA NOME SERVIDOR FUNÇÃO GRUPO/NÍVEL/PADRÃO CONTA CORRENTE PROVENTOS DESCONTOS TOTAL LÍQUIDO
105 ANDRE LUIS DIRETOR EXECUTIVO PARLAMENTAR 1/4/1 22389 - 1 8.400.00 2.057.82 6.342.18
119 ALEXANDRE DE OLIVEIRA RAMOS VEREADOR 2/1/1 26443 - 1 8.000.00 5.263.37 2.736.63
123 JOSE PEDRO CLEMENTINO SOARES PRESIDENTE DA CAMARA 2/1/1 26576 - 4 8.000.00 1.855.08 6.144.92
119 ALEXANDRE DE OLIVEIRA RAMOS VEREADOR 2/1/1 26443 - 1 8.000.00 5.263.37 2.736.63"""


class SessaoFalsa:
    def pedir(self, url, **kw):
        if url.endswith(".pdf"):
            return 200, "application/pdf", PDF.encode()
        return 200, "text/html", LISTA.encode()


class TestSuperlegis(unittest.TestCase):
    def test_ler_sem_conta_e_sem_repeticao(self):
        r = [x for x in sl.ler(PDF) if x["nome"]]
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("ALEXANDRE DE OLIVEIRA RAMOS", "VEREADOR", "8000.00", "2736.63"),
                          ("JOSE PEDRO CLEMENTINO SOARES", "PRESIDENTE DA CAMARA", "8000.00", "6144.92")])
        self.assertNotIn("26443", repr(sl.ler(PDF)))

    def test_coletar(self):
        linhas, resumo = sl.coletar(CAM, 1, SessaoFalsa(), ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas),
                         [("ALEXANDRE DE OLIVEIRA RAMOS", "vereador"), ("JOSE PEDRO CLEMENTINO SOARES", "vereador")])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
