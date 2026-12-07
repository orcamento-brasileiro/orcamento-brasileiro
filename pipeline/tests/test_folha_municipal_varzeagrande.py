"""Robô do portal antigo da Abaco da Prefeitura de Várzea Grande, sem rede (o navegador é trocado por um falso)."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import varzeagrande as vg

ORGAO = {"uf": "MT", "municipio": "Várzea Grande", "orgao": "prefeitura", "ibge": "5108402", "link": vg.URL}
CAB = ["", "Remuneracao Mes", "Remuneracao Ano", "Ano/Mês", "Matrícula", "Nome", "Cargo", "Ocupação", "Tipo",
       "Situação", "Lotação", "Data de Admissão", "Carga Horária (Mensal)", "Vencimentos", "Bruto", "Previdência",
       "Desconto", "IRRF", "Líquido", "Pessoa Id"]
H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)


def lin(am, nome, cargo, venc, bruto, liq):
    return ["", "X", "2026", am, "168635", nome, cargo, "", "ELETIVO", "EM EXERCÍCIO", "GABINETE", "01/01/2025",
            "200h", venc, bruto, "R$ 988,07", "R$ 0,00", "R$ 3.927,98", liq, "1"]


class PortalFalso:
    def __init__(self):
        self.pedidos = []

    def mes(self, ano, mes):
        self.pedidos.append((ano, mes))
        am = f"{ano}/{mes}"
        if (ano, mes) == (H.year, H.month):
            g = {"cab": CAB, "linhas": [lin(am, "FLAVIA PETERSEN MORETTI DE ARAUJO", "PREFEITO", "R$ 18.576,09",
                                            "R$ 38.576,09", "R$ 33.660,04")]}
        elif (ano, mes) == ANT:
            g = {"cab": CAB, "linhas": [
                lin(am, "FLAVIA PETERSEN MORETTI DE ARAUJO", "PREFEITO", "R$ 0,00", "R$ 20.000,00", "R$ 20.000,00"),
                lin(am, "FLAVIA PETERSEN MORETTI DE ARAUJO", "PREFEITO", "R$ 18.576,09", "R$ 18.576,09",
                    "R$ 13.660,04"),
                lin(am, "SEBASTIAO DOS REIS GONCALVES", "VICE-PREFEITO", "R$ 14.860,87", "R$ 14.860,87",
                    "R$ 10.966,51"),
                lin(am, "CONSELHEIRO", "CONSELHEIRO TUTELAR", "R$ 1,00", "R$ 1,00", "R$ 1,00")]}
        else:
            g = {"cab": CAB, "linhas": []}
        return vg.juntar([r for r in vg.registros(g) if r["ano_mes"] == am])


class TestVarzeaGrande(unittest.TestCase):
    def test_registros_pelos_titulos(self):
        r = vg.registros({"cab": CAB, "linhas": [lin("2026/3", "SEBASTIAO", "VICE-PREFEITO", "R$ 1,00",
                                                     "R$ 14.860,87", "R$ 10.966,51")]})
        self.assertEqual(r, [{"nome": "SEBASTIAO", "cargo": "VICE-PREFEITO", "bruto": "R$ 14.860,87",
                              "liquido": "R$ 10.966,51", "situacao": "EM EXERCÍCIO", "ano_mes": "2026/3"}])
        self.assertEqual(vg.registros({"cab": ["Nome"], "linhas": [["X"]]}), [])

    def test_coleta_soma_pagamentos_do_mes(self):
        p = PortalFalso()
        linhas, resumo = vg.coletar(ORGAO, 2, p)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            ("%d-%02d" % (H.year, H.month), "prefeito", "FLAVIA PETERSEN MORETTI DE ARAUJO", 38576.09, 33660.04),
            ("%d-%02d" % ANT, "prefeito", "FLAVIA PETERSEN MORETTI DE ARAUJO", 38576.09, 33660.04),
            ("%d-%02d" % ANT, "vice-prefeito", "SEBASTIAO DOS REIS GONCALVES", 14860.87, 10966.51)])
        self.assertIn("somados", linhas[1].situacao)
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            vg.coletar({**ORGAO, "orgao": "camara"}, 12, PortalFalso())


if __name__ == "__main__":
    unittest.main()
