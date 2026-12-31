"""A análise emendas × repasses que o governo escolhe (analise_emendas_repasses.py): a classificação, os dados guardados e
as contas, refeitas aqui por outro caminho (sem numpy)."""

from __future__ import annotations

import json
import re
import unittest

import duckdb
import numpy as np

from orcamento_pipeline import analise_emendas_repasses as an


def colunas(arq) -> dict[str, str]:
    return {n: t for n, t, *_ in duckdb.connect().execute(f"describe select * from '{arq}'").fetchall()}


class Classificacao(unittest.TestCase):
    def test_a_acao_e_a_forma_dizem_o_dinheiro(self):
        casos = {
            ("00T1 - Apoio a Politica Nacional", "Transf. Voluntária"): an.CONVENIO,
            ("00TI - Obra qualquer", "PAC"): an.OBRA,
            ("00SU - Creches", "Transf. Legal"): an.OBRA,
            ("8581 - Estruturacao da Rede", "Fundo a Fundo"): an.OBRA,
            ("219A - Piso de Atencao Primaria", "Fundo a Fundo"): an.REGRA,
            ("00SB - Complementacao da Uniao ao Fundeb", "Fundeb"): an.REGRA,
            ("00PI - Merenda", "Transf. Legal"): an.REGRA,
            ("8585 - Media e Alta Complexidade", "Fundo a Fundo"): an.MAC,
            ("2E90 - Incremento", "Fundo a Fundo"): an.REFORCO,
            ("22BO - Defesa Civil", "Transf. Voluntária"): an.DESASTRE,   # segue o desastre, mesmo por convênio
            ("219G - Suas", "Fundo a Fundo"): an.REGRA,
            ("219G - Suas", "Transf. Voluntária"): an.CONVENIO,
            ("ZZZZ - Acao que nao conhecemos", "Fundo a Fundo"): an.MISTO,
            (None, "Transf. Legal"): an.MISTO,
        }
        for (acao, forma), esperado in casos.items():
            self.assertEqual(an.grupo(acao, forma), esperado, (acao, forma))

    def test_o_teto_do_sus_nao_entra_nem_na_regra_nem_na_escolha(self):
        self.assertNotIn(an.MAC, an.ESCOLHA)
        self.assertNotEqual(an.ACOES["8585"][0], an.REGRA)


class DadosGuardados(unittest.TestCase):
    def test_so_ha_somas_por_cidade(self):
        """Nenhuma coluna de nome, documento ou conta de quem recebeu, e nenhum texto com 11 ou 14 dígitos."""
        self.assertEqual(list(colunas(an.REPASSES)), ["ibge", "dinheiro", "tipo", "ano", "quem", "valor"])
        con = duckdb.connect()
        for arq in (an.REPASSES, an.CIDADES):
            for col, tipo in colunas(arq).items():
                if tipo == "VARCHAR":
                    for v, in con.execute(f"select distinct {col} from '{arq}' where {col} is not null").fetchall():
                        self.assertIsNone(re.search(r"\d{8}", v), (col, v))

    def test_cada_linha_aparece_uma_vez_e_tem_cidade(self):
        con = duckdb.connect()
        [(n, chaves)] = con.execute(f"select count(*), count(distinct (ibge, dinheiro, tipo, ano, quem)) from '{an.REPASSES}'").fetchall()
        self.assertEqual(n, chaves)
        [(sem,)] = con.execute(f"select count(*) from '{an.REPASSES}' where ibge not in (select ibge from '{an.CIDADES}')").fetchall()
        self.assertEqual(sem, 0)
        [(cidades, sem_renda)] = con.execute(f"select count(*), count(*) filter (renda is null or renda <= 0) from '{an.CIDADES}'").fetchall()
        self.assertEqual((cidades, sem_renda), (5570, 0))


class Contas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b, cls.r = an.Base(), json.loads(an.COPIA.read_text(encoding="utf-8"))

    def test_os_cinco_grupos_tem_a_mesma_populacao(self):
        g = an.quintos(self.b.renda, self.b.pop)
        moradores = [self.b.pop[g == q].sum() for q in range(5)]
        self.assertLess(max(moradores) / min(moradores), 1.02)
        for q in range(4):
            self.assertLessEqual(self.b.renda[g == q].max(), self.b.renda[g == q + 1].min())

    def test_divisao_igual_da_vinte_e_cem(self):
        g = an.quintos(self.b.renda, self.b.pop)
        for v in an.de_cada_100(self.b.pop, g):
            self.assertAlmostEqual(v, 20, 0)
        lado = self.b.metades(self.b.parecidas, self.b.renda, np.ones(self.b.n, bool))
        self.assertAlmostEqual(self.b.pobre_por_100_da_rica(self.b.pop * 7, self.b.parecidas, lado), 100, 6)

    def test_o_arquivo_publicado_e_o_que_o_comando_calcula(self):
        self.assertEqual(json.loads(json.dumps(an.calcular(self.b))), self.r)

    def test_as_contas_por_outro_caminho(self):
        con = duckdb.connect()
        cidades = [x for x in con.execute(f"select renda, ibge, moradores from '{an.CIDADES}'").fetchall() if x[1] not in an.SEM_PREFEITURA]
        total, passou, grupo = sum(m for *_, m in cidades), 0, {}
        for _, ib, m in sorted(cidades):
            grupo[ib] = min(int((passou + m / 2) / total * 5), 4)
            passou += m
        somas = {"emendas": [0.0] * 5, "escolha": [0.0] * 5}
        for ib, d, q, v in con.execute(f"select ibge, dinheiro, quem, valor from '{an.REPASSES}'").fetchall():
            nome = "emendas" if d == "emenda" else "escolha" if d in ("convenio", "obra") else None
            if nome and q == "prefeitura" and ib in grupo:
                somas[nome][grupo[ib]] += v
        for nome, s in somas.items():
            self.assertAlmostEqual(sum(s) / 1e9, self.r[nome]["total_bi"], 2)
            for a, b in zip((100 * x / sum(s) for x in s), self.r[nome]["fatia"], strict=True):
                self.assertAlmostEqual(a, b, 2)

    def test_o_que_a_pagina_afirma(self):
        """Se uma carga nova mudar o resultado, o texto da página tem de mudar junto."""
        r = self.r
        self.assertEqual(round(r["emendas"]["fatia"][0]), round(r["escolha"]["fatia"][0]))
        baixo, alto = r["faixa95"]["diferenca"]
        self.assertTrue(baixo < 0 < alto)
        for nome in ("renda mediana", "moradores com até meio salário mínimo", "moradores no Cadastro Único com até meio salário mínimo",
                     "renda declarada no imposto de renda, por morador", "IDHM de 2010", "nosso índice das cidades", "sem as capitais",
                     "sem o Rio Grande do Sul"):
            self.assertLess(abs(r["testes"][nome]["emendas"] - r["testes"][nome]["escolha"]), 2, nome)
        self.assertGreater(r["testes"]["só convênios"]["escolha"], r["emendas"]["fatia"][0] + 3)
        self.assertLess(r["testes"]["só convênios"]["escolha_parecidas"], r["testes"]["só convênios"]["emendas_parecidas"])
        self.assertLess(r["mac"]["escolha_se_contar"], 20)
        self.assertAlmostEqual(sum(r["peso_2025"]["de_cada_100"].values()), 100, 0)


if __name__ == "__main__":
    unittest.main()
