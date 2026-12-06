"""Robô do portal da Agência Plus (Prefeitura de Bacabal, MA), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import agenciaplus as ap

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "MA", "municipio": "Bacabal", "orgao": "prefeitura", "ibge": "2101202",
         "link": "https://www.exemplo.ma.gov.br/pessoal"}


def linha(nome, cargo, lotacao, comp, bruto, liquido):
    # a coluna de CPF vem comentada no HTML
    return (f"<tr><td>123</td><td>{nome}</td><!--<td>123.456.789-00</td>--><td>{cargo}</td><td>{lotacao}</td>"
            f"<td>01/01/2025</td><td>40</td><td>{comp}</td><td>{bruto}</td><td>1,00</td><td>{liquido}</td></tr>")


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        if url.endswith("/pessoal/2026/7/1/PREFEIT"):
            return ("<table><tbody>" + linha("ANA PREFEITA", "PREFEITO", "GABINETE", "7/2026", "21.000,00", "15.417,38")
                    + linha("JOAO ASSESSOR", "ASSESSOR", "COMISSIONADO DO GABINETE DO PREFEITO", "7/2026", "3.000,00",
                            "2.800,00")
                    + '</tbody></table><a href="/pessoal/2026/7/2/PREFEIT">2</a>')
        if url.endswith("/pessoal/2026/7/2/PREFEIT"):
            return ("<table><tbody>" + linha("BETO VICE", "VICE-PREFEITO", "GABINETE", "7/2026", "18.000,00",
                                             "13.242,38")
                    + '</tbody></table><a href="/pessoal/2026/7/1/PREFEIT">1</a>')
        return "<p>Sua pesquisa por 10/2026 não retornou resultados</p>"


class TestAgenciaPlus(unittest.TestCase):
    def test_le_as_paginas_e_fica_com_o_mandato(self):
        s = SessaoFalsa()
        linhas, resumo = ap.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-07", "prefeito", "ANA PREFEITA", "PREFEITO", 21000.0, 15417.38),
                          ("2026-07", "vice-prefeito", "BETO VICE", "VICE-PREFEITO", 18000.0, 13242.38)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 1))
        self.assertFalse(any("123.456.789" in str(vars(x)) for x in linhas))

    def test_competencia_de_outro_mes_nao_entra(self):
        self.assertEqual(ap.ler("<table>" + linha("A", "PREFEITO", "G", "6/2026", "1,00", "1,00") + "</table>",
                                2026, 7), [])


if __name__ == "__main__":
    unittest.main()
