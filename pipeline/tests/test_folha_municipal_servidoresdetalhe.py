"""Testes do robô da lista de eletivos com página por pessoa (Câmara de Vale do Anari), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_servidoresdetalhe
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import servidoresdetalhe as sd

HOJE = date.today()
B = "https://transparencia.camaravaledoanari.ro.gov.br"
CAM = {"ibge": "1101757", "uf": "RO", "municipio": "Vale do Anari", "orgao": "camara",
       "empresa": "servidores-detalhe", "link": B + sd.LISTA}
ID1, ID2 = "6786788f4723d81ed4408940", "6022beb54723d805e02ca961"


def pessoa(nome, cargo, ident, situacao="Ativo"):
    return (f"<tr><td>{nome}</td><td>{cargo}</td><td>Eletivo</td><td>Câmara Municipal</td><td>01/01/2025</td>"
            f"<td></td><td></td><td>{situacao}</td><td><a href=\"/PortalTransparencia/Servidores/Detalhe/{ident}\">"
            f"Selecionar</a></td></tr>")


LISTA = "<table><tr><th>Nome</th></tr>" + pessoa("ARIZAI", "1º SECRETÁRIO", ID1) + pessoa("JOZIMAR", "VEREADOR", ID2) + "</table>"
DETALHE = ("<table><tr><th>Competência</th><th>Vencimentos</th><th>Descontos</th><th>Liquido</th></tr>"
           f"<tr><td>{HOJE.month:02d}/{HOJE.year}</td><td>R$ 5.500,00</td><td>R$ 761,97</td><td>R$ 4.738,03</td>"
           "<td>Selecionar</td></tr></table>")


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith(sd.LISTA):
            return 200, "text/html", LISTA.encode()
        if "page=" in url:
            return 200, "text/html", b"<table></table>"
        return 200, "text/html", DETALHE.encode()


class TestServidoresDetalhe(unittest.TestCase):
    def test_eleitos(self):
        self.assertEqual([(n, c) for n, c, _ in sd.eleitos(LISTA)], [("ARIZAI", "1º SECRETÁRIO"), ("JOZIMAR", "VEREADOR")])

    def test_meses_da_pessoa(self):
        self.assertEqual(sd.meses_da_pessoa(DETALHE), {(HOJE.year, HOJE.month): ("R$ 5.500,00", "R$ 4.738,03")})

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = sd.coletar(CAM, 1, s)
        self.assertEqual(sorted((x.nome, x.cargo, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("ARIZAI", "VEREADOR (1º SECRETÁRIO)", "vereador", 5500.0, 4738.03),
                          ("JOZIMAR", "VEREADOR", "vereador", 5500.0, 4738.03)])
        self.assertEqual(sum("/Detalhe/" in u for u in s.urls), 2)
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
