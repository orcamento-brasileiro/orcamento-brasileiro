"""Robô do portal que publica a folha em PDF (Prefeitura e Câmara de Barreiras, BA), sem rede."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import mtransparente as mt

HOJE = date(2026, 12, 6)
LINK = "https://exemplo.ba.gov.br/folha-de-pagamento/"
ORGAO = {"uf": "BA", "municipio": "Barreiras", "orgao": "camara", "ibge": "2903201", "link": LINK}
LISTA = """<table>
<tr><td>SETEMBRO - 2026</td><td>Folha Mensal</td><td><a href="/wp/folha_011026100000.pdf">PDF</a></td></tr>
<tr><td>SETEMBRO - 2026</td><td>4-Adiant. 13º</td><td><a href="/wp/adiant_201026100000.pdf">PDF</a></td></tr>
<tr><td>SETEMBRO - 2026</td><td>Folha Mensal (republicada)</td><td><a href="/wp/folha_151026100000.pdf">PDF</a></td></tr>
<tr><td>AGOSTO - 2026</td><td>Folha Mensal</td><td><a href="/wp/folha_010926100000.pdf">PDF</a></td></tr>
<tr><td>AGOSTO - 2026</td><td>Férias</td><td><a href="/wp/ferias_010926100000.pdf">PDF</a></td></tr>
</table>"""
TEXTO_SET = """CÂMARA MUNICIPAL
Tipo de Folha: 2-Folha Complementar
"""
TEXTO_SET_NORMAL = """CÂMARA MUNICIPAL
Tipo de Folha: 1-Normal
0001 ADRIANO EXEMPLO VEREADOR Agente Político 01/01/2025 17.600,00 16.700,38 899,62
0002 JOSE SERVIDOR ASSESSOR Comissionado 01/01/2025 3.000,00 300,00 2.700,00
MARIA DAS GRACAS
DO ESPIRITO SANTO
0003 VEREADOR PRESIDENTE Agente Político 01/01/2025 17.600,00 4.000,00 13.600,00
"""
TEXTO_AGO = """FOLHA......: NORMAL
0001 ADRIANO EXEMPLO VEREADOR Agente Político 01/01/2025 17.600,00 1.000,00 16.600,00
"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        return LISTA

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        return 200, "application/pdf", b"%PDF-" + url.encode()


def texto_pdf(dados):
    url = dados[5:].decode()
    return {"folha_151026100000": TEXTO_SET, "folha_011026100000": TEXTO_SET_NORMAL,
            "folha_010926100000": TEXTO_AGO}[url.rsplit("/", 1)[1][:-4]]


class TestMTransparente(unittest.TestCase):
    def test_arquivos_sem_13_e_ferias_mais_novo_primeiro(self):
        a = mt.arquivos(LISTA, LINK)
        self.assertEqual(a[(2026, 9)], ["https://exemplo.ba.gov.br/wp/folha_151026100000.pdf",
                                        "https://exemplo.ba.gov.br/wp/folha_011026100000.pdf"])
        self.assertEqual(a[(2026, 8)], ["https://exemplo.ba.gov.br/wp/folha_010926100000.pdf"])

    def test_folha_normal(self):
        self.assertTrue(mt.folha_normal(TEXTO_AGO))
        self.assertTrue(mt.folha_normal("Tipo de Folha: 0-TODOS"))
        self.assertFalse(mt.folha_normal(TEXTO_SET))
        self.assertTrue(mt.folha_normal("sem cabeçalho"))

    def test_ler_junta_nome_quebrado(self):
        self.assertEqual(mt.ler(TEXTO_SET_NORMAL), [
            {"nome": "ADRIANO EXEMPLO", "cargo": "VEREADOR", "bruto": "17.600,00", "liquido": "899,62"},
            {"nome": "MARIA DAS GRACAS DO ESPIRITO SANTO", "cargo": "VEREADOR PRESIDENTE", "bruto": "17.600,00",
             "liquido": "13.600,00"}])

    def test_coleta_pula_o_pdf_que_nao_e_a_folha_normal(self):
        s = SessaoFalsa()
        with mock.patch.object(mt, "texto_pdf", side_effect=texto_pdf):
            linhas, resumo = mt.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-09", "ADRIANO EXEMPLO", 17600.0, 899.62),
                          ("2026-09", "MARIA DAS GRACAS DO ESPIRITO SANTO", 17600.0, 13600.0),
                          ("2026-08", "ADRIANO EXEMPLO", 17600.0, 16600.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-09", 2))

    def test_lista_vazia(self):
        s = SessaoFalsa()
        s.texto = lambda url, form=None, **kw: "<table></table>"
        with self.assertRaises(SemConsulta):
            mt.coletar(ORGAO, 12, s, hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
