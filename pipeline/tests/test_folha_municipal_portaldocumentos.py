"""Robô da folha em documentos PDF do site da Câmara (Santa Luzia/MG), sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portaldocumentos as pd

SITE = "https://www.cmsantaluzia.mg.gov.br"
ORGAO = {"uf": "MG", "municipio": "Santa Luzia", "orgao": "camara", "ibge": "3157807",
         "link": SITE + "/documento?tipo=29"}
TEXTO = """CAMARA MUNICIPAL DE SANTA LUZIA Pag: 1
FOLHA DE PAGAMENTO - 11/2026 01/12/2026 09:52:49
006 - GABINETES / COMISSIONADOS
034 - ANDREI BICALHO
Matrícula C.P.F. Nome do Funcionário/Servidor Cargo/Função Situação Salário
04109 ***.000.000-** FULANA SANTOS CHEFE DE GABINETE Cod.: 2 Ativo 6.150,35
001 - CORPO LEGISLATIVO
002 - PRESIDENTE
03980 ***.000.000-** GLAYSON COELHO VEREADOR Cod.: 7 Ativo 15.327,14
001 - CORPO LEGISLATIVO
001 - VEREADORES
03981 ***.000.000-** ANDRE NUNES VEREADOR Cod.: 7 Ativo 15.327,14
03982 ***.000.000-** ANDREI BICALHO VEREADOR Cod.: 7 Ativo 15.327,14
002 - SECRETARIA
001 - ADMINISTRAÇÃO
04001 ***.000.000-** CICRANO VEREADOR Cod.: 7 Ativo 1.000,00
"""
LISTA = """<a href="https://www.cmsantaluzia.mg.gov.br/documento/ver/1811/detalhes"> 2026 </a>
<a href="https://www.cmsantaluzia.mg.gov.br/documento/ver/1811/detalhes">DETALHES</a>
<a href="https://www.cmsantaluzia.mg.gov.br/documento/ver/1754/detalhes"> 2025 </a>
<a href="https://www.cmsantaluzia.mg.gov.br/documento/ver/998/detalhes">Folha de Pagamento Janeiro a Dezembro</a>"""
ANEXOS = """<a href="/uploads/documento/20261201132235-novembro-comissionados.pdf" target="_blank"> NOVEMBRO COMISSIONADOS </a>
<a href="/uploads/documento/20261201132235-novembro-comissionados.pdf" class="btn">VISUALIZAR</a>
<a href="/uploads/documento/20261201132215-novembro-efetivos.pdf"> NOVEMBRO EFETIVOS </a>
<a href="/uploads/documento/20261201131522-novembro-comissionados.pdf"> NOVEMBRO COMISSIONADOS </a>
<a href="/uploads/documento/20261005115923-setembro-efetivos.pdf"> SETEMBRO COMISSIONADOS </a>"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url):
        self.urls.append(url)
        return {ORGAO["link"]: LISTA, SITE + "/documento/ver/1811/anexos": ANEXOS}.get(url, "")

    def pedir(self, url):
        self.urls.append(url)
        return 200, "application/pdf", url.encode()


class TestPortalDocumentos(unittest.TestCase):
    def test_pdf_so_corpo_legislativo(self):
        comp, linhas = pd.ler_pdf_texto(TEXTO)
        self.assertEqual(comp, (2026, 11))
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in linhas],
                         [("GLAYSON COELHO", "VEREADOR (PRESIDENTE)", "15.327,14", None),
                          ("ANDRE NUNES", "VEREADOR", "15.327,14", None),
                          ("ANDREI BICALHO", "VEREADOR", "15.327,14", None)])
        self.assertFalse(any("***" in str(v) for x in linhas for v in x.values()))

    def test_documentos_e_anexos(self):
        self.assertEqual(pd.documentos_por_ano(LISTA, ORGAO["link"]),
                         {2026: SITE + "/documento/ver/1811/anexos", 2025: SITE + "/documento/ver/1754/anexos"})
        arqs = pd.anexos(ANEXOS, SITE + "/documento/ver/1811/anexos")
        self.assertEqual(len(arqs), 4)
        self.assertEqual(pd.pdfs_do_mes(arqs, 11), [
            SITE + "/uploads/documento/20261201132235-novembro-comissionados.pdf",
            SITE + "/uploads/documento/20261201131522-novembro-comissionados.pdf",
            SITE + "/uploads/documento/20261201132215-novembro-efetivos.pdf"])

    def test_coleta_para_no_primeiro_pdf_com_vereadores(self):
        s = SessaoFalsa()
        orig = pd.ler_pdf
        pd.ler_pdf = lambda corpo: pd.ler_pdf_texto(TEXTO) if b"132235" in corpo else (None, [])
        try:
            linhas, resumo = pd.coletar(ORGAO, 12, s)
        finally:
            pd.ler_pdf = orig
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(len(linhas), 3)
        self.assertNotIn(SITE + "/uploads/documento/20261201131522-novembro-comissionados.pdf", s.urls)

    def test_prefeitura_fora(self):
        with self.assertRaises(SemConsulta):
            pd.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
