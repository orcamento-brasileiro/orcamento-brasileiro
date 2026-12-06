"""Testes do robô ExternalApps/FolhaPagamentos (sites de Câmara em WordPress), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_externalapps
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import externalapps as e

LINK = "https://www.exemplo.ba.leg.br/wp-includes/ExternalApps/FolhaPagamentos/data.php"


def linha(nome, cargo, ref, bruto, liquido):
    return f"""<tr>
  <td><button class="btn-detalhes">+</button></td><td>{nome}</td><td>{cargo}</td><td>GABINETE</td>
  <td>{ref}</td><td>R$ {bruto}</td><td>R$ 1.000,00</td><td>R$ {liquido}</td>
</tr>
<tr class="detalhes" style="display:none"><td colspan="8">CPF: ***.***.***-**</td></tr>"""


PAG1 = ("<table>" + linha("FULANO DE TAL", "VEREADOR", "Out/2026", "17.350,00", "13.000,00")
        + linha("BELTRANA &amp; CIA", "VEREADORA", "Set/2026", "17.350,00", "13.000,00")
        + '</table><a rel="next" href="?page=2">»</a>')
PAG2 = "<table>" + linha("SICRANO", "VEREADOR", "Out/2026", "17.350,00", "13.100,00") + "</table>"
PRES = "<table>" + linha("CICRANO", "PRESIDENTE DA CÂMARA", "Out/2026", "26.000,00", "19.042,38") + \
       linha("FULANO DE TAL", "VEREADOR", "Out/2026", "17.350,00", "13.000,00") + "</table>"


class Falsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(url.split("?", 1)[1]))
        if q["_f[mes_referencia]"] != "10":
            return "<table></table>"
        if q["_f[funcao]"] == "VEREAD":
            return PAG1 if q["page"] == "1" else PAG2
        return PRES


class TestExternalApps(unittest.TestCase):
    def test_ler_tabela(self):
        r = e.ler_tabela(PAG1)
        self.assertEqual([(x["nome"], x["referencia"], x["bruto"], x["liquido"]) for x in r],
                         [("FULANO DE TAL", "Out/2026", "R$ 17.350,00", "R$ 13.000,00"),
                          ("BELTRANA & CIA", "Set/2026", "R$ 17.350,00", "R$ 13.000,00")])
        self.assertFalse(any("CPF" in str(v) for x in r for v in x.values()))
        self.assertTrue(e.tem_proxima(PAG1))
        self.assertFalse(e.tem_proxima(PAG2))

    def test_endereco(self):
        q = dict(urllib.parse.parse_qsl(e.endereco(LINK + "?x=1", 2026, 3, "VEREAD", 2).split("?", 1)[1]))
        self.assertEqual((q["_f[funcao]"], q["_f[mes_referencia]"], q["_f[ano_referencia]"], q["page"]),
                         ("VEREAD", "3", "2026", "2"))

    def test_coletar(self):
        s = Falsa()
        linhas, resumo = e.coletar({"ibge": "2910800", "uf": "BA", "municipio": "Exemplo", "orgao": "camara",
                                    "link": LINK}, 1, s, hoje=date(2026, 12, 6))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 1))
        # a linha de setembro fica de fora, e a repetida entre as buscas entra uma vez só
        self.assertEqual(sorted((x.nome, x.bruto, x.liquido) for x in linhas),
                         [("CICRANO", 26000.0, 19042.38), ("FULANO DE TAL", 17350.0, 13000.0),
                          ("SICRANO", 17350.0, 13100.0)])
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})

    def test_link_fora_do_padrao(self):
        with self.assertRaises(SemConsulta):
            e.coletar({"uf": "BA", "municipio": "X", "orgao": "camara", "link": "https://x.leg.br/folha"}, 1, Falsa())


if __name__ == "__main__":
    unittest.main()
