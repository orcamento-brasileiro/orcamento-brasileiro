"""Testes do robô da NetBR Telecom, sem rede: o repasse à Betha e a lista "Gestão Pessoal" só com PDFs.

    uv run -q python -m unittest tests.test_folha_municipal_netbrtelecom
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import netbrtelecom as nb

SEBAS = {"ibge": "3546702", "uf": "SP", "municipio": "Sebastianópolis do Sul", "orgao": "prefeitura",
         "link": "https://pms.netbrtelecom.com.br:6565/", "site": "https://sebastianopolisdosul.sp.gov.br/"}
NOVA = {"ibge": "3532843", "uf": "SP", "municipio": "Nova Castilho", "orgao": "camara",
        "link": "http://pmnc.netbrtelecom.com.br:6780/", "site": ""}
BETHA = "https://transparencia.betha.cloud/#/MtgelueGEnTixTZPFyVOHQ=="
GDP = """<table><tr><td>2026</td><td>1</td><td>Edital de publicação dos subsídios</td><td><a href="/x.pdf">PDF</a></td></tr>
<tr><td>2024</td><td>12</td><td>Lei de subsídios</td><td><a href="/y.pdf">PDF</a></td></tr></table>"""


class Sessao:
    def __init__(self, paginas):
        self.paginas = paginas

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(url)
        return self.paginas[url]


def linha(nome, mandato):
    return Linha(ibge=1, uf="SP", municipio="Sebastianópolis do Sul", orgao="prefeitura", empresa="betha",
                 mandato=mandato, nome=nome, cargo=mandato.upper(), competencia="2026-10", bruto=1.0, liquido=None,
                 situacao="", fonte=BETHA, coletado_em="2026-12-06")


class TesteNetbr(unittest.TestCase):
    def test_arquivos_gdp(self):
        self.assertEqual(nb.arquivos_gdp(GDP), [("2026", "1", "Edital de publicação dos subsídios"),
                                                ("2024", "12", "Lei de subsídios")])

    def test_repassa_betha(self):
        s = Sessao({SEBAS["site"]: '<a href="/transparencia-a-partir-de-2026">Portal da Transparência 2026</a>',
                    "https://sebastianopolisdosul.sp.gov.br/transparencia-a-partir-de-2026":
                        f'<meta http-equiv="refresh" content="0; url={BETHA}">'})
        robos = {"betha": lambda o, m: ([linha("PREF", "prefeito"), linha("VER", "vereador")], {"consulta": "x"})}
        linhas, resumo = nb.coletar(SEBAS, 12, s, robos)
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("PREF", "netbrtelecom")])
        self.assertTrue(resumo["consulta"].startswith("Betha"))

    def test_so_pdfs(self):
        raiz = "http://pmnc.netbrtelecom.com.br:6780"
        s = Sessao({raiz + "/G1?IDMENU=7": '<a href="/G1/GA?idMenu=7&amp;idSubMenu=125&amp;tipo=GDP">Gestão</a>',
                    raiz + "/G1/GA?idMenu=7&idSubMenu=125&tipo=GDP": GDP})
        with self.assertRaisesRegex(SemConsulta, "só publica arquivos em PDF.*2 arquivos de 2026, 2024"):
            nb.coletar(NOVA, 12, s)

    def test_portal_fora_do_ar(self):
        with self.assertRaises(ConnectionError):
            nb.coletar(NOVA, 12, Sessao({}))


if __name__ == "__main__":
    unittest.main()
