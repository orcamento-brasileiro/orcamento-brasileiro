"""A análise do pacote fiscal aprovado (analise_pec_ajuste_fiscal.py): as contas, com números pequenos."""

from __future__ import annotations

import unittest

from orcamento_pipeline import analise_pec_ajuste_fiscal as ap

PLOA = {
    "limite_2027": 1025.0, "discricionarias_executivo": 80.0, "emendas_impositivas": 20.0, "parte_discricionaria_pct": 9.0,
    "emendas_individuais": 10.0, "emendas_bancada": 6.0, "emendas_comissao_teto": 4.0, "fundo_partidario": 1.0,
    "saude_minimo": 100.0, "saude_programado": 100.0, "saude_emendas": 10.0, "saude_emendas_individuais": 5.0,
    "educacao_minimo": 50.0, "educacao_conta_para_minimo": 52.0, "precatorios": 30.0, "rpv": 20.0, "inss": 800.0,
    "salario_minimo": 1000,
}
PISOS = {"saude_minimo": 90.0, "saude_pago": 93.0, "saude_empenhado": 94.0, "educacao_minimo": 40.0, "educacao_aplicado": 44.0}


class Contas(unittest.TestCase):
    def test_gatilho_compara_dezembros(self):
        divida = {"meses": ["2024-12", "2025-06", "2025-12", "2026-03"], "dbgg_pib": [70.0, 71.0, 72.0, 71.5]}
        g = ap.gatilho(divida)
        self.assertTrue(g["ligado_em_2027"])
        self.assertFalse(g["subindo_em_2026"])
        self.assertEqual(g["ultimo_mes"], "2026-03")

    def test_limite_refaz_o_crescimento_real(self):
        # 1.025 com 2,5% → 1.018 com 1,8%: 7 a menos, sobre 100 de gasto livre.
        lim = ap.limite(PLOA, 1.8, 2.5, 1.5)
        self.assertEqual(lim["com_pec_bi"], 1018.0)
        self.assertEqual(lim["corte_bi"], 7.0)
        self.assertEqual(lim["corte_no_gasto_livre_pct"], 7.0)
        self.assertEqual(lim["corte_com_lc239_bi"], 10.0)
        # 80 de discricionárias são 9% do gasto primário (≈ 888,9); com as emendas, 100 são 11,25%.
        self.assertEqual(lim["parte_livre_pct"], 11.2)

    def test_corte_das_emendas_tira_da_saude(self):
        em = ap.emendas_e_saude(PLOA, PISOS, 0.3, 0.1)
        self.assertEqual(em["emendas_bi"], 20.0)
        # 30% de 20 = 6 no anúncio; 10% = 2 no texto aprovado: os parlamentares mantêm 4, dos quais 2 na saúde (20% de 10).
        self.assertEqual(em["corte_anuncio_bi"], 6.0)
        self.assertEqual(em["corte_bi"], 2.0)
        self.assertEqual(em["parlamentares_mantem_bi"], 4.0)
        self.assertEqual(em["dos_quais_na_saude_bi"], 2.0)
        self.assertEqual(em["dos_quais_fora_da_saude_bi"], 2.0)
        self.assertEqual(em["corte_na_saude_bi"], 1.0)
        self.assertEqual(em["economia_se_repuser_bi"], 1.0)
        self.assertEqual(em["saude"]["folga_2025_bi"], [3.0, 4.0])
        self.assertEqual(em["saude"]["folga_2027_bi"], 0.0)
        self.assertEqual(em["educacao"]["folga_2027_bi"], 2.0)

    def test_bpc_escala_da_meta(self):
        gasto = {"anos": [2021, 2024, 2025], "bi": {"bpc": [60.0, 100.0, 110.0]},
                 "previdencia": {"serie": [["2021-12", 0, 0, 4_000_000], ["2024-12", 0, 0, 5_000_000],
                                           ["2025-12", 0, 0, 5_100_000], ["2026-06", 0, 0, 5_200_000]]}}
        col = {"medidas": [{"id": "inss_bpc", "bi": 1.2}]}
        b = ap.bpc(gasto, PLOA, col)
        # R$ 1,2 bi / (R$ 1.000 × 12) = 100 mil benefícios; 5,2 milhões / 100 mil = 1 em cada 52.
        self.assertEqual(b["meta_equivale_beneficios"], 100_000)
        self.assertEqual(b["meta_um_em_cada"], 52)
        self.assertEqual(b["cresceu_2021_2024_pct"], 25.0)
        self.assertEqual(b["cresceu_2025_pct"], 2.0)

    def test_conta_final_com_os_numeros_do_anuncio(self):
        col = {"total_despesa_bi": 78.0, "medidas": [{"id": "emendas", "bi": 15.0}, {"id": "fundeb", "bi": 7.0},
                                                    {"id": "fundo_partidario", "bi": 0.5}]}
        apr = {"freio": {"emendas": 0.9}, "governo_antes_bi": 78.0, "governo_depois_bi": 70.0, "impostos": {"governo_bi": 22.0},
               "governo_depois_fonte": "", "governo_depois_url": ""}
        cf = ap.conta_final(col, apr)
        # De 30% para 10%: dois terços dos 15 do anúncio (10) voltam; com a merenda e o fundo partidário, 17,5.
        self.assertEqual(cf["saiu_bi"]["emendas"], 10.0)
        self.assertEqual(cf["saiu_total_bi"], 17.5)
        self.assertEqual(cf["governo_diz_que_caiu_bi"], 8.0)
        self.assertEqual(cf["diferenca_bi"], 9.5)
        self.assertEqual(cf["com_impostos_bi"], 92.0)



class Pessoal(unittest.TestCase):
    def test_so_sobe_pela_inflacao(self):
        p = {"ipca_2026_pct": 5.0, "url": "u", "poderes": [["A", 100, 110], ["B", 200, 200]]}
        r = ap.pessoal(p)
        # A: teto 105, programou 110 → 5 acima; B: teto 210, programou 200 → abaixo.
        self.assertEqual(r["poderes"][0]["acima"], 5.0)
        self.assertEqual(r["poderes"][1]["acima"], -10.0)
        self.assertEqual((r["acima_total"], r["acima_n"]), (5.0, 1))


if __name__ == "__main__":
    unittest.main()
