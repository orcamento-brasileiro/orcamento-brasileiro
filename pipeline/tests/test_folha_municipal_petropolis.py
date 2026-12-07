"""Testes do robô da Prefeitura de Petrópolis, sem rede: páginas como as da consulta de servidores da SAD.

    uv run -q python -m unittest tests.test_folha_municipal_petropolis
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import petropolis as p

LISTAGEM = """<form><select name="funcao" class="form-select">
<option value="">Todas</option><option value="PROFESSOR I">PROFESSOR I</option>
<option value="PREFEITO">PREFEITO</option><option value="VICE-PREFEITO">VICE-PREFEITO</option>
</select></form>"""
PREFEITO = """<table><tr><th>Matrícula</th><th>Nome</th><th>Cargo</th></tr>
<tr data-matricula="1001"><td>1001</td><td>FULANO DE TAL</td><td>PREFEITO</td><td>GABINETE</td></tr></table>"""
VICE = """<table><tr data-matricula="1002"><td>1002</td><td>BELTRANA &amp; CIA</td><td>VICE-PREFEITO</td>
<td>GABINETE</td></tr></table>"""
HIST_1001 = """<div><h5>2026</h5><table><tr><th>Mês</th><th>Função</th><th>Valor bruto</th></tr>
<tr><td>Novembro</td><td>PREFEITO</td><td>R$ 14.784,00</td></tr>
<tr><td>Março</td><td>PREFEITO</td><td>R$ 14.000,00</td></tr>
<tr><td>Outubro</td><td>PREFEITO</td><td>R$ 14.500,00</td></tr></table>
<h5>2025</h5><table><tr><td>Dezembro</td><td>PREFEITO</td><td>R$ 28.000,00</td></tr></table></div>"""
HIST_1002 = """<h5>2026</h5><table><tr><td>Novembro</td><td>VICE-PREFEITO</td><td>R$ 11.354,11</td></tr></table>"""


class Falsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        B = p.BASE
        return {B + "listagem": LISTAGEM, B + "listagem?nome=&funcao=PREFEITO": PREFEITO,
                B + "listagem?nome=&funcao=VICE-PREFEITO": VICE, B + "listar-por-matricula/1001": HIST_1001,
                B + "listar-por-matricula/1002": HIST_1002}.get(url, "")


class TestPetropolis(unittest.TestCase):
    def test_funcoes(self):
        self.assertEqual(p.funcoes(LISTAGEM), ["PREFEITO", "VICE-PREFEITO"])

    def test_matriculas(self):
        self.assertEqual(p.matriculas(PREFEITO), [("1001", "FULANO DE TAL", "PREFEITO")])
        self.assertEqual(p.matriculas(VICE)[0][1], "BELTRANA & CIA")

    def test_historico(self):
        self.assertEqual(p.historico(HIST_1001), [(2026, 11, "PREFEITO", 14784.0), (2026, 3, "PREFEITO", 14000.0),
                                                  (2026, 10, "PREFEITO", 14500.0),
                                                  (2025, 12, "PREFEITO", 28000.0)])

    def test_coletar(self):
        s = Falsa()
        linhas, resumo = p.coletar({"ibge": "3303906", "uf": "RJ", "municipio": "Petrópolis", "orgao": "prefeitura"},
                                   2, s, hoje=date(2026, 12, 6))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        nov = sorted((x.mandato, x.nome, x.bruto, x.liquido) for x in linhas if x.competencia == "2026-11")
        self.assertEqual(nov, [("prefeito", "FULANO DE TAL", 14784.0, None),
                               ("vice-prefeito", "BELTRANA & CIA", 11354.11, None)])
        self.assertEqual(len(linhas), 3)
        self.assertEqual(sum("listar-por-matricula" in u for u in s.urls), 2)

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            p.coletar({"uf": "RJ", "municipio": "Petrópolis", "orgao": "camara"}, 12, Falsa())


if __name__ == "__main__":
    unittest.main()
