"""A análise do topo e a conta de onde vem o dinheiro público, refeitas com os insumos guardados no repositório."""

import json
import unittest

from orcamento_pipeline import analise_imposto_topo as topo
from orcamento_pipeline import quem_financia as qf
from orcamento_pipeline import volta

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

    def test_volta_soma_os_itens_e_fecha_cem(self):
        v = RESULTADOS["volta"]
        self.assertAlmostEqual(v["total_bi"], sum(INSUMOS["gastos_2025"]["itens"].values()), places=1)
        self.assertTrue(abs(sum(v["grupos"].values()) - 100) <= 0.2)
        for item in v["itens"]:
            self.assertTrue(abs(item["base"] + item["meio"] + item["alto"] - 100) <= 0.2, item["id"])

    def test_volta_espalha_o_gasto_sem_nivel_so_na_basica(self):
        t = volta.totais(INSUMOS["gastos_2025"])
        g = INSUMOS["gastos_2025"]["itens"]
        self.assertEqual(t["superior"], qf.q(g["superior"]))
        self.assertEqual(sum(t[n] for n in volta.BASICA), sum(qf.q(g[n]) for n in [*volta.BASICA, "sem_nivel"]))

    def test_bolsa_familia_vai_mais_para_a_base_que_aposentadoria_de_servidor(self):
        itens = {i["id"]: i for i in RESULTADOS["volta"]["itens"]}
        self.assertTrue(itens["bolsa_familia"]["base"] > 80)
        self.assertTrue(itens["servidores"]["base"] < itens["servidores"]["meio"])



class Progressivo(unittest.TestCase):
    """Os cenários de "e se o imposto continuasse subindo" (progressivo.py)."""

    P = RESULTADOS["progressivo"]

    def test_ritmo_de_uma_reta_conhecida(self):
        from orcamento_pipeline import progressivo
        # 1 ponto a mais a cada vez que a renda dobra
        self.assertAlmostEqual(progressivo.ritmo([(1000, 0.01), (2000, 0.02), (4000, 0.03)]), 0.01)

    def test_cenarios_em_ordem(self):
        c = self.P["cenarios"]
        self.assertTrue(c["regra_2026"]["extra_bi"] < c["topo_no_pico"]["extra_bi"] < c["todos_no_pico"]["extra_bi"]
                        < c["meio_ritmo"]["extra_bi"] < c["continua_subindo"]["extra_bi"])

    def test_ninguem_passa_da_aliquota_maxima_nem_paga_menos_que_hoje(self):
        for c in self.P["cenarios"].values():
            for f in c["faixas"]:
                self.assertTrue(f["hoje"] < f["cenario"] <= self.P["aliquota_maxima"], f)

    def test_extra_soma_as_faixas(self):
        for c in self.P["cenarios"].values():
            self.assertTrue(abs(sum(f["extra_bi"] for f in c["faixas"]) - c["extra_bi"]) <= 0.1 * len(c["faixas"]))

    def test_topo_no_pico_so_mexe_no_topo(self):
        t = self.P["cenarios"]["topo_no_pico"]
        self.assertEqual([f["nome"] for f in t["faixas"]], [RESULTADOS["topo"]["nome"]])
        self.assertEqual(t["pessoas"], RESULTADOS["topo"]["declarantes"])

    def test_o_que_daria_para_construir(self):
        """UBS e creches inteiras pelo valor do órgão; vezes o gasto de 2025 batem com o dinheiro a mais."""
        P = self.P
        for c in P["cenarios"].values():
            d, x = c["daria_para"], c["extra_bi"] * 1e9
            self.assertLessEqual(d["ubs"] * P["ubs_custo"], x + 1e8)
            self.assertGreater((d["ubs"] + 1) * P["ubs_custo"], x - 1e8)
            self.assertEqual(d["vagas_creche"], d["creches"] * P["creche"]["criancas"])
            self.assertAlmostEqual(d["saneamento"], c["extra_bi"] / P["saneamento_bi"], delta=0.02)
            self.assertAlmostEqual(d["estradas"], c["extra_bi"] / P["estradas_bi"], delta=0.02)
