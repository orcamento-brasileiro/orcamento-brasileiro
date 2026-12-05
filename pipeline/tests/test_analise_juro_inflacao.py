"""A análise juro × inflação (analise_juro_inflacao.py): as ferramentas, as contas e os números da página."""

from __future__ import annotations

import json
import unittest
from datetime import date

import numpy as np

from orcamento_pipeline import analise_juro_inflacao as aj
from orcamento_pipeline import cidades as c


def meses(de: str, n: int) -> list[str]:
    return [aj.mes_mais(de, k) for k in range(n)]


class Ferramentas(unittest.TestCase):
    def test_mes_mais(self):
        self.assertEqual(aj.mes_mais("2026-11", 2), "2027-01")
        self.assertEqual(aj.mes_mais("2026-01", -1), "2025-12")
        self.assertEqual(aj.mes_mais("2026-03", -24), "2024-03")

    def test_mes_corrente_sai(self):
        s = {"2026-11": 13.65, "2026-12": 13.65}
        self.assertEqual(aj.ate_mes_fechado(s, date(2026, 12, 5)), {"2026-11": 13.65})

    def test_em_12_meses_acumula(self):
        # 1% ao mês por 13 meses: 12 meses acumulam 12,68%
        v = {m: 1.0 for m in meses("2020-01", 13)}
        self.assertAlmostEqual(aj.em_12_meses(v)["2021-01"], 12.6825, places=3)
        self.assertNotIn("2020-12", aj.em_12_meses(v))

    def test_mqo_acha_a_inclinacao(self):
        x = np.arange(50, dtype=float)
        y = 3 + 2 * x + np.sin(x)
        b, e = aj.mqo([x], y, 3)
        self.assertAlmostEqual(b[1], 2, places=1)
        self.assertGreater(e[1], 0)


class Viradas(unittest.TestCase):
    def serie(self, valores: list[float]) -> dict[str, float]:
        return dict(zip(meses("2010-01", len(valores)), valores))

    def test_primeiro_mes_do_patamar(self):
        # desce até 10, fica, sobe até 15, fica, desce 2 pontos
        s = self.serie([12, 11, 10, 10, 10, 11, 13, 15, 15, 15, 13])
        self.assertEqual(aj.viradas(s), ["2010-01", "2010-03", "2010-08", "2010-11"])

    def test_vaivem_pequeno_nao_conta(self):
        # a queda de 1 ponto no meio da alta (como em 2002) não separa duas altas
        s = self.serie([15, 17, 19, 18, 20, 26, 26])
        self.assertEqual(aj.viradas(s), ["2010-01", "2010-06"])


class Surpresas(unittest.TestCase):
    def test_conta_surpresas_pela_diferenca(self):
        insumos = {
            "copom": [{"numero": 1, "dia": "2010-01-20", "meta": 10.0, "extraordinaria": False},
                      {"numero": 2, "dia": "2010-03-17", "meta": 10.25, "extraordinaria": False},
                      {"numero": 3, "dia": "2010-04-28", "meta": 10.75, "extraordinaria": False}],
            "focus_reuniao": {"1": {"mediana": 10.0}, "2": {"mediana": 10.0}, "3": {"mediana": 10.75}},
        }
        s = aj.surpresas(insumos)
        self.assertEqual((s["reunioes"], s["surpresas"], s["para_cima"]), (3, 1, 1))
        self.assertEqual(s["tamanhos"], [0.25])

    def test_rotulos_do_focus_pulam_extraordinarias(self):
        r = [{"numero": 1, "dia": "2008-01-23", "extraordinaria": False},
             {"numero": 2, "dia": "2008-02-10", "extraordinaria": True},
             {"numero": 3, "dia": "2008-03-05", "extraordinaria": False}]
        self.assertEqual(aj.rotulos_focus(r), {1: "R1/2008", 3: "R2/2008"})

    def test_dia_seguinte_usa_o_dia_util_anterior_se_faltar_o_dia(self):
        serie = {"2010-01-19": 1.70, "2010-01-21": 1.80}
        self.assertEqual(aj._no_dia_seguinte(serie, "2010-01-20"), (0.10000000000000009, 1.70, 1.80))


class Resultados(unittest.TestCase):
    """Os números que a página cita, conferidos contra os insumos guardados no repositório."""

    @classmethod
    def setUpClass(cls):
        insumos = json.loads((c.RAIZ / "analises" / "juro-inflacao" / "insumos.json").read_text())
        cls.r = aj.analisar(insumos, date.fromisoformat(insumos["baixado_em"]))
        cls.gravado = json.loads((c.RAIZ / "analises" / "juro-inflacao" / "resultados.json").read_text())

    def test_resultados_gravados_batem_com_os_insumos(self):
        self.assertEqual(json.loads(json.dumps(self.r)), self.gravado)

    def test_numeros_da_pagina(self):
        r = self.r
        self.assertEqual(r["credito"]["repasse"]["familias"], 1.9)
        self.assertEqual(round(r["credito"]["repasse"]["com_regra"], 1), 0.3)
        self.assertEqual((r["surpresas"]["reunioes"], r["surpresas"]["surpresas"], r["surpresas"]["para_cima"]), (167, 30, 14))
        self.assertEqual(len(r["altas"]["lista"]), 7)
        self.assertEqual(r["altas"]["menor_1_ano"], r["altas"]["com_1_ano"])
        geral = next(x for x in r["descontando_dolar"] if x["preco"] == "geral")
        self.assertLess(abs(geral["com_dolar"]), geral["margem_com"])   # some quando se desconta o dólar
        self.assertEqual(r["paises"]["juro_mais_baixo"], ["AR", "TR"])


if __name__ == "__main__":
    unittest.main()
