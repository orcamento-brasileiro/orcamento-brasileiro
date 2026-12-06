"""Testes do robô da página ASP.NET "Relação de Funcionários" (Prefeitura de Além Paraíba), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_relacaofuncionarios
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import relacaofuncionarios as rf

HOJE = date.today()
LINK = "http://45.65.205.114:82/"
PREF = {"ibge": "3101508", "uf": "MG", "municipio": "Além Paraíba", "orgao": "prefeitura",
        "empresa": "relacao-funcionarios", "link": LINK}
FORM = '<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="v{n}" />'
TABELA = ('<table id="MainContent_gvResultados"><tr><th>Nome Completo</th></tr>'
          '<tr><td>Paulo H. M. Goldstein </td><td>Prefeito </td><td>01/01/2025</td><td>200,00</td><td>AGENTES</td>'
          '<td>Gabinete</td><td>19.850,23</td><td>5.266,43</td><td>14.583,80</td></tr>'
          '<tr><td>Ana C. de Souza</td><td>Assessor</td><td>01/01/2025</td><td>200,00</td><td>AGENTES</td>'
          '<td>Gabinete</td><td>5.000,00</td><td>500,00</td><td>4.500,00</td></tr></table>')


class SessaoFalsa:
    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, **kw):
        self.forms.append(form)
        if form is None:
            return 200, "text/html", FORM.format(n=0).encode()
        corpo = FORM.format(n=len(self.forms))
        if (form["ctl00$MainContent$txtMes"], form["ctl00$MainContent$txtAno"]) == (str(HOJE.month), str(HOJE.year)):
            corpo += TABELA
        return 200, "text/html", corpo.encode()


class TestRelacaoFuncionarios(unittest.TestCase):
    def test_ler(self):
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in rf.ler(TABELA)],
                         [("Paulo H. M. Goldstein", "Prefeito", "19.850,23", "14.583,80"),
                          ("Ana C. de Souza", "Assessor", "5.000,00", "4.500,00")])

    def test_coletar_usa_o_viewstate_anterior(self):
        s = SessaoFalsa()
        linhas, resumo = rf.coletar(PREF, 1, s)
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in linhas], [("Paulo H. M. Goldstein", "prefeito", 19850.23)])
        self.assertEqual(s.forms[1]["__VIEWSTATE"], "v0")
        self.assertEqual(s.forms[1]["ctl00$MainContent$ddlCategoria"], "AGENTES")
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
