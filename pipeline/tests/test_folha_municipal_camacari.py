"""Testes do robô da Prefeitura de Camaçari, sem rede: a grade do Webrun como o `navigate.do` devolve.

    uv run -q python -m unittest tests.test_folha_municipal_camacari
"""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import camacari as c

GRADE = """var x = 1;
cols_777 = ['Matr\\u00edcula', 'Nome', 'Descrição do Cargo', 'Vínculo', 'Total de Proventos', 'Líquido', 'Ano', 'Mês'];
data_777 = [
['10', 'FULANO D\\'ARC', 'PREFEITO', 'Agente Político', '26.859,41', '19.665,45', '2026', 'Novembro'],
['11', 'FULANO D\\'ARC', 'PREFEITO', 'Agente Político', '1,00', '1,00', '2026', 'Outubro']
];
grid_777.refresh();
"""


class Falsa:
    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, **kw):
        if url.endswith("/executeRule.do"):
            self.forms.append(form)
            return 200, "<script>alert('TOTAL DE REGISTROS: %s')</script>" % ("0" if form["P_2"] == "NINGUEM" else "2")
        if "/navigate.do?" in url:
            return 200, GRADE
        return 404, ""


def portal():
    p = c.Portal.__new__(c.Portal)   # sem abrir o formulário (que pede a rede)
    p.s, p.c_mes, p.c_ano, p.c_nome, p.grade, p.regra, p.params = Falsa(), "51", "52", "53", "777", "Consultar", \
        ["52", "51", "53", "54"]
    return p


class TestCamacari(unittest.TestCase):
    def test_ler_grade(self):
        r = c.ler_grade(GRADE)
        self.assertEqual(len(r), 2)
        self.assertEqual((r[0]["Nome"], r[0]["Descrição do Cargo"], r[0]["Total de Proventos"], r[0]["Mês"]),
                         ("FULANO D'ARC", "PREFEITO", "26.859,41", "Novembro"))

    def test_buscar(self):
        p = portal()
        r = p.buscar(2026, 11, "FULANO D'ARC")
        self.assertEqual([x["Mês"] for x in r], ["Novembro"])   # só o mês pedido
        f = p.s.forms[0]
        self.assertEqual((f["ruleName"], f["P_0"], f["P_1"], f["P_2"], f["P_3"]),
                         ("Consultar", "2026", "11", "FULANO D'ARC", ""))
        self.assertEqual(p.buscar(2026, 11, "NINGUEM"), [])

    def test_coletar(self):
        eleitos = [("PREFEITO", "FULANO D'ARC"), ("VEREADOR", "OUTRO")]
        with mock.patch.object(c, "eleitos_2024", lambda uf, mun: eleitos):
            linhas, resumo = c.coletar({"ibge": "2905701", "uf": "BA", "municipio": "Camaçari",
                                        "orgao": "prefeitura"}, 2, portal(), hoje=date(2026, 12, 6))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(sorted((x.competencia, x.mandato, x.bruto, x.liquido, x.situacao) for x in linhas),
                         [("2026-10", "prefeito", 1.0, 1.0, "Agente Político"),
                          ("2026-11", "prefeito", 26859.41, 19665.45, "Agente Político")])

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            c.coletar({"uf": "BA", "municipio": "Camaçari", "orgao": "camara"}, 12, portal())


if __name__ == "__main__":
    unittest.main()
