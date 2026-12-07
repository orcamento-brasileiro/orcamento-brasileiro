"""Testes do robô da Full Services (Paraíba: o site leva à Elmar ou à Publicsoft), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_fullservices
"""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import elmar, fullservices, publicsoft

CAMARA = {"ibge": "2506509", "uf": "PB", "municipio": "Gurinhém", "orgao": "camara",
          "empresa": "outra:full.services", "link": "https://www.cmgurinhem.pb.gov.br/transparencia/",
          "site": "https://www.cmgurinhem.pb.gov.br/"}
PREFEITURA = {**CAMARA, "orgao": "prefeitura", "link": "https://gurinhem.pb.gov.br/portal-da-transparencia/",
              "site": "https://gurinhem.pb.gov.br/"}
ELMAR = '<a href="https://transparencia.elmartecnologia.com.br/Contab?e=201083&amp;Tab=1">Despesas</a>'
PUBLICSOFT = ('<a href="https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/'
              'views/views_control/index.php?cod=123/folha-pagamento">Folha</a>')


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas = paginas

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        if url not in self.paginas:
            raise ConnectionError(f"{url}: timed out")
        return 200, "text/html", self.paginas[url].encode()


def robo_falso(visto):
    def robo(orgao, meses):
        visto["link"] = orgao["link"]
        return [Linha(ibge=1, uf="PB", municipio="G", orgao=orgao["orgao"], empresa="elmar", mandato=m, nome="N",
                      cargo=m.upper(), competencia="2020-12", bruto=1.0, liquido=1.0, situacao="", fonte="f",
                      coletado_em="d") for m in ("vereador", "prefeito")], {"consulta": "elmar"}
    return robo


class TestFullServices(unittest.TestCase):
    def test_destino(self):
        link, robo, nome = fullservices.destino(ELMAR)
        self.assertEqual((link, robo, nome), (elmar.PORTAL.format(ctx="201083"), elmar.coletar, "Elmar"))
        self.assertEqual(fullservices.destino(PUBLICSOFT + ELMAR)[1:], (publicsoft.coletar, "Publicsoft"))
        self.assertIsNone(fullservices.destino("<html>nada</html>"))

    def test_passa_a_elmar(self):
        visto = {}
        s = SessaoFalsa({PREFEITURA["link"]: ELMAR, PREFEITURA["site"]: ""})
        with mock.patch.object(elmar, "coletar", robo_falso(visto)):
            linhas, resumo = fullservices.coletar(PREFEITURA, 12, s, vizinhos=False)
        self.assertEqual(visto["link"], elmar.PORTAL.format(ctx="201083"))
        self.assertEqual([(x.mandato, x.empresa) for x in linhas], [("prefeito", "fullservices")])
        self.assertTrue(resumo["consulta"].startswith("Elmar ("))

    def test_camara_usa_o_codigo_do_site_da_prefeitura(self):
        visto = {}
        s = SessaoFalsa({CAMARA["link"]: "<html>sem link</html>", PREFEITURA["link"]: ELMAR})
        with mock.patch.object(elmar, "coletar", robo_falso(visto)), \
                mock.patch.object(fullservices, "vizinho", lambda o: PREFEITURA):
            linhas, resumo = fullservices.coletar(CAMARA, 12, s)
        self.assertEqual(visto["link"], elmar.PORTAL.format(ctx="201083"))   # o robô da Elmar troca o 1º dígito
        self.assertEqual([x.mandato for x in linhas], ["vereador"])
        self.assertIn("o do(a) prefeitura leva ao Elmar", resumo["consulta"])

    def test_sem_destino(self):
        with self.assertRaises(SemConsulta):
            fullservices.coletar(CAMARA, 12, SessaoFalsa({}), vizinhos=False)


if __name__ == "__main__":
    unittest.main()
