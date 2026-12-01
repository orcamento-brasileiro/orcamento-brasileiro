"""Crédito público (credito_publico.py): as séries do Banco Central viram saldos, partes de cada R$ 100 e subsídios."""

from __future__ import annotations

import copy
import unittest
from datetime import date

from orcamento_pipeline import credito_publico as cp


def series_de_exemplo() -> dict[int, dict[str, float]]:
    """Dois dezembros e um mês em andamento. Saldos em R$ milhões: total de 1.000.000, 400.000 com regra."""
    def tres(dez1: float, dez2: float, agora: float) -> dict[str, float]:
        return {"2024-12": dez1, "2025-12": dez2, "2026-10": agora}
    s = cp.SALDO
    series = {
        s["total"]: tres(800_000, 900_000, 1_000_000), s["livre"]: tres(500_000, 540_000, 600_000),
        s["direcionado"]: tres(300_000, 360_000, 400_000),
        s["pessoas"]: tres(0, 0, 250_000), s["empresas"]: tres(0, 0, 150_000),
        s["rural_pf"]: tres(0, 0, 60_000), s["imobiliario_pf"]: tres(0, 0, 170_000), s["bndes_pf"]: tres(20_000, 9_000, 10_000),
        s["rural_pj"]: tres(0, 0, 20_000), s["imobiliario_pj"]: tres(0, 0, 10_000), s["bndes_pj"]: tres(140_000, 81_000, 70_000),
        cp.BANCOS["publico"]: tres(360_000, 380_000, 420_000), cp.BANCOS["privado"]: tres(440_000, 520_000, 580_000),
        cp.BANCOS["privado_nacional"]: tres(0, 0, 450_000),
        cp.JUROS["total"]: tres(30, 31, 32), cp.JUROS["livre"]: tres(40, 45, 48), cp.JUROS["direcionado"]: tres(10, 11, 12),
        cp.JUROS["imobiliario"]: tres(9, 10, 10.5), cp.JUROS["rural_pessoas"]: tres(9, 10, 11),
        cp.JUROS["rural_empresas"]: tres(11, 12, 13), cp.JUROS["bndes_empresas"]: tres(13, 14, 15),
        cp.ATRASO["total"]: tres(3, 4, 5), cp.ATRASO["livre"]: tres(4, 5.5, 6.5), cp.ATRASO["direcionado"]: tres(1.5, 2, 3),
        cp.SELIC: {"2026-09": 14.0, "2026-10": 13.75, "2026-11": 13.5},
    }
    # as séries de juro e de atraso só existem a partir do segundo dezembro
    for cod in (cp.JUROS["direcionado"], cp.JUROS["livre"], cp.ATRASO["direcionado"], cp.ATRASO["livre"]):
        del series[cod]["2024-12"]
    return series


OSU = {
    "edicao": 2026, "anos": [2024, 2025],
    "tipos": {"financeiros": [9e9, 12e9], "crediticios": [5e9, 9e9]},
    "financeiros": [["PRONAF (Equalização)", 4e9, 5e9], ["Minha Casa Minha Vida - MCMV", 3e9, 4e9],
                    ["Subvenção a Consumidores de Energia Elétrica da Subclasse Baixa Renda", 1e9, 2e9],
                    ["Garantia e Sustentação de Preços", 5e8, 6e8], ["Garantia e Sustentação de Preços da Agricultura Familiar", 5e8, 4e8]],
    "crediticios": [["Fundos Constitucionais de Financiamento - FNE, FNO e FCO", 3e9, 7e9], ["PRONAF (Financiamento)", 1e9, 1e9],
                    ["Programa que não está na lista", 1e9, 1e9]],
}


class Saldos(unittest.TestCase):
    def setUp(self):
        self.doc = cp.montar(series_de_exemplo(), OSU)

    def test_o_documento_fecha(self):
        self.assertEqual(cp.conferir(self.doc), [])

    def test_o_mes_e_o_ultimo_comum_a_todas_as_series(self):
        self.assertEqual(self.doc["mes"], "2026-10")           # a Selic já tem novembro, as outras não
        self.assertEqual(self.doc["juros"]["selic"], 13.75)
        self.assertEqual(self.doc["anos"], [2024, 2025])

    def test_saldo_em_bilhoes_e_o_destino_do_credito_com_regra(self):
        s = self.doc["saldo"]
        self.assertEqual((s["total"], s["livre"], s["direcionado"]), (1000, 600, 400))
        self.assertEqual(s["destino"], {"imobiliario": 180, "rural": 80, "bndes": 80, "outros": 60})
        self.assertEqual((s["pessoas"], s["empresas"]), (250, 150))

    def test_bancos_publicos_privados_e_estrangeiros(self):
        self.assertEqual(self.doc["bancos"], {"publico": 420, "privado": 580, "privado_nacional": 450, "estrangeiro": 130})

    def test_partes_de_cada_cem_em_dezembro_e_agora(self):
        self.assertEqual(self.doc["serie"]["direcionado"], [37.5, 40.0])
        self.assertEqual(self.doc["serie"]["publico"], [45.0, 42.2])
        self.assertEqual(self.doc["serie"]["bndes"], [20.0, 10.0])            # pessoas mais empresas
        self.assertEqual(self.doc["agora"], {"direcionado": 40.0, "publico": 42.0, "bndes": 8.0})

    def test_serie_que_comeca_depois_fica_com_none(self):
        self.assertEqual(self.doc["serie"]["juro_direcionado"], [None, 11])
        self.assertEqual(self.doc["serie"]["atraso_livre"], [None, 5.5])


