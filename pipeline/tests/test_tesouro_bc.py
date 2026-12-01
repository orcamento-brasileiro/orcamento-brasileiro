"""Tesouro e Banco Central (tesouro_bc.py): o balancete do Banco Central vira o que ele tem, o que deve e o resultado."""

from __future__ import annotations

import copy
import unittest

from orcamento_pipeline import tesouro_bc as t

BI = 1e9


def linha(data: str, conta: str, valor_bi: float, origem: str = "d") -> dict:
    return {"Data": data, "Conta": conta, "Valor_Ajustado": valor_bi * BI, "Origem": origem}


def balancete(data: str, origem: str, receitas: float = 0.0, despesas: float = 0.0, reserva: float = 0.0, a_pagar_tesouro: float = 0.0) -> list[dict]:
    """Um balancete pequeno que fecha: o banco tem 300 (100 em dólar, 200 em reais) e deve o mesmo.
    O que tem e as despesas vêm negativos; o que deve e as receitas, positivos."""
    patrimonio = 20.0
    outros = 300 - (90 + 70 + 50 + 30) - patrimonio - reserva - (receitas - despesas) - a_pagar_tesouro
    return [
        linha(data, "05-5", -80, origem), linha(data, "07-9", -20, origem),                       # reservas: 100
        linha(data, "15-8", -190, origem), linha(data, "1505-7", -100, origem), linha(data, "1570-3", -80, origem),
        linha(data, "1572-7", -10, origem), linha(data, "19-6", -10, origem),                     # em reais: 200
        linha(data, "62-2", 90 + a_pagar_tesouro, origem), linha(data, "6287-3", 90, origem),      # conta única
        linha(data, "63-9", 70, origem), linha(data, "61-5", 50, origem), linha(data, "68-4", 30, origem),
        linha(data, "69-1", outros, origem),
        linha(data, "70-1", reserva, origem), linha(data, "77-0", patrimonio, origem),
        linha(data, "84-2", receitas, origem), linha(data, "34-7", -despesas, origem),
    ]


def linhas_de_exemplo() -> list[dict]:
    return [
        # 2024: lucro de 12; 10 ficam na reserva e 2 vão para o Tesouro
        *balancete("2024-12-31", "a", receitas=40, despesas=28),
        *balancete("2024-12-31", "d", reserva=10, a_pagar_tesouro=2),
        # 2025: prejuízo de 6, coberto pela reserva
        *balancete("2025-12-31", "a", receitas=20, despesas=26, reserva=10),
        *balancete("2025-12-31", "d", reserva=4),
        # o ano em andamento: só a posição "d", com as receitas e despesas até o mês
        *balancete("2026-10-31", "d", receitas=15, despesas=18, reserva=4),
    ]


SERIES = {
    3546: {"2026-10": 20_000.0},                       # US$ milhões
    3696: {"2026-09": 4.9, "2026-10": 5.0},
    4151: {"2026-10": 760_000.0}, 4152: {"2026-10": 190_000.0}, 4154: {"2026-10": 570_000.0},
    13761: {"2026-09": 690_000.0},                     # a dívida bruta sai depois: vale o mês anterior
}

# Como nas demonstrações financeiras: o resultado dividido entre o dólar e o resto, e as reservas por dentro
MANUAL = {
    "anos": [2024, 2025], "demonstracoes": ["a.pdf", "b.pdf"],
    "resultado": {"cambial": [10.0, -9.0], "outras": [2.0, 3.0]},
    "reservas": {"rentabilidade": [20.0, -1.0], "captacao": [6.0, 7.0], "resultado": [14.0, -8.0], "derivativos": [-4.0, -1.0],
                 "rentabilidade_pct": [None, -1.0], "captacao_pct": [None, 7.0], "resultado_pct": [None, -8.0]},
    "conta_unica": {"ano": 2025, "taxa": 10.0, "taxa_anterior": 9.0, "juros": 9.0, "saldo_medio": 90.0},
}


class Balancete(unittest.TestCase):
    def test_por_mes_separa_as_duas_posicoes_do_balanco(self):
        linhas = linhas_de_exemplo()
        depois, antes = t.por_mes(linhas, "d"), t.por_mes(linhas, "a")
        self.assertEqual(sorted(depois), ["2024-12", "2025-12", "2026-10"])
        self.assertEqual(sorted(antes), ["2024-12", "2025-12"])
        self.assertEqual(depois["2024-12"]["70-1"], 10)
        self.assertEqual(antes["2024-12"]["70-1"], 0)

    def test_o_que_tem_e_o_que_deve_somam_o_mesmo(self):
        b = t.balanco(t.por_mes(linhas_de_exemplo())["2026-10"])
        self.assertEqual(b["total"], 300)
        self.assertEqual(b["tem"], {"titulos": 190, "reservas": 100, "outros": 10})
        self.assertEqual(b["deve"]["conta_unica"], 90)
        self.assertEqual(b["deve"]["compromissadas"], 70)
        self.assertAlmostEqual(sum(b["deve"].values()), 300)
        self.assertAlmostEqual(b["deve"]["patrimonio"], 20 + 4 - 3)   # patrimônio, reserva e o prejuízo do ano até aqui

    def test_a_carteira_e_as_reservas_por_tipo(self):
        contas = t.por_mes(linhas_de_exemplo())["2026-10"]
        self.assertEqual(t.carteira(contas), {"livres": 100, "compromissadas": 80, "emprestimo": 0, "garantia": 10, "outros": 0, "total": 190})
        self.assertEqual(t.reservas_por_tipo(contas), {"titulos": 80, "depositos": 0, "ouro": 20, "organismos": 0, "outras": 0, "total": 100})

    def test_o_resultado_sai_da_posicao_antes_da_apuracao(self):
        linhas = linhas_de_exemplo()
        self.assertAlmostEqual(t.resultado(t.por_mes(linhas, "a")["2024-12"]), 12)
        self.assertAlmostEqual(t.resultado(t.por_mes(linhas, "d")["2024-12"]), 0)

    def test_destino_do_lucro_e_do_prejuizo(self):
        linhas = linhas_de_exemplo()
        antes, depois = t.por_mes(linhas, "a"), t.por_mes(linhas, "d")
        self.assertEqual(t.destino(antes["2024-12"], depois["2024-12"]), [12, 10, 2])     # lucro: reserva e Tesouro
        self.assertEqual(t.destino(antes["2025-12"], depois["2025-12"]), [-6, -6, 0])     # prejuízo: sai da reserva


