"""Testes do robô da folha do portal de Parintins (`themes/conttroller.php`), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_conttroller
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import conttroller as ct

HOJE = date.today()
LINK = "https://transparencia.parintins.am.gov.br/?q=517-lista-8550-folha-de-pagamento"
PREF = {"ibge": "1303403", "uf": "AM", "municipio": "Parintins", "orgao": "prefeitura", "empresa": "conttroller",
        "link": LINK}
PAGINA = ('<select name="funcao" class="form-control"><option value="">Todas</option>'
          '<option value="0083">0083 - * CHEFE DO GAB. DO PREFEITO</option><option value="0135">0135 - * PREFEITO</option>'
          '<option value="2909">2909 - VICE-PREFEITA</option></select><select name="mes"><option value="1">1</option></select>')


def tabela(nome, funcao, bruto, liq):
    return ("<table><tr><th>Matricula</th></tr><tr><td>402069</td><td>" + nome + "</td><td>" + funcao + "</td>"
            "<td>Agente Político</td><td>40 Horas</td><td>GABINETE</td><td>" + bruto + "</td><td>6.957,62</td><td>"
            + liq + f"</td><td>{HOJE.month:02d}/{HOJE.year}</td><td>Detalhes</td></tr></table>")


class SessaoFalsa:
    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, **kw):
        if form is None:
            return 200, "text/html", PAGINA.encode()
        self.forms.append(form)
        if (form["ano"], form["mes"]) != (HOJE.year, HOJE.month):
            return 200, "text/html", b"<table><tr><th>Matricula</th></tr></table>"
        corpo = {"0135": tabela("MATEUS", "* PREFEITO", "26.000,00", "19.042,38"),
                 "2909": tabela("VANESSA", "VICE-PREFEITA", "16.900,00", "12.497,02")}[form["funcao"]]
        return 200, "text/html", corpo.encode()


class TestConttroller(unittest.TestCase):
    def test_funcoes_de_mandato(self):
        self.assertEqual(ct.funcoes(PAGINA), ["0135", "2909"])

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = ct.coletar(PREF, 1, s)
        self.assertEqual(sorted((x.nome, x.cargo, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("MATEUS", "PREFEITO", "prefeito", 26000.0, 19042.38),
                          ("VANESSA", "VICE-PREFEITA", "vice-prefeito", 16900.0, 12497.02)])
        self.assertEqual({f["tipo"] for f in s.forms}, {"M"})
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
