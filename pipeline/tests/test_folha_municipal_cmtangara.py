"""Robô do portal da Câmara de Tangará da Serra (MT), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cmtangara as ct

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "MT", "municipio": "Tangará da Serra", "orgao": "camara", "ibge": "5107958",
         "link": "https://transparencia.exemplo.mt.leg.br/recurso_humano/"}


def linha(nome, curto, cargo, folhas):
    return (f"<tr data-idfuncionario=\"1\" data-nome=\"{nome}\" data-folhas='{json.dumps(folhas)}'>"
            f"<td>1</td><td>{curto}</td><td>{cargo}</td><td>EFETIVO</td></tr>")


class SessaoFalsa:
    def __init__(self):
        self.consultas = []

    def texto(self, url, form=None, **kw):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.consultas.append(q)
        if q["ano"] != "2026" or q["mes"] != "11":
            return "<table><tbody></tbody></table>"
        return ("<table><tbody>"
                + linha("ANA MARIA DE SOUZA", "ANA M. SOUZA", "VEREADOR",
                        [{"Mes": 11, "Folha": "MENSAL", "TotalProv": 11115.64, "LiqReceber": 8500.1},
                         {"Mes": 11, "Folha": "DECIMO", "TotalProv": 11115.64, "LiqReceber": 9000}])
                + linha("BETO SANTOS", "BETO SANTOS", "VEREADOR PRESIDENTE",
                        [{"Mes": 11, "Folha": "MENSAL", "TotalProv": 10000, "LiqReceber": 7000},
                         {"Mes": 11, "Folha": "MENSAL", "TotalProv": 1210.85, "LiqReceber": 900}])
                + linha("CAIO SERVIDOR", "CAIO", "ASSESSOR",
                        [{"Mes": 11, "Folha": "MENSAL", "TotalProv": 3000, "LiqReceber": 2500}])
                + "</tbody></table>")


class TestCmTangara(unittest.TestCase):
    def test_soma_as_folhas_mensais_do_mes(self):
        s = SessaoFalsa()
        linhas, resumo = ct.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "ANA MARIA DE SOUZA", 11115.64, 8500.1),
                          ("2026-11", "vereador", "BETO SANTOS", 11210.85, 7900.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertTrue(all(q["folha"] == "MENSAL" and q["pageSize"] == "500" for q in s.consultas))

    def test_so_a_camara(self):
        with self.assertRaises(SemConsulta):
            ct.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
