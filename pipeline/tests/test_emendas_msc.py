"""Testes das emendas na MSC (emendas_msc.py), sem rede: tipo pela fonte e pelo complemento, contas e qualidade.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import unittest

from orcamento_pipeline import emendas_msc as m


def linha(conta, valor, nat="D", fonte="1706", co="3110", funcao=None, nd=None, nr=None, s=1):
    return {"conta_contabil": conta, "valor": valor, "natureza_conta": nat, "fonte_recursos": fonte,
            "complemento_fonte": co, "funcao": funcao, "natureza_despesa": nd, "natureza_receita": nr, "_s": s}


class Tipo(unittest.TestCase):
    def test_fonte_e_complemento(self):
        self.assertEqual(m.tipo_de("1706", "3110"), "pix")
        self.assertEqual(m.tipo_de("2706", None), "pix")          # saldo de anos anteriores
        self.assertEqual(m.tipo_de("1600", "3110"), "indiv")      # fundo a fundo da saúde
        self.assertEqual(m.tipo_de("1700", "3120"), "bancada")
        self.assertEqual(m.tipo_de("1600", "3130"), "comissao")
        self.assertEqual(m.tipo_de("1749", "3210"), "est_indiv")
        self.assertEqual(m.tipo_de("1710", None), "est_pix")
        self.assertIsNone(m.tipo_de("1500", "1002"))
        self.assertIsNone(m.tipo_de(None, None))


class Compactar(unittest.TestCase):
    def test_periodo_de_encerramento(self):
        # Pitangueiras (SP), MSCE de 2025, movimento do período (débito positivo).
        itens = [linha("621200000", 1628414.0, nr="17135011"), linha("621200000", 56181.98, nr="13210101"),
                 linha("621200000", 1400000.0, fonte="1749", co="3210", nr="17235001"),
                 linha("621200000", 500.0, fonte="1500", co=None, nr="11125001"),
                 linha("622130400", 829875.91, funcao="10", nd="33903000"),
                 linha("622130700", 157338.08, funcao="10", nd="44905200"),
                 linha("622130500", 527820.49, funcao="10", nd="33903900"),
                 linha("622130400", 1000.0, funcao="10", nd="33913900"),      # intraorçamentária: fora
                 linha("631400000", 159463.68, funcao="10", nd="33903000")]
        out = {(a, b, c, d): v for a, b, c, d, v in m.compactar(itens)}
        self.assertEqual(out[("rec", "pix", "", "")], 1628414.0)
        self.assertEqual(out[("rend", "pix", "", "")], 56181.98)
        self.assertEqual(out[("rec", "est_indiv", "", "")], 1400000.0)
        self.assertAlmostEqual(out[("rec_total", "", "", "")], 1628414.0 + 56181.98 + 1400000.0 + 500.0)
        self.assertEqual(out[("pag", "pix", "10", "3")], 829875.91)
        self.assertEqual(out[("liq", "pix", "10", "4")], 157338.08)     # .07: liquidado, inscrito em restos
        self.assertEqual(out[("liq", "pix", "10", "3")], 829875.91)       # .05 (empenhado a liquidar) não entra
        self.assertAlmostEqual(out[("emp", "pix", "10", "3")], 829875.91 + 527820.49)
        self.assertEqual(out[("rpp", "pix", "10", "3")], 159463.68)

    def test_saldo_final_tem_sinal_trocado(self):
        a = m.compactar([linha("622130400", 100.0, nat="C", funcao="10", nd="33903000", s=-1)])
        b = m.compactar([linha("622130400", 100.0, nat="D", funcao="10", nd="33903000", s=1)])
        self.assertEqual(a, b)


class Resumo(unittest.TestCase):
    def test_ano(self):
        linhas = [["rec", "pix", "", "", 1000.0], ["rec", "indiv", "", "", 500.0], ["rend", "pix", "", "", 20.0],
                  ["emp", "pix", "10", "3", 900.0], ["liq", "pix", "10", "3", 700.0], ["liq", "indiv", "15", "4", 100.0],
                  ["pag", "pix", "10", "3", 600.0], ["rpp", "pix", "10", "3", 50.0],
                  ["rec", "est_pix", "", "", 300.0], ["pag", "est_pix", "08", "3", 200.0], ["rec_total", "", "", "", 9e6]]
        a = m.resumir_ano(linhas, cgu=1400.0)
        self.assertEqual(a["rec"], {"pix": 1000, "indiv": 500})
        self.assertEqual((a["rend"], a["emp"], a["liq"], a["pag"], a["rpp"]), (20, 900, 800, 600, 50))
        self.assertEqual(a["f"], {"10": 700, "15": 100})
        self.assertEqual(a["g"], {"3": 700, "4": 100})
        self.assertEqual(a["est"]["rec"], 300)
        self.assertEqual(a["est"]["pag"], 200)

    def test_qualidade(self):
        def ano(cgu, rec, emp):
            return {"cgu": cgu, "rec": {"pix": rec} if rec else {}, "emp": emp}
        self.assertEqual(m.qualidade({})[0], "sem_msc")
        self.assertEqual(m.qualidade({"2024": ano(0, 0, 0)})[0], "sem_emenda")
        self.assertEqual(m.qualidade({"2024": ano(1e6, 0, 0)})[0], "nao_marca")
        self.assertEqual(m.qualidade({"2024": ano(1e6, 9e5, 1e5)})[0], "so_receita")
        self.assertEqual(m.qualidade({"2024": ano(1e6, 5e5, 4e5)})[0], "parcial")
        self.assertEqual(m.qualidade({"2024": ano(1e6, 2e6, 2e6)})[0], "acima")
        self.assertEqual(m.qualidade({"2023": ano(5e5, 4e5, 3e5), "2024": ano(5e5, 5e5, 4e5)})[0], "bate")


if __name__ == "__main__":
    unittest.main()