class Montagem(unittest.TestCase):
    def setUp(self):
        self.doc = t.montar(linhas_de_exemplo(), SERIES)

    def test_o_documento_fecha(self):
        self.assertEqual(t.conferir(self.doc), [])

    def test_o_mes_e_o_ultimo_e_os_anos_sao_os_fechados(self):
        self.assertEqual(self.doc["mes"], "2026-10")
        self.assertEqual(self.doc["anos"], [2024, 2025])
        self.assertEqual(self.doc["serie"]["conta_unica"], [90, 90])
        self.assertEqual(self.doc["serie"]["reserva_resultado"], [10, 4])

    def test_o_resultado_de_cada_ano_e_o_parcial(self):
        self.assertEqual(self.doc["resultado"], [[2024, 12, 10, 2], [2025, -6, -6, 0]])
        self.assertEqual(self.doc["resultado_parcial"], -3)

    def test_as_reservas_em_reais_usam_o_dolar_do_mes(self):
        self.assertEqual(self.doc["reservas"]["usd"], 20)
        self.assertEqual(self.doc["reservas"]["dolar"], 5)
        self.assertEqual(self.doc["reservas"]["reais"], 100)

    def test_serie_atrasada_vale_o_mes_anterior(self):
        self.assertEqual(self.doc["divida_bruta"], 690)
        with self.assertRaises(ValueError):
            t.montar(linhas_de_exemplo(), {**SERIES, 3546: {"2026-11": 1.0}})

    def test_a_conferencia_pega_balanco_que_nao_fecha(self):
        doc = copy.deepcopy(self.doc)
        doc["balanco"]["deve"]["conta_unica"] += 5
        self.assertTrue(any("deve soma" in e for e in t.conferir(doc)))

    def test_a_conferencia_pega_as_duas_fontes_dos_titulos_em_desacordo(self):
        doc = copy.deepcopy(self.doc)
        doc["titulos"]["banco_central"] = 250.0
        erros = t.conferir(doc)
        self.assertTrue(any("série 4152" in e for e in erros))
        self.assertTrue(any("não dá os emitidos" in e for e in erros))

    def test_sem_a_serie_dos_swaps_a_pagina_sai_sem_ela(self):
        self.assertIsNone(self.doc["swaps"])
        self.assertEqual(t.montar(linhas_de_exemplo(), {**SERIES, t.SWAPS: {"2026-10": 9_250.0}})["swaps"], 9.25)

    def test_os_numeros_das_demonstracoes_batem_com_o_balancete(self):
        doc = t.montar(linhas_de_exemplo(), SERIES, MANUAL)
        self.assertEqual(t.conferir(doc), [])
        self.assertEqual(doc["anual"]["resultado"]["cambial"], [10.0, -9.0])

    def test_a_conferencia_pega_demonstracao_copiada_errada(self):
        errado = copy.deepcopy(MANUAL)
        errado["resultado"]["outras"][0] = 5.0          # 10 + 5 não é o lucro de 12 do balancete
        errado["reservas"]["captacao"][1] = 9.0         # −1 − 9 não é −8
        erros = t.conferir(t.montar(linhas_de_exemplo(), SERIES, errado))
        self.assertTrue(any("anual 2024" in e and "balancete" in e for e in erros))
        self.assertTrue(any("anual 2025" in e and "renderam" in e for e in erros))
        curto = copy.deepcopy(MANUAL)
        curto["reservas"]["derivativos"].pop()
        self.assertTrue(any("valores para 2 anos" in e for e in t.conferir(t.montar(linhas_de_exemplo(), SERIES, curto))))

    def test_o_arquivo_manual_versionado_fecha_com_o_de_referencia(self):
        import json
        if t.MANUAL.exists() and t.REFERENCIA.exists():
            doc = json.loads(t.REFERENCIA.read_text(encoding="utf-8"))
            doc["anual"] = json.loads(t.MANUAL.read_text(encoding="utf-8"))
            self.assertEqual(t.conferir_anual(doc), [])

    def test_a_conferencia_pega_resultado_mal_repartido(self):
        doc = copy.deepcopy(self.doc)
        doc["resultado"][0][3] = 9
        self.assertTrue(any("resultado de 2024" in e for e in t.conferir(doc)))


if __name__ == "__main__":
    unittest.main()
