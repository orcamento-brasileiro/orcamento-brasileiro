"""A análise "as emendas deram certo?" (analise_emendas_impacto.py): os dados guardados, a conta, e se o resultado ainda
sustenta o que a página /analises/emendas-impacto diz."""

from __future__ import annotations

import json
import re
import unittest

import duckdb
import numpy as np

from orcamento_pipeline import analise_emendas_impacto as an


class DadosGuardados(unittest.TestCase):
    def test_so_ha_somas_por_cidade(self):
        """Nenhuma coluna de nome, documento ou conta de quem recebeu."""
        con = duckdb.connect()
        colunas = {arq: {n: t for n, t, *_ in con.execute(f"describe select * from '{arq}'").fetchall()} for arq in (an.EMENDAS, an.CIDADES)}
        self.assertEqual(list(colunas[an.EMENDAS]), ["ibge", "ano", "area", "valor"])
        self.assertNotIn("VARCHAR", colunas[an.CIDADES].values())
        areas = {a for a, in con.execute(f"select distinct area from '{an.EMENDAS}'").fetchall()}
        self.assertEqual(areas, {"saude", "educacao", "obra", "outras", "sem código"})
        self.assertIsNone(re.search(r"\d{8}", an.PAIS.read_text(encoding="utf-8")))

    def test_cada_cidade_e_cada_soma_aparecem_uma_vez(self):
        con = duckdb.connect()
        for arq, chave in ((an.EMENDAS, "(ibge, ano, area)"), (an.CIDADES, "ibge")):
            [(n, chaves)] = con.execute(f"select count(*), count(distinct {chave}) from '{arq}'").fetchall()
            self.assertEqual(n, chaves, arq.name)
        [(sem,)] = con.execute(f"select count(*) from '{an.EMENDAS}' where ibge not in (select ibge from '{an.CIDADES}')").fetchall()
        self.assertEqual(sem, 0)
        [(cidades,)] = con.execute(f"select count(*) from '{an.CIDADES}' where pop_2014 > 0").fetchall()
        self.assertGreater(cidades, 5560)


class Conta(unittest.TestCase):
    def setUp(self):
        s = np.random.default_rng(1)
        self.n = 4000
        self.grupo, self.regiao = s.integers(0, 40, self.n).astype(float), s.integers(0, 300, self.n).astype(float)
        self.controle, self.ruido = s.normal(size=self.n), s.normal(size=self.n)
        self.x = s.normal(size=self.n) + self.controle + self.grupo / 10

    def test_acha_a_diferenca_que_existe(self):
        y = 3 * self.x - 2 * self.controle + 5 * self.grupo + self.ruido
        b, margem, n = an.compara(y, self.x, [self.controle], self.grupo, self.regiao, apara=0)
        self.assertAlmostEqual(b, 3, delta=4 * margem)
        self.assertLess(margem, 0.05)
        self.assertEqual(n, self.n)

    def test_nao_inventa_diferenca_quando_so_o_ponto_de_partida_importa(self):
        y = 2 * self.controle + 5 * self.grupo + self.ruido
        b, margem, _ = an.compara(y, self.x, [self.controle], self.grupo, self.regiao, apara=0)
        self.assertLess(abs(b), 3 * margem)

    def test_bate_com_a_conta_de_livro(self):
        """A mesma regressão com uma coluna para cada grupo, em vez de descontar a média."""
        y = self.x + self.controle + self.grupo + self.ruido
        X = np.column_stack([self.x, self.controle, (self.grupo[:, None] == np.unique(self.grupo)).astype(float)])
        esperado = np.linalg.lstsq(X, y, rcond=None)[0][0]
        self.assertAlmostEqual(an.compara(y, self.x, [self.controle], self.grupo, self.regiao, apara=0)[0], esperado, 8)

    def test_cinco_partes_do_mesmo_tamanho_e_em_ordem(self):
        q = an.em_partes(self.x, self.grupo)
        for g in np.unique(self.grupo):
            i = self.grupo == g
            quantos = [int((q[i] == k).sum()) for k in range(5)]
            self.assertLessEqual(max(quantos) - min(quantos), 2)
            for k in range(4):
                self.assertLessEqual(self.x[i & (q == k)].max(), self.x[i & (q == k + 1)].min())


