"""Robô do site da Câmara de Ribeirão Pires (Cargos e Salários, relatório do CECAM em PDF), sem rede."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import camararibeiraopires as rp

BASE = "https://www.camararp.sp.gov.br/imprensa/transparencia/Cargos-e-Salarios"
ORGAO = {"uf": "SP", "municipio": "Ribeirão Pires", "orgao": "camara", "ibge": "3543303", "link": BASE}

LISTA = f"""
<a href="{BASE}/1/0/9621" class="x"><h3>Cargos e Salários - Novembro 2026</h3> <span>01/12/2026 11:59</span></a>
<a href="{BASE}/1/0/9621">Cargos e Salários - Novembro 2026</a>
<a href="{BASE}/1/0/9164">Diário Oficial - Publicação Cargos e Salários Janeiro 2026</a>
<a href="{BASE}/1/0/9146">Publicação Cargos e Salários - Janeiro 2026</a>
<a href="{BASE}/1/0/9594">Cargos e Salários - Outubro de 2026</a>
"""

PDF_NOV = """CAMARA MUNICIPAL DE RIBEIRAO PIRES
Usuário: 155.***.***-03
RELATÓRIO DE TRANSPARÊNCIA - POR SERVIDOR - REF.: 11/2026 - BENEFÍCIOS: Sistema CECAM
FUNCIONÁRIO CARGO FUNÇÃO ADMISSÃO VENCIMENTOS EVENTUAIS BENEFÍCIOS INSS E IR TOTAL LÍQ.
282024 ADDYSON LUZ BORGES GUARDA PATRIMONIAL 05/06/2024 3.747,25 0,00 0,00 442,28 3.304,97
142021 ALEX APARECIDO BORGES MAT VEREADORES 01/01/2021 10.021,17 0,00 0,00 2.459,17 7.562,00
52025 MATHEUS BRIZOTTO LUCIANO VEREADORES 01/01/2025 10.021,17 5.010,58 0,00 2.563,44 12.468,31
23500 JOSE NELSON DA PAIXAO PRESIDENTE 01/01/2017 10.021,17 0,00 0,00 2.083,20 7.937,97
99 FULANO DE TAL PRESIDENTE 01/01/2020 5.000,00 0,00 0,00 500,00 4.500,00
"""
PDF_OUT = PDF_NOV.replace("REF.: 11/2026", "REF.: 10/2026").replace("5.010,58", "0,00").replace("12.468,31", "7.457,73")

ELEITOS = [("PREFEITO", "FULANO PREFEITO"), ("VEREADOR", "ALEX APARECIDO BORGES MATHIAS"),
           ("VEREADOR", "MATHEUS BRIZOTTO LUCIANO"), ("VEREADOR", "JOSÉ NELSON DA PAIXÃO")]


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if url == f"{BASE}/1/0":
            return LISTA
        if url.endswith("/9621"):
            return '<a href="https://www.cloudsoftcam.com.br/SP/RIBEIRAOPIRES/upload/2026/12/nov.xlsx">x</a>' \
                   '<a href="https://www.cloudsoftcam.com.br/SP/RIBEIRAOPIRES/upload/2026/12/nov.pdf">p</a>'
        if url.endswith("/9594"):
            return '<a href="https://www.cloudsoftcam.com.br/SP/RIBEIRAOPIRES/upload/2026/11/out.pdf">p</a>'
        return "<html></html>"

    def pedir(self, url, *a, **kw):
        self.pedidos.append(url)
        return 200, "application/pdf", url.encode()


def pdf_falso(corpo: bytes):
    return rp.ler_pdf_texto(PDF_NOV if corpo.endswith(b"nov.pdf") else PDF_OUT)


class TestCamaraRibeiraoPires(unittest.TestCase):
    def test_itens_so_os_mensais(self):
        self.assertEqual([u.rsplit("/", 1)[1] for u, _ in rp.itens(LISTA)], ["9621", "9594"])

    def test_ler_pdf(self):
        comp, linhas = rp.ler_pdf_texto(PDF_NOV)
        self.assertEqual(comp, "2026-11")
        self.assertEqual([(x["nome"], x["cargo"]) for x in linhas],
                         [("ALEX APARECIDO BORGES MAT", "VEREADORES"), ("MATHEUS BRIZOTTO LUCIANO", "VEREADORES"),
                          ("JOSE NELSON DA PAIXAO", "PRESIDENTE"), ("FULANO DE TAL", "PRESIDENTE")])
        self.assertEqual(linhas[1]["eventuais"], 5010.58)
        self.assertEqual(linhas[1]["liquido"], 12468.31)

    def test_completar_nome_cortado(self):
        v = [n for c, n in ELEITOS if c == "VEREADOR"]
        self.assertEqual(rp.completar("ALEX APARECIDO BORGES MAT", v), ("ALEX APARECIDO BORGES MATHIAS", True))
        self.assertEqual(rp.completar("JOSE NELSON DA PAIXAO", v), ("JOSÉ NELSON DA PAIXÃO", True))
        self.assertEqual(rp.completar("FULANO DE TAL", v), ("FULANO DE TAL", False))

    def test_coleta(self):
        s = SessaoFalsa()
        with mock.patch.object(rp, "ler_pdf", pdf_falso), mock.patch.object(rp, "eleitos_2024", lambda uf, m: ELEITOS):
            linhas, resumo = rp.coletar(ORGAO, 12, s)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        nov = {x.nome: x for x in linhas if x.competencia == "2026-11"}
        self.assertEqual(set(nov), {"ALEX APARECIDO BORGES MATHIAS", "MATHEUS BRIZOTTO LUCIANO",
                                    "JOSÉ NELSON DA PAIXÃO"})   # o presidente que não é eleito fica de fora
        m = nov["MATHEUS BRIZOTTO LUCIANO"]
        self.assertEqual((m.bruto, m.liquido), (10021.17, 7457.73))   # o adiantamento do 13º fica fora
        self.assertIn("5010,58", m.situacao)
        self.assertEqual(nov["JOSÉ NELSON DA PAIXÃO"].cargo, "PRESIDENTE (vereador)")
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertFalse(any("Publica" in u or "/9164" in u for u in s.pedidos))
        self.assertFalse(any(u.endswith(".xlsx") for u in s.pedidos))

    def test_prefeitura_nao_esta_no_site(self):
        with self.assertRaises(SemConsulta):
            rp.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
