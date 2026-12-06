"""Testes do robô da Marka System, sem rede: os meses da lista e o CSV (a coluna do CPF não é lida).

    uv run -q python -m unittest tests.test_folha_municipal_markasystem
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import markasystem as mk

CAMARA = {"ibge": "2706901", "uf": "AL", "municipio": "Pilar", "orgao": "camara",
          "link": "https://www.markasystem.com.br/transparencia/cmpilar/folha.aspx?x=1"}
PAGINA = """<form><input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="vs" />
<input type="hidden" name="__EVENTVALIDATION" value="ev" />
<table id="Content_cbMes_DDD_L"><td>AGOSTO/2026</td><td>JULHO/2026</td><td>MARÇO/2026</td></table>
<input type="submit" name="ctl00$Content$btnCSV" value="CSV" /></form>"""
CSV = ("Secretaria;Servidor;CPF;Cargo;Admissão;Remuneração\r\n"
       "CAMARA;JOSÉ DA SILVA;***.111.222-**;VEREADOR;01/01/2025;9.000,00\r\n"
       "CAMARA;MARIA;***.333.444-**;ASSESSOR;01/02/2025;2.000,00\r\n").encode("cp1252")


class Sessao:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        return PAGINA

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.forms.append(form)
        return 200, "text/csv", CSV


class TesteMarka(unittest.TestCase):
    def test_meses(self):
        self.assertEqual(mk.meses_publicados(PAGINA), {(2026, 8), (2026, 7), (2026, 3)})

    def test_ler_csv_pula_cpf(self):
        linhas = mk.ler_csv(CSV)
        self.assertEqual(linhas[0], {"nome": "JOSÉ DA SILVA", "cargo": "VEREADOR", "bruto": "9.000,00",
                                     "liquido": None})
        self.assertFalse(any("***" in str(v) for x in linhas for v in x.values()))
        with self.assertRaises(SemConsulta):
            mk.ler_csv(b"<html>erro</html>")

    def test_ler_csv_de_oito_colunas(self):   # Prefeitura de Junqueiro: a remuneração é a última coluna
        csv8 = ("Secretaria;Servidor;CPF;Função;Carga Horária;Admissão;Lotação;Remuneração\r\n"
                "GABINETE;FULANO;***.***.***-**;PREFEITO;40;01/01/2025;GABINETE;20.000,00\r\n").encode("cp1252")
        self.assertEqual(mk.ler_csv(csv8), [{"nome": "FULANO", "cargo": "PREFEITO", "bruto": "20.000,00",
                                              "liquido": None}])

    def test_coletar(self):
        s = Sessao()
        linhas, resumo = mk.coletar(CAMARA, 2, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.competencia, x.bruto) for x in linhas],
                         [("JOSÉ DA SILVA", "2026-08", 9000.0), ("JOSÉ DA SILVA", "2026-07", 9000.0)])
        self.assertEqual((s.forms[0]["ctl00$Content$cbMes"], s.forms[0]["Content_cbMes_VI"],
                          s.forms[0]["__VIEWSTATE"]), ("AGOSTO/2026", "08/2026", "vs"))
        self.assertEqual(resumo["consulta"], "https://www.markasystem.com.br/transparencia/cmpilar/folha.aspx")


if __name__ == "__main__":
    unittest.main()