class Pagina(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b, cls.r = an.Base(), json.loads(an.COPIA.read_text(encoding="utf-8"))

    def test_o_arquivo_publicado_e_o_que_o_comando_calcula(self):
        def perto(a, b, onde=""):
            if isinstance(a, dict):
                self.assertEqual(set(a), set(b), onde)
                for k in a:
                    perto(a[k], b[k], f"{onde}/{k}")
            elif isinstance(a, list):
                self.assertEqual(len(a), len(b), onde)
                for i, (x, y) in enumerate(zip(a, b)):
                    perto(x, y, f"{onde}/{i}")
            elif isinstance(a, float):
                self.assertAlmostEqual(a, b, delta=max(2e-4, abs(b) * 1e-3), msg=onde)
            else:
                self.assertEqual(a, b, onde)
        perto(json.loads(json.dumps(an.calcular(self.b))), self.r)

    def test_os_cinco_grupos_sem_numpy(self):
        """O quadro das cidades pequenas, refeito só com somas em SQL."""
        linhas = duckdb.connect().execute(f"""
            with e as (select ibge, sum(valor) / 6.0 v from '{an.EMENDAS}' where area = 'obra' and ano between 2016 and 2021 group by 1),
                 c as (select ibge, ibge // 100000 uf, rua_antes a, rua_depois - rua_antes g, coalesce(v, 0) / pop_2014 x
                       from '{an.CIDADES}' left join e using (ibge) where pop_2014 < {an.PEQUENA} and rua_antes is not null and rua_depois is not null),
                 d as (select *, ntile(10) over (order by a) ponto from c),
                 q as (select *, ntile(5) over (partition by uf, ponto order by x) k, count(*) over (partition by uf, ponto) n from d)
            select k, avg(g) from q where n >= 5 group by 1 order by 1""").fetchall()
        for (_, ganho), g in zip(linhas, self.r["ruas"]["grupos_ate_20_mil"], strict=True):
            self.assertAlmostEqual(ganho, g["ganho"], delta=0.5)

    def test_a_rua_resiste(self):
        ruas = self.r["ruas"]
        for teste in ("emenda_de_obra", "com_os_outros_dinheiros", "com_os_outros_dinheiros_na_mesma_regiao", "ate_20_mil"):
            self.assertGreater(ruas[teste]["diferenca"], 3 * ruas[teste]["margem"], teste)
        # a emenda de saúde e a que chegou depois do Censo não vêm junto com rua; nas cidades maiores, não dá para saber
        for teste in ("emenda_de_saude", "emenda_de_obra_depois_do_censo", "de_20_a_100_mil", "mais_de_100_mil"):
            self.assertLess(abs(ruas[teste]["diferenca"]), 2 * ruas[teste]["margem"], teste)
        g = [x["ganho"] for x in ruas["grupos_ate_20_mil"]]
        self.assertEqual(max(g), g[4])
        d = ruas["do_menor_ao_maior_ate_20_mil"]
        self.assertAlmostEqual(d["diferenca"], g[4] - g[0], delta=0.11)
        self.assertTrue(4 <= d["diferenca"] <= 5)           # "de 4 a 5 a mais em cada 100"
        self.assertGreater(d["faixa95"][0], 2)
        antes = [x["antes"] for x in ruas["grupos_ate_20_mil"]]
        self.assertLess(max(antes) - min(antes), 2)        # "partiram do mesmo ponto"

    def test_o_resto_nao_resiste(self):
        m = self.r["medidas"]
        sem_melhora = lambda x, sinal=1: self.assertLess(sinal * x["diferenca"], 2 * x["margem"])
        for nome in ("pib", "agua"):
            sem_melhora(m[nome])
        for nome in ("mortalidade", "evitaveis"):           # aqui, melhorar é cair
            sem_melhora(m[nome], -1)
        sem_melhora(m["esgoto"]["na_mesma_regiao"])
        # já vinha assim antes do dinheiro
        for nome in ("consultas", "nota_6a9", "ocupados"):
            antes = m[nome]["antes_do_dinheiro"]
            self.assertGreater(antes["diferenca"], 2 * antes["margem"], nome)
        antes = m["nota_1a5"]["de_2013_a_2015"]
        self.assertGreater(antes["diferenca"], 2 * antes["margem"])

    def test_os_numeros_do_orcamento(self):
        o = self.r["orcamento"]
        anos = {a["ano"]: a for a in o["anos"]}
        self.assertEqual(sorted(anos), list(range(2014, 2026)))
        self.assertGreater(o["total_bi"], 300)
        self.assertEqual(anos[2014]["de_cada_100"], anos[2014]["individuais_de_cada_100"])     # até 2016 só elas têm marca própria
        self.assertGreater(anos[2025]["individuais_de_cada_100"], 2 * anos[2014]["individuais_de_cada_100"])
        self.assertLess(anos[2014]["individuais_pago_no_ano"], 5)
        self.assertGreater(anos[2025]["individuais_pago_no_ano"], 75)
        rep = {a["ano"]: a for a in o["repasses_a_prefeituras"]}
        self.assertAlmostEqual(rep[2017]["emendas_de_cada_100"], 33, delta=4)                   # "cerca de um terço"
        self.assertGreater(rep[2025]["emendas_de_cada_100"], 66.7)                              # "mais de dois terços"
        self.assertGreater(rep[2025]["soma"], rep[2017]["soma"])


if __name__ == "__main__":
    unittest.main()
