"""Robô da transparência da SimWeb, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import simweb

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "BA", "municipio": "Ribeira do Pombal", "orgao": "camara", "ibge": "2926608",
         "link": "https://esocialpombal.simweb.srv.br/transparencia/folhapagamento"}


def linha(nome, cargo, regime, bruto, liquido, salario=None):
    return (f"<tr><td>1</td><td>{nome}</td><td class='x'>{cargo}</td><td>01/01/2025</td><td>{regime}</td>"
            f"<td>VEREADORES</td><td>100,00</td><td>{bruto if salario is None else salario}</td><td>{bruto}</td>"
            f"<td>2,00</td><td>3,00</td>"
            f"<td>{liquido}</td></tr>")


class SessaoFalsa:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        if url.endswith("PreencheComboTipoServidor"):
            return json.dumps([{"IdTipoServidor": 4, "NomeTipoServidor": "AGENTE POLÍTICO"},
                               {"IdTipoServidor": 2, "NomeTipoServidor": "EFETIVO"}])
        if url.endswith("ListaTransparencia"):
            self.forms.append(form)
            if (form["ano"], form["mes"]) == (2026, 10):
                return linha("ATAIDE", "VEREADOR", "AGENTE POLÍTICO", "13762,32", "1004,02")
            return ""
        return "<html></html>"


class TestSimWeb(unittest.TestCase):
    def test_ler(self):
        self.assertEqual(simweb.ler(linha("ANA", "VEREADOR", "AGENTE POLÍTICO", "13762,32", "6171,98")),
                         [{"nome": "ANA", "cargo": "VEREADOR", "bruto": "13762,32", "liquido": "6171,98",
                           "situacao": "AGENTE POLÍTICO", "salario": "13762,32"}])

    def test_uma_linha_por_pessoa(self):
        junho = simweb.ler(linha("ANA", "VEREADOR", "AP", "13762,32", "4890,87")
                           + linha("ANA", "VEREADOR", "AP", "4587,44", "3325,90", salario="0,00"))
        self.assertEqual([(r["bruto"], r["liquido"]) for r in simweb.uma_por_pessoa(junho)],
                         [("13762,32", "4890,87")])
        dezembro = simweb.ler(linha("ANA", "VEREADOR", "AP", "13200,00", "7851,62")
                              + linha("ANA", "VEREADOR", "AP", "13200,00", "3188,81"))
        self.assertEqual([(r["bruto"], r["liquido"]) for r in simweb.uma_por_pessoa(dezembro)], [("13200,00", None)])

    def test_coleta_so_agente_politico(self):
        s = SessaoFalsa()
        linhas, resumo = simweb.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ATAIDE", 13762.32, 1004.02)])
        self.assertEqual({f["idTipoServidor"] for f in s.forms}, {"4"})
        self.assertEqual(resumo["ultimo_mes"], "2026-10")


if __name__ == "__main__":
    unittest.main()