def linhas_do_ifdata(caixa: float | None = 300e9) -> list[dict]:
    """O relatório "Resumo" de três conglomerados: cada um com a carteira e outra coluna qualquer."""
    saldos = {"C0080738": caixa, "C0080329": 250e9, "C0081847": 100e9}
    linhas = [{"CodInst": cod, "NomeColuna": "Ativo Total", "Saldo": 9e12} for cod in saldos]
    return linhas + [{"CodInst": cod, "NomeColuna": cp.COLUNA_CARTEIRA, "Saldo": v} for cod, v in saldos.items() if v is not None]


class BancosPublicos(unittest.TestCase):
    def test_a_carteira_de_cada_banco_do_maior_para_o_menor(self):
        c = cp.carteiras(linhas_do_ifdata(), "202606")
        self.assertEqual(c["mes"], "2026-06")
        self.assertEqual(c["bancos"], [["Caixa", 300.0], ["Banco do Brasil", 250.0], ["BNDES", 100.0]])

    def test_data_base_sem_um_dos_bancos_nao_serve(self):
        self.assertIsNone(cp.carteiras(linhas_do_ifdata(caixa=None), "202609"))
        self.assertIsNone(cp.carteiras([], "202609"))

    def test_trimestres_fechados_do_mais_novo_para_o_mais_velho(self):
        self.assertEqual(cp.trimestres(date(2026, 12, 1), 3), ["202609", "202606", "202603"])
        self.assertEqual(cp.trimestres(date(2027, 2, 10), 2), ["202612", "202609"])     # janeiro a março: o dezembro anterior

    def test_o_documento_leva_as_carteiras_e_a_tabela_por_mercado(self):
        doc = cp.montar(series_de_exemplo(), OSU, cp.carteiras(linhas_do_ifdata(), "202606"))
        self.assertEqual(cp.conferir(doc), [])
        self.assertEqual([l[0] for l in doc["mercados"]["linhas"]], ["Casa própria e construção", "Agricultura", "Infraestrutura e desenvolvimento"])

    def test_pega_carteira_maior_que_o_credito_de_todos_os_bancos_publicos(self):
        doc = cp.montar(series_de_exemplo(), OSU, cp.carteiras(linhas_do_ifdata(caixa=900e9), "202606"))
        self.assertTrue(any("carteiras" in e for e in cp.conferir(doc)))


class Subsidios(unittest.TestCase):
    def setUp(self):
        self.sub = cp.subsidios(OSU)

    def test_so_o_ultimo_ano_com_os_dois_tipos(self):
        self.assertEqual((self.sub["ano"], self.sub["financeiros"], self.sub["crediticios"]), (2025, 12, 9))

    def test_as_duas_linhas_do_mesmo_programa_somam(self):
        programas = {nome: (dentro, fora) for nome, dentro, fora in self.sub["programas"]}
        self.assertEqual(programas["Pronaf, agricultura familiar"], (5, 1))
        self.assertEqual(programas["Fundos do Norte, do Nordeste e do Centro-Oeste"], (0, 7))
        self.assertEqual(programas["Programa que não está na lista"], (0, 1))      # fica com o nome oficial

    def test_do_maior_para_o_menor(self):
        totais = [dentro + fora for _, dentro, fora in self.sub["programas"]]
        self.assertEqual(totais, sorted(totais, reverse=True))
        self.assertEqual(self.sub["programas"][0][0], "Fundos do Norte, do Nordeste e do Centro-Oeste")

    def test_o_que_nao_e_credito_fica_separado_e_somado_pelo_nome(self):
        self.assertEqual(self.sub["nao_credito"], [["Desconto na conta de luz de famílias de baixa renda", 2.0], ["Garantia de preço para o produtor rural", 1.0]])
        self.assertNotIn("Desconto na conta de luz de famílias de baixa renda", [p[0] for p in self.sub["programas"]])

    def test_sem_o_orcamento_de_subsidios_o_documento_ainda_fecha(self):
        doc = cp.montar(series_de_exemplo())
        self.assertIsNone(doc["subsidios"])
        self.assertEqual(cp.conferir(doc), [])


class Conferencia(unittest.TestCase):
    def setUp(self):
        self.doc = cp.montar(series_de_exemplo(), OSU)

    def test_pega_soma_que_nao_fecha(self):
        doc = copy.deepcopy(self.doc)
        doc["saldo"]["livre"] += 50
        doc["bancos"]["publico"] += 100
        erros = cp.conferir(doc)
        self.assertTrue(any("livre mais direcionado" in e for e in erros))
        self.assertTrue(any("público mais privado" in e for e in erros))

    def test_pega_destinos_que_passam_do_total(self):
        series = series_de_exemplo()
        series[cp.SALDO["imobiliario_pf"]]["2026-10"] = 500_000
        erros = cp.conferir(cp.montar(series))
        self.assertTrue(any("passam do direcionado" in e for e in erros))

    def test_pega_programa_que_sumiu_da_soma(self):
        doc = copy.deepcopy(self.doc)
        doc["subsidios"]["programas"].pop(0)
        self.assertTrue(any("subsídios" in e for e in cp.conferir(doc)))

    def test_pega_juro_com_regra_acima_do_livre(self):
        doc = copy.deepcopy(self.doc)
        doc["juros"]["direcionado"] = 60
        self.assertTrue(any("juros" in e for e in cp.conferir(doc)))


if __name__ == "__main__":
    unittest.main()
