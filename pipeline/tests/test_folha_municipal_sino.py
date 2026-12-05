"""Robô do Contas Públicas da Sino Informática, sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sino

ORGAO = {"uf": "SP", "municipio": "São José do Rio Preto", "orgao": "camara", "ibge": "3549805",
         "link": "https://riopreto.sp.leg.br/ContaPublica/Listar/1265"}
TEXTO = """CAMARA MUNICIPAL DE SAO JOSE DO RIO PRETO
CUMPRIMENTO DA LEI MUNICIPAL - TRANSPARENCIA RIO PRETO REF. 10/2026
58XXX FULANO DE TAL AGENTE LEGISLATIVO 01/07/26 ALMOXARIFADO E PATRIMONIO -
6.078,74 0,00 586,00 6.664,74 0,00 255,35 851,02 5.558,37
57XXX ALEXANDRE ALVAREZ LUSTOZA VEREADOR 07/04/25 VEREADORES -
16.500,00 0,00 0,00 16.500,00 0,00 3.379,78 905,41 12.214,81
57XXX LUCIANO JULIAO PRESIDENTE DA CAMARA MUNICIPAL 01/01/25 VEREADORES -
16.500,00 0,00 0,00 16.500,00 0,00 3.357,05 988,07 12.154,88
57XXX MARIA SILVA 1º SECRETARIO 01/01/25 VEREADORES -
16.500,00 0,00 0,00 16.500,00 0,00 3.357,05 988,07 12.100,00
"""
ANO = """<a href="/arquivos/out.pdf">Outubro 2026 - Servidores Efetivos, Vereadores e Comissionados</a>
<a href="/arquivos/out13.pdf">Outubro 2026 - 13º Salário - Vereadores</a>
<a href="/arquivos/estag.pdf">Outubro 2026 - Estagiários</a>
<a href="/arquivos/set.pdf">Setembro 2026 - Servidores Efetivos, Vereadores e Comissionados</a>"""


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas, self.urls = paginas, []

    def texto(self, url):
        self.urls.append(url)
        return self.paginas.get(url, "")

    def pedir(self, url):
        self.urls.append(url)
        return 200, "application/pdf", url.encode()


class TestSino(unittest.TestCase):
    def test_pdf_so_lotacao_vereadores(self):
        self.assertEqual(sino.ler_pdf_texto(TEXTO), [
            {"nome": "ALEXANDRE ALVAREZ LUSTOZA", "cargo": "VEREADOR", "bruto": "16.500,00", "liquido": "12.214,81"},
            {"nome": "LUCIANO JULIAO", "cargo": "PRESIDENTE DA CAMARA MUNICIPAL", "bruto": "16.500,00",
             "liquido": "12.154,88"},
            {"nome": "MARIA SILVA", "cargo": "VEREADOR (1º SECRETARIO)", "bruto": "16.500,00", "liquido": "12.100,00"}])

    def test_pdf_do_mes_sem_13_nem_estagiarios(self):
        arqs = sino.arquivos_do_ano(ANO, "https://riopreto.sp.leg.br/ContaPublica/Visualizar?idtipo=1265&ano=2026")
        self.assertEqual(sino.pdf_do_mes(arqs, 2026, 10), "https://riopreto.sp.leg.br/arquivos/out.pdf")
        self.assertIsNone(sino.pdf_do_mes(arqs, 2026, 8))

    def test_coleta(self):
        s = SessaoFalsa({"https://riopreto.sp.leg.br/ContaPublica/Visualizar?idtipo=1265&ano=2026": ANO})
        orig = sino.ler_pdf
        sino.ler_pdf = lambda corpo: sino.ler_pdf_texto(TEXTO) if corpo.endswith(b"out.pdf") else []
        try:
            linhas, resumo = sino.coletar(ORGAO, 12, s)
        finally:
            sino.ler_pdf = orig
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertEqual(len(linhas), 3)

    def test_franca_aponta_eddydata(self):
        link = "https://franca.sp.leg.br/ContasPublicas/File?tipoId=36&ano=2026"
        s = SessaoFalsa({link: '<a href="https://eddydata.franca.sp.gov.br/010000/transparencia/#/folha-pagamento">x</a>'})
        with self.assertRaisesRegex(SemConsulta, "assinatura"):
            sino.coletar({**ORGAO, "municipio": "Franca", "link": link}, 12, s)


if __name__ == "__main__":
    unittest.main()
