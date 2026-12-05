"""Robô de Campos dos Goytacazes (consulta pública de servidores), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import camposdosgoytacazes as cg

ORGAO = {"uf": "RJ", "municipio": "Campos dos Goytacazes", "orgao": "prefeitura", "ibge": "3301009", "link": cg.BASE}
HOJE = date(2026, 12, 5)
ELEITOS = [("PREFEITO", "WLADIMIR BARROS ASSED MATHEUS DE OLIVEIRA"), ("VICE-PREFEITO", "FREDERICO RANGEL PAES"),
           ("VEREADOR", "FULANO")]


def tabela(*linhas):
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas)
    return f"<table><thead><tr><th>Matrícula</th></tr></thead><tbody>{trs}</tbody></table>"


class SessaoFalsa:
    def __init__(self):
        self.nomes = []

    def texto(self, url, form=None, **kw):
        nome = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q[nome]"][0]
        self.nomes.append(nome)
        if nome == "FREDERICO RANGEL PAES":
            return tabela(["1", "11/2026", "FREDERICO RANGEL PAES", "AGENTE POLITICO", "PREFEITO", "40", "GABINETE",
                           "", "01/01/2025", "23.676,40", "17.357,77", "6.318,63"],
                          ["2", "11/2026", "FREDERICO RANGEL PAES FILHO", "COMISSIONADO", "ASSESSOR", "40", "SEC",
                           "", "01/01/2025", "5.000,00", "4.000,00", "1.000,00"])
        return tabela()


class TestCampos(unittest.TestCase):
    def test_procura_eleitos_pelo_nome(self):
        s = SessaoFalsa()
        with mock.patch.object(cg, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = cg.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual(s.nomes, ["WLADIMIR BARROS ASSED MATHEUS DE OLIVEIRA", "FREDERICO RANGEL PAES"])
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "FREDERICO RANGEL PAES", 23676.4, 17357.77)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 1))

    def test_nenhum_eleito_na_consulta(self):
        with mock.patch.object(cg, "eleitos_2024", return_value=ELEITOS[:1]), self.assertRaises(SemConsulta):
            cg.coletar(ORGAO, 12, SessaoFalsa(), hoje=HOJE)

    def test_camara_fora(self):
        with self.assertRaises(SemConsulta):
            cg.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
