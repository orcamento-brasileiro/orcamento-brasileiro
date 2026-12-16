"""A análise do topo e a conta de onde vem o dinheiro público, refeitas com os insumos guardados no repositório."""

import json
import unittest

from orcamento_pipeline import analise_imposto_topo as topo
from orcamento_pipeline import quem_financia as qf

INSUMOS = json.loads((topo.COPIA / topo.INSUMOS).read_text())
RESULTADOS = json.loads((topo.COPIA / topo.RESULTADOS).read_text())


class ImpostoTopo(unittest.TestCase):

    def test_refazer_da_o_mesmo_resultado(self):
        self.assertEqual(topo.analisar(INSUMOS), RESULTADOS)


    def test_cada_r100_fecha(self):
        r = RESULTADOS["quem_financia"]
        for caso in r["casos"].values():
            for parte in ("total", "uniao", "estados", "prefeituras"):
                self.assertTrue(abs(sum(caso[parte].values()) - 100) <= 0.2)
            self.assertTrue(abs(sum(caso["faixas"]) + caso["total"]["royalties"] - 100) <= 0.4)
        self.assertTrue(abs(sum(r["familias"].values()) - 100) <= 0.1)


    def test_o_caminho_fecha_com_o_total(self):
        r = RESULTADOS["quem_financia"]
        total_caminho = sum(f["valor"] for f in INSUMOS["caminho"]["fluxos"] if f["tipo"] == "imposto")
        self.assertTrue(abs(r["total_bi"] - total_caminho) < 0.5)
        self.assertTrue(abs(sum(r["governos_bi"].values()) - r["total_bi"]) < 0.5)


    def test_moradia_soma_um_e_o_topo_fica_no_alto(self):
        for m in INSUMOS["pof"]["moradia"]:
            self.assertTrue(abs(sum(m["partes"]) - 1) < 0.002)
            if m["de_sm"] >= 30:
                self.assertEqual(m["partes"], [0, 0, 0, 0, 0, 0, 1])


    def test_imposto_das_empresas_no_dono_pesa_mais_no_alto(self):
        c = RESULTADOS["quem_financia"]["casos"]
        self.assertTrue(c["dono"]["total"]["alto"] > c["preco"]["total"]["alto"])
        self.assertTrue(c["dono"]["total"]["alto"] > RESULTADOS["quem_financia"]["sem_moradia"]["dono"]["alto"])


    def test_r100_arredonda_metade_para_cima(self):
        self.assertEqual(qf.r100(qf.Fr(1, 400), qf.Fr(1)), 0.3)
        self.assertEqual(qf.r100(qf.Fr(1, 1000), qf.Fr(3)), 0.0)
