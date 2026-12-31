"""A análise da lei do streaming (analise_streaming.py): as contas, conferidas por fora do Lean."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline import analise_streaming as an


def tabela(servico: str, r: float) -> float:
    """O Anexo I da MP 2.228-1, copiado da lei publicada: alíquota vezes receita, menos a parcela a deduzir."""
    if servico == "compartilhamento":
        faixas = [(4.8e6, 0, 0), (24e6, 0.1, 4_800), (100e6, 0.2, 28_800), (250e6, 0.4, 228_800), (350e6, 0.6, 728_800)]
        aliquota, deduz = next(((a, d) for teto, a, d in faixas if r <= teto), (0.8, 1_428_800))
    else:
        aliquota, deduz = (0, 0) if r < 4.8e6 else (1.5, 60_000) if r < 96e6 else (3, 1_200_000)
    return r * aliquota / 100 - deduz


class Contas(unittest.TestCase):
    def setUp(self):
        self.ins, self.lean = an._ler(an.INSUMOS), an._ler(an.CONTAS)

    def test_o_lean_bate_com_a_tabela_publicada(self):
        self.assertEqual(len(self.lean["contas"]), 21)
        for x in self.lean["contas"]:
            devida = tabela(x["servico"], x["receita"])
            abate = 0 if x["servico"] == "compartilhamento" else 0.6
            self.assertAlmostEqual(x["devida"], devida, 1, x)
            self.assertAlmostEqual(x["abatendo_o_maximo"], devida * (1 - abate), 1, x)
            self.assertAlmostEqual(x["catalogo_brasileiro"], devida / 2, 1, x)

    def test_le_as_linhas_do_lean(self):
        x, = an.linhas_do_lean("aviso qualquer\nvideo-sob-demanda;10000000;90000/1;36000/1;45000/1\n")
        self.assertEqual((x["receita"], x["devida"], x["abatendo_o_maximo"], x["catalogo_brasileiro"]),
                         (10_000_000, 90_000, 36_000, 45_000))

    def test_de_cada_100(self):
        self.assertEqual(an.reparte(28_800_000, 11_520_000, 0.3), {"empresa": 60.0, "livre": 12.0, "fundo": 28.0})
        self.assertEqual(an.reparte(6_571_200, 6_571_200, 0.3), {"empresa": 0.0, "livre": 30.0, "fundo": 70.0})

    def test_um_ano_conta_como_no_codigo_de_processo_civil(self):
        self.assertEqual(an.vale_a_partir(date(2015, 3, 17)), date(2016, 3, 18))
        self.assertEqual(an.vale_a_partir(date(2026, 12, 29)), date(2027, 12, 30))

    def test_cota_chega_a_10_em_2032(self):
        cota = an.cota(self.ins["cota"], date(2027, 12, 30))
        self.assertEqual([x["pct"] for x in cota], [2.0, 3.6, 5.2, 6.8, 8.4, 10.0])
        self.assertEqual((cota[0]["ano"], cota[-1]["ano"]), (2027, 2032))

    def test_condecine_no_ministerio_da_fazenda(self):
        doc = {"dims": {"item": {"a": "Condecine", "b": "Outra"}}, "colunas": ["item", "orgao", "realizado"],
               "anos": [{"ano": 2025, "ate": "2025-12-31", "linhas": [["a", "25000", 30e6], ["a", "42000", 70e6], ["b", "25000", 9e6]]}]}
        x, = an.condecine_de_hoje(doc)
        self.assertEqual((x["mi"], x["fazenda_mi"], x["fazenda_de_cada_100"]), (100.0, 30.0, 30.0))

    def test_o_arquivo_publicado_e_o_que_o_comando_gera(self):
        self.assertEqual(an.calcular(self.ins, self.lean, an._ler(an.RECEITAS)), json.loads(an.COPIA.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
