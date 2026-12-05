"""Testes das contas de limite dos eleitos municipais (folha_municipal/supersalarios_eleitos.py), sem rede.

    uv run python -m unittest tests.test_folha_municipal_supersalarios_eleitos
"""

from __future__ import annotations

import csv
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline.folha_municipal import supersalarios_eleitos as se


class Limites(unittest.TestCase):
    def test_stf_por_mes(self):
        # Lei 14.520/2023, art. 1º
        self.assertEqual(se.subsidio_stf("2024-01"), 41650.92)
        self.assertEqual(se.subsidio_stf("2024-02"), 44008.52)
        self.assertEqual(se.subsidio_stf("2025-01"), 44008.52)
        self.assertEqual(se.subsidio_stf("2025-02"), 46366.19)
        self.assertEqual(se.subsidio_stf("2026-11"), 46366.19)

    def test_deputado_estadual_75_por_cento(self):
        # CF art. 27, §2º
        self.assertEqual(se.subsidio_dep_estadual_max("2025-02"), 34774.64)
        self.assertEqual(se.subsidio_dep_estadual_max("2025-01"), 33006.39)

    def test_vereador_por_faixa(self):
        # CF art. 29, VI, alíneas a–f, sobre R$ 34.774,64
        casos = {10_000: 6954.93, 10_001: 10432.39, 50_000: 10432.39, 50_001: 13909.86, 100_001: 17387.32,
                 300_001: 20864.78, 500_001: 26080.98}
        for pop, esperado in casos.items():
            self.assertEqual(se.limite_vereador(pop, "2026-03"), esperado, pop)

    def test_limite_por_mandato(self):
        self.assertEqual(se.limite("prefeito", 5000, "2026-01"), 46366.19)
        self.assertEqual(se.limite("vice-prefeito", None, "2026-01"), 46366.19)
        self.assertIsNone(se.limite("vereador", None, "2026-01"))

    def test_faixa_e_fronteira(self):
        self.assertEqual(se.faixa(10_000), 0)
        self.assertEqual(se.faixa(10_001), 1)
        self.assertEqual(se.faixa(600_000), 5)
        self.assertTrue(se.perto_da_fronteira(10_400))
        self.assertTrue(se.perto_da_fronteira(48_000))
        self.assertFalse(se.perto_da_fronteira(30_000))


def linha(comp, bruto, situacao="", liquido="", cargo="VEREADOR"):
    return {"competencia": comp, "bruto": str(bruto), "liquido": liquido, "situacao": situacao, "cargo": cargo}


class Valores(unittest.TestCase):
    def test_soma_folhas_do_mes_e_ignora_repetida(self):
        rs = [linha("2026-01", 10000, "Folha Mensal"), linha("2026-01", 10000, "Folha Mensal"),   # repetida
              linha("2026-01", 500, "Folha Complementar"), linha("2026-02", 10000), linha("2026-03", "")]
        self.assertEqual(se.totais_mensais(rs), {"2026-01": 10500.0, "2026-02": 10000.0})

    def test_folha_principal_tira_complementar_e_13(self):
        # Costa Rica/MS: folha mensal no limite + "Folha Complementar c/ Encargos" com líquido zero
        rs = [linha("2026-10", 10432.39, "Folha Mensal - Outubro"),
              linha("2026-10", 11260.08, "Folha Complementar c/ Encargos - Outubro"),
              linha("2026-03", 9000, "Folha Complementar c/ Encargos - Março"),   # mês só com complementar: fora
              linha("2025-12", 9000, "Fechamento 13º Salário - Dezembro"), linha("2025-12", 9000, "Ativo")]
        self.assertEqual(se.principal_mensal(rs), {"2026-10": 10432.39, "2025-12": 9000.0})
        self.assertEqual(se.totais_mensais(rs)["2026-10"], 21692.47)

    def test_sem_nome_fica_com_a_matricula(self):
        # Mendes Pimentel/MG: os "sem nome" não podem virar uma pessoa só
        a = se.chave_nome("(sem nome no portal, matrícula 66)")
        self.assertNotEqual(a, se.chave_nome("(sem nome no portal, matrícula 67)"))
        self.assertEqual(a, se.chave_nome("(sem nome no portal, matrícula 000066)"))
        self.assertEqual(se.chave_nome("José da Silva"), "JOSE DA SILVA")

    def test_tipico_e_mediana_e_pede_tres_meses(self):
        self.assertIsNone(se.tipico({"2026-01": 1, "2026-02": 2}))
        self.assertEqual(se.tipico({"2025-12": 20000, "2026-01": 10000, "2026-02": 10000, "2026-03": 0}), 10000)

    def test_motivo_do_pico(self):
        self.assertEqual(se.motivo_pico(20000, 10000, "2025-12"), "provável 13º no mês")
        self.assertEqual(se.motivo_pico(13333, 10000, "2026-03"), "provável férias com 1/3 ou diferença")
        self.assertEqual(se.motivo_pico(40000, 10000, "2026-05"), "acerto, retroativo, rescisão ou verba somada")

    def test_presidente(self):
        self.assertTrue(se.eh_presidente("VEREADOR - PRESIDENTE"))
        self.assertFalse(se.eh_presidente("VEREADOR VICE-PRESIDENTE"))


COLS = ["ibge", "uf", "municipio", "orgao", "empresa", "mandato", "nome", "cargo", "competencia", "bruto", "liquido",
        "situacao", "fonte", "coletado_em"]


class Analise(unittest.TestCase):
    """Uma cidade de 8 mil habitantes (limite do vereador R$ 6.954,93) com quatro pessoas."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.dados, self.bruto = raiz / "dados", raiz / "bruto"
        (self.bruto / "ibge").mkdir(parents=True)
        (self.bruto / "siconfi" / "dca-ic").mkdir(parents=True)
        self.dados.mkdir()
        censo = [{"resultados": [{"series": [{"localidade": {"id": "9999999", "nome": "Teste - XX"},
                                              "serie": {"2022": "8000"}}]}]}]
        (self.bruto / se.ESTIMATIVAS.split("/")[0] / "censo-2022-populacao-municipios.json").write_text(json.dumps(censo))
        # a estimativa de 2024 passa de 10 mil: a faixa usada é a de 30% (R$ 10.432,39)
        est = [{"cabecalho": 1}, {"D1C": "9999999", "D3N": "2024", "V": "10500"}]
        (self.bruto / se.ESTIMATIVAS).write_text(json.dumps(est))
        dca = {"9999999": [{"cod_conta": "siconfi-cor_ReceitasExcetoIntraOrcamentarias",
                            "coluna": "Receitas Brutas Realizadas", "valor": 50_000_000}]}
        with gzip.open(self.bruto / "siconfi" / "dca-ic" / "2025.json.gz", "wt") as f:
            json.dump(dca, f)
        linhas = []

        def add(orgao, mandato, nome, valores, cargo=None, situacao=""):
            for comp, v in valores.items():
                linhas.append({"ibge": "9999999", "uf": "XX", "municipio": "Teste", "orgao": orgao, "empresa": "x",
                               "mandato": mandato, "nome": nome, "cargo": cargo or mandato.upper(), "competencia": comp,
                               "bruto": v, "liquido": "", "situacao": situacao, "fonte": "", "coletado_em": ""})

        meses = [f"2026-{m:02d}" for m in range(1, 13)]   # dez/2026 fica fora (mês em curso)
        add("prefeitura", "prefeito", "PREFEITO DE TESTE SILVA", {m: 12000 for m in meses})
        add("prefeitura", "vice-prefeito", "VICE DE TESTE SOUZA", {m: 13000 for m in meses})
        add("camara", "vereador", "VEREADOR ACIMA DO LIMITE", {m: 15000 for m in meses})
        # dentro do limite de 30%, com 13º em dez/2025 numa linha a mais
        add("camara", "vereador", "VEREADOR DENTRO DO LIMITE", {m: 9000 for m in ["2025-11"] + meses[:3]})
        add("camara", "vereador", "VEREADOR DENTRO DO LIMITE", {"2025-12": 9000}, situacao="Folha Mensal")
        add("camara", "vereador", "VEREADOR DENTRO DO LIMITE", {"2025-12": 9000}, situacao="13º salário")
        # vereador gravado também na folha da Prefeitura (Betha): fica fora
        add("prefeitura", "vereador", "VEREADOR ACIMA DO LIMITE", {m: 15000 for m in meses})
        with (self.dados / "politicos.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            w.writerows(linhas)

    def tearDown(self):
        self.tmp.cleanup()

    def test_casos(self):
        casos, resumo = se.analisar(self.dados, self.bruto, Path(self.tmp.name) / "nao-existe.csv")
        por = {(c["tipo"], c["nome"]): c for c in casos}
        acima = por[("acima_limite_todo_mes", "VEREADOR ACIMA DO LIMITE")]
        self.assertEqual(acima["limite"], 10432.39)
        self.assertEqual(acima["meses_acima"], 11)
        self.assertIn("pelo Censo 2022 (8.000 hab.) seria 20%", acima["base_legal"])
        # o 13º soma 18 mil em dez/2025 e passa do limite só nesse mês
        isolado = por[("acima_limite_mes_isolado", "VEREADOR DENTRO DO LIMITE")]
        self.assertEqual(isolado["pior_mes"], "2025-12")
        self.assertIn("13º", isolado["detalhe"])
        self.assertIn(("vice_acima_do_prefeito", "VICE DE TESTE SOUZA"), por)
        self.assertIn(("vereador_acima_do_prefeito", "VEREADOR ACIMA DO LIMITE"), por)
        self.assertNotIn(("acima_limite_todo_mes", "PREFEITO DE TESTE SILVA"), por)
        self.assertEqual(resumo["fora"]["mandato_no_outro_orgao"], 11)
        self.assertEqual(resumo["fora"]["fora_do_mandato_atual"], 4)   # dez/2026


if __name__ == "__main__":
    unittest.main()
