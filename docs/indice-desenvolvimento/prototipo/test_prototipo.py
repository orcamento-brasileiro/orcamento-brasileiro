"""Testes do protótipo. pipeline/.venv/bin/python -m unittest discover -s docs/indice-desenvolvimento/prototipo"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import calculo as c  # noqa: E402
import cobertura as cob  # noqa: E402
import dados as d  # noqa: E402
import dimensoes as dim  # noqa: E402



class Prototipo(unittest.TestCase):
    def test_faixa_idade_do_sim(self):
        assert d.faixa_idade("010") == 0      # 10 minutos
        assert d.faixa_idade("211") == 0      # 11 dias
        assert d.faixa_idade("311") == 0      # 11 meses
        assert d.faixa_idade("400") == 0      # menos de 1 ano, em anos
        assert d.faixa_idade("401") == 1
        assert d.faixa_idade("404") == 1
        assert d.faixa_idade("405") == 2
        assert d.faixa_idade("434") == 7      # 30 a 34
        assert d.faixa_idade("469") == 14     # 65 a 69
        assert d.faixa_idade("479") == 16
        assert d.faixa_idade("480") == 17
        assert d.faixa_idade("499") == 17
        assert d.faixa_idade("501") == 17     # 101 anos
        assert d.faixa_idade("999") is None
        assert d.faixa_idade("") is None

    def test_grupo_de_causa(self):
        assert d.grupo("I219") == "dcnt"
        assert d.grupo("C509") == "dcnt"
        assert d.grupo("C97") == "dcnt"
        assert d.grupo("D00") is None         # carcinoma in situ fica fora
        assert d.grupo("J449") == "dcnt"
        assert d.grupo("J189") is None        # pneumonia não é crônica
        assert d.grupo("E119") == "dcnt"
        assert d.grupo("X954") == "homicidio"
        assert d.grupo("Y09") == "homicidio"
        assert d.grupo("Y350") == "homicidio"
        assert d.grupo("Y10") == "indeterminada"   # repartida depois entre as mortes violentas
        assert d.grupo("X700") == "suicidio" and d.grupo("Y870") == "suicidio" and d.grupo("Y871") is None
        assert d.grupo("W019") == "acidente" and d.grupo("X59") == "acidente"
        assert d.grupo("V031") == "transito"
        assert d.grupo("V950") == "acidente"  # aéreo: não é trânsito
        assert d.grupo("R99") == "maldefinida"

    def test_faixas_do_censo_somam_o_total(self):
        cats = {d.MENOS_1: 10, d.ZERO_A_4: 50, 107453: 30, 111286: 20, 93099: 8, 93100: 2, 6653: 1}
        cats.update({c_: 40 for c_ in d.QUINQUENIOS if c_})
        f = d.faixas(cats, 2010)
        assert len(f) == 18
        assert f[0] == 10 and f[1] == 40 and f[4] == 50 and f[17] == 11
        assert sum(f) == 50 + 50 + 40 * 14 + 11

    def test_esperanca_de_vida_com_mortalidade_constante(self):
        """Com a mesma taxa m em todas as idades, a esperança de vida é perto de 1/m."""
        for m in (0.01, 0.02, 0.05):
            e0 = c.esperanca_vida(np.full((1, 18), m))[0]
            assert abs(e0 - 1 / m) / (1 / m) < 0.02, (m, e0)

    def test_esperanca_de_vida_do_brasil_plausivel(self):
        """Taxas aproximadas do Brasil (por faixa) dão uma esperança de vida entre 74 e 78 anos."""
        m = np.array([0.0125, 0.0004, 0.0002, 0.0003, 0.0010, 0.0015, 0.0017, 0.0019, 0.0024, 0.0032, 0.0045,
                      0.0064, 0.0092, 0.013, 0.019, 0.028, 0.043, 0.11])
        assert 74 < c.esperanca_vida(m[None])[0] < 78

    def test_suavizacao_puxa_cidade_pequena_para_a_regiao(self):
        reg = np.array([0, 0, 0, 0])
        pop = np.array([1_000_000.0, 1_000_000.0, 1_000_000.0, 500.0])
        obit = np.array([1000.0, 1200.0, 800.0, 5.0])     # a pequena tem taxa bruta 10x maior
        r = c.suavizar(obit, pop, reg)
        media = obit.sum() / pop.sum()
        assert abs(r[3] - media) < abs(obit[3] / pop[3] - media) * 0.2   # foi para perto da média
        assert abs(r[0] - obit[0] / pop[0]) < 2e-5                       # a grande quase não muda

    def test_suavizacao_sem_variacao_real_vai_toda_para_a_media(self):
        reg = np.zeros(5, dtype=int)
        pop = np.full(5, 1000.0)
        obit = np.full(5, 10.0)
        assert np.allclose(c.suavizar(obit, pop, reg), 0.01)

    def test_nota_entre_piso_e_meta(self):
        piso, meta = c.PISO_META["e0"]
        assert c.nota(np.array([piso - 1]), "e0")[0] == 0
        assert c.nota(np.array([meta]), "e0")[0] == 1
        assert c.nota(np.array([meta + 10]), "e0")[0] == 1
        assert abs(c.nota(np.array([(piso + meta) / 2]), "e0")[0] - 0.5) < 1e-9
        piso, meta = c.PISO_META["homicidio"]
        assert c.nota(np.array([0.0]), "homicidio")[0] == 1    # quanto menos, melhor
        assert abs(c.nota(np.array([(piso + meta) / 2]), "homicidio")[0] - 0.5) < 1e-9

    def test_cobertura_recupera_o_registro_de_uma_populacao_inventada(self):
        """População estável (crescimento 1,5% ao ano, mortalidade de Gompertz), dois censos com 12 anos entre eles
        e só 80% dos óbitos registrados: o crescimento balanceado deve achar perto de 80%."""
        x = np.arange(0, 111) + 0.5
        mu = 0.0002 + 0.00003 * np.exp(0.095 * x)
        sobrev = np.exp(-(np.concatenate([[0], np.cumsum(mu)[:-1]]) + mu / 2))   # até o meio de cada idade
        r, t = 0.015, 12.0
        base = 1e6 * sobrev * np.exp(-r * x)
        anos = np.linspace(0, t, 1201)
        n1, n2 = base, base * np.exp(r * t)
        d = sum(mu * base * np.exp(r * a) for a in anos) * (t / len(anos))

        def agrupar(v):
            g = [v[i:i + 5].sum() for i in range(0, 80, 5)]
            return np.array(g + [v[80:].sum()])

        cobert, k = cob.ggb(agrupar(n1), agrupar(n2), 0.8 * agrupar(d), t)
        assert abs(cobert - 0.8) < 0.03, cobert
        assert abs(k - 1) < 0.02, k

    def test_redistribui_mal_definidas_na_proporcao(self):
        o = np.zeros((5, 1, 18))
        o[0, 0, 10] = 100      # todos os óbitos da faixa
        o[4, 0, 10] = 20       # 20 de causa mal definida
        f = c.redistribuir_mal_definidas(o)
        assert abs(f[0, 10] - 1.25) < 1e-9          # 100 / 80
        assert f[0, 0] == 1                          # faixa sem óbitos não muda

    def test_registro_ruim(self):
        """Cidade 0: normal. Cidade 1: região com cobertura de 60%. Cidade 2: metade da mortalidade do estado,
        com óbitos suficientes para não ser acaso, numa região com 85% de cobertura. Cidade 3: pequena, mortalidade
        baixa mas compatível com acaso. Cidade 4: como a 2, mas numa região com 95% de cobertura (morre-se menos
        de verdade)."""
        p = np.full((5, 18), 10000.0)
        p[3] = 100.0
        o = np.zeros((5, 5, 18))
        o[0, :3] = 50.0
        o[0, 2] = 25.0
        o[0, 3] = 0.3
        o[0, 4] = 25.0
        mun = [{"uf": "XX"}] * 5
        ruim, motivos = c.registro_ruim(o, p, mun, np.array([0.95, 0.60, 0.85, 0.95, 0.95]))
        assert list(ruim) == [False, True, True, False, False], motivos
        assert "cobertura" in motivos[1] and "abaixo" in motivos[2]

    def test_vacinas_entra_na_saude_onde_houver(self):
        """Cidade 0 com cobertura na meta (95%), cidade 1 sem dado: a 1 fica com a média das outras quatro notas."""
        meio = lambda k: np.full(2, sum(dim.PISO_META[k]) / 2)       # nota 0,5 em cada uma das quatro
        t = {"m": np.full((2, 18), 0.01), "md": np.full((2, 8), 0.002), "hom": np.zeros(2), "tra": np.zeros(2),
             "mi": meio("mort_infantil") / 1000, "pn": meio("prenatal_inadequado"), "ad": meio("maes_ate_19"),
             "ic": meio("icsap")}
        sem = c.de_taxas(t, np.full(8, 1 / 8))
        com = c.de_taxas(t, np.full(8, 1 / 8), vacinas=np.array([95.0, np.nan]))
        assert abs(sem["saude"][0] - 0.5) < 1e-9
        assert abs(com["saude"][0] - (0.5 * 4 + 1) / 5) < 1e-9
        assert abs(com["saude"][1] - 0.5) < 1e-9

    def test_vacinas_so_pela_residencia(self):
        """O ano do TabNet (local de aplicação) não entra; cada vacina é presa em 100% antes da média."""
        import tempfile
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "vacinas.csv").write_text(
                "ibge,ano,vacina,cobertura,doses,populacao_alvo,fonte\n"
                "1,2022,penta,40,,,tabnet\n"
                "1,2023,penta,120,12,10,microdados-rnds\n1,2023,polio,80,8,10,microdados-rnds\n")
            antes, dim.SAIDA = dim.SAIDA, Path(pasta)
            try:
                v = dim.carregar_vacinas([{"ibge": "1"}])
            finally:
                dim.SAIDA = antes
        assert np.isnan(v[0, 2022 - dim.ANOS[0]])
        assert abs(v[0, 2023 - dim.ANOS[0]] - 90.0) < 1e-9
        assert abs(dim.vacinas_janela(v, 2024)[0] - 90.0) < 1e-9

    def test_infraestrutura_nove_notas(self):
        """Cidade 0 tem tudo na meta; cidade 1 tudo no piso; cidade 2 sem nascidos e sem resposta sobre cultura (fica
        com as outras sete)."""
        a = len(dim.ANOS)
        t = 2024 - dim.ANOS[0]
        meta = {k: dim.PISO_META[k][1] for k in dim.CENSO_INFRA}
        piso = {k: dim.PISO_META[k][0] for k in dim.CENSO_INFRA}
        inf = {k: np.tile([[meta[k]], [piso[k]], [meta[k]]], (1, a)) for k in dim.CENSO_INFRA}
        meio = lambda k: sum(dim.PISO_META[k]) / 2  # metade do caminho entre piso e meta: nota 0,5
        for k in ("banda_larga", "sinal_4g"):
            inf[k] = np.tile([[dim.PISO_META[k][1]], [dim.PISO_META[k][0]], [dim.PISO_META[k][1]]], (1, a))
        lp, lm = dim.PISO_META["parto_longe"]
        inf["nascidos"] = np.tile([[100.0], [100.0], [0.0]], (1, a))
        inf["longe"] = np.tile([[100 * lm], [100 * lp], [0.0]], (1, a))
        inf["cultura"] = np.tile([[dim.PISO_META["cultura"][1]], [dim.PISO_META["cultura"][0]], [np.nan]], (1, a))
        nota, v = dim.infraestrutura_dimensao(inf, 2024)
        assert np.allclose(nota, [1.0, 0.0, 1.0]), nota
        assert abs(v["parto_longe"][1] - lp) < 1e-9 and np.isnan(v["parto_longe"][2])
        inf["longe"][0, t - 2:t + 1] = 100 * meio("parto_longe")
        nota, _ = dim.infraestrutura_dimensao(inf, 2024)
        assert abs(nota[0] - (8 + 0.5) / 9) < 1e-9
        inf["aperto"][0, :] = meio("aperto")          # a casa vale (1 + 0,5) / 2
        nota, v = dim.infraestrutura_dimensao(inf, 2024)
        assert abs(v["casa"][0] - 0.75) < 1e-9 and abs(nota[0] - (7 + 0.5 + 0.75) / 9) < 1e-9
        inf["trajeto_longo"][0, :] = meio("trajeto_longo")
        nota, _ = dim.infraestrutura_dimensao(inf, 2024)
        assert abs(nota[0] - (6 + 0.5 + 0.75 + 0.5) / 9) < 1e-9
        cp, cm = dim.PISO_META["cultura"]             # a média da janela fica no meio do caminho: nota 0,5
        inf["cultura"][0, t - 2:t + 1] = [cm, cp, meio("cultura")]
        nota, v = dim.infraestrutura_dimensao(inf, 2024)
        assert abs(v["cultura"][0] - meio("cultura")) < 1e-9 and abs(nota[0] - (5 + 0.5 + 0.75 + 0.5 + 0.5) / 9) < 1e-9

    def test_arvore_entra_na_rua(self):
        """A arborização é a quinta parte da nota de rua."""
        a = len(dim.ANOS)
        inf = {k: np.full((1, a), dim.PISO_META[k][1]) for k in dim.CENSO_INFRA}
        inf["arvore"][:] = dim.PISO_META["arvore"][0]
        for k in ("banda_larga", "sinal_4g", "nascidos", "longe"):
            inf[k] = np.full((1, a), np.nan)
        _, v = dim.infraestrutura_dimensao(inf, 2024)
        assert abs(v["rua"][0] - 0.8) < 1e-9

    def test_creche_sobre_criancas_de_0_a_3(self):
        """Crianças de 0 a 3 = menores de 1 ano + 3/4 da faixa de 1 a 4; a taxa não passa de 1."""
        a = len(dim.ANOS)
        pop = np.zeros((2, a, 18)); pop[:, :, 0] = 25.0; pop[:, :, 1] = 100.0      # 25 + 75 = 100 crianças
        mat = np.tile([[40.0], [130.0]], (1, a))
        assert np.allclose(dim.creche_janela(mat, pop, 2024), [0.40, 1.0])
        piso, meta = dim.PISO_META["creche"]
        assert abs(dim.nota(np.array([(piso + meta) / 2]), "creche")[0] - 0.5) < 1e-9

    def test_indeterminadas_repartidas_pela_proporcao_do_estado(self):
        """No estado, homicídio:suicídio:trânsito:acidente = 2:1:1:0 na faixa; 8 indeterminadas viram 4, 2, 2, 0."""
        o = np.zeros((len(c.GRUPOS), 2, c.K))
        g = c.GRUPOS.index
        o[g("homicidio"), 0, 5], o[g("suicidio"), 1, 5], o[g("transito"), 1, 5] = 2, 1, 1
        o[g("indeterminada"), 0, 5] = 8
        r = c.redistribuir_indeterminadas(o, np.array([0, 0]))
        assert np.allclose([r[g("homicidio"), 0, 5], r[g("suicidio"), 0, 5], r[g("transito"), 0, 5],
                            r[g("acidente"), 0, 5]], [2 + 4, 2, 2, 0])
        assert r[g("homicidio")].sum() + r[g("suicidio")].sum() + r[g("transito")].sum() == 4 + 8

    def test_suicidio_entra_na_saude(self):
        """Com a taxa de suicídio, a saúde passa a ser a média de mais uma nota."""
        n = 1
        t = {"m": np.full((n, 18), 0.01), "md": np.full((n, 8), 0.001), "hom": np.zeros(n), "tra": np.zeros(n),
             "mi": np.zeros(n), "pn": np.zeros(n), "ad": np.zeros(n), "ic": np.zeros(n)}
        padrao = np.full(8, 1 / 8)
        sem = c.de_taxas(t, padrao)["saude"][0]
        meio = sum(c.PISO_META["suicidio"]) / 2                                    # por 100 mil: nota 0,5
        t["sui"] = np.full(n, meio * 1e-5)
        com = c.de_taxas(t, padrao)
        assert abs(com["suicidio"][0] - meio) < 1e-9
        notas_antes = 4
        assert abs(com["saude"][0] - (sem * notas_antes + 0.5) / (notas_antes + 1)) < 1e-9

    def test_projecao_do_ibge_e_a_de_2024(self):
        """A calibração usa a revisão de 2024: 27 estados, 2015 a 2024, com a queda da covid em 2021."""
        if not c.PROJECAO.exists():
            self.skipTest("sem a projeção baixada")
        o = c.oficial_uf()
        ufs = {u for u, _ in o}
        assert len(ufs) == 27 and all((u, a) in o for u in ufs for a in range(2015, 2025))
        assert all(68 < o[(u, a)] < 82 for u in ufs for a in range(2015, 2025))
        assert sum(o[(u, 2021)] < o[(u, 2019)] for u in ufs) == 27

    def test_calibracao_pega_o_pior_entre_cidades_e_pessoas(self):
        """Piso: o pior entre o 1º percentil das cidades e o das pessoas; meta: a oficial, se houver."""
        import calibra
        # 100 cidades pequenas com trajeto de 0% a 9,9%; uma metrópole com 40% e muita gente
        linhas = [{"habitantes": "1000", "trajeto_longo": str(i / 1000), "agua": "0.5"} for i in range(100)]
        linhas.append({"habitantes": "1000000", "trajeto_longo": "0.40", "agua": "0.5"})
        for l in linhas:
            for k in list(c.PISO_META) + list(dim.PISO_META):
                l.setdefault(k, "")
        pm = calibra.propor(linhas)
        assert pm["trajeto_longo"][0] == 0.40       # pelas cidades seria 0,10: a metrópole ficaria no zero
        assert pm["trajeto_longo"][1] == 0.0
        assert pm["agua"][1] == 0.99                # a meta do Marco do Saneamento, não o 99º percentil
        assert calibra.arredonda("homicidio", 85.6) == 86.0 and calibra.arredonda("homicidio", 4.66) == 4.7
        assert calibra.arredonda("agua", 0.3349) == 0.33

    def test_superior_entra_na_educacao(self):
        """O superior completo vem do Censo, ligado ano a ano, e vira uma nota a mais da educação."""
        ej = {"nota_ai": np.array([dim.PISO_META["nota_ai"][1]]),           # nota 1
              "superior": np.array([sum(dim.PISO_META["superior"]) / 2])}   # nota 0,5
        d, notas = dim.educacao_dimensao(ej)
        assert abs(notas["superior"][0] - 0.5) < 1e-9 and abs(d[0] - 0.75) < 1e-9

    def test_emprego_medido_no_arranjo(self):
        """Duas cidades no mesmo arranjo somam empregos e adultos; a de fora fica com o próprio número."""
        a = len(dim.ANOS)
        pop = np.zeros((3, a, 18)); pop[:, :, 4] = 100.0           # 100 adultos por cidade, todo ano
        r = {"pobreza_pessoas": np.full((3, a), 10.0), "vinculos": np.tile([[150.0], [0.0], [30.0]], (1, a)),
             "massa_real": np.tile([[1000.0], [0.0], [100.0]], (1, a))}
        _, v = dim.renda_dimensao(r, pop, 2024, np.array([0, 0, 1]))
        assert np.allclose(v["emprego_formal"], [0.75, 0.75, 0.30]) and np.allclose(v["massa_salarial"], [5, 5, 1])
        _, v = dim.renda_dimensao(r, pop, 2024)                      # sem arranjo: cada cidade a sua
        assert np.allclose(v["emprego_formal"], [1.5, 0.0, 0.3])

    def test_censo_ligado_de_2010_a_2022(self):
        """Linha reta entre os Censos, 2022 parado depois; sem 2010, o valor de 2022 em todos os anos."""
        v = dim.interpolar(np.array([0.40, np.nan]), np.array([0.70, 0.90]))
        ano = lambda y: y - dim.ANOS[0]
        assert abs(v[0, ano(2016)] - 0.55) < 1e-9          # metade do caminho: 6 de 12 anos
        assert abs(v[0, ano(2022)] - 0.70) < 1e-9 and abs(v[0, ano(2024)] - 0.70) < 1e-9
        assert np.allclose(v[1], 0.90)

    def test_infraestrutura_entra_no_indice(self):
        t = {"m": np.full((1, 18), 0.01), "md": np.full((1, 8), 0.002), "hom": np.zeros(1), "tra": np.zeros(1)}
        sem = c.de_taxas(t, np.full(8, 1 / 8))
        com = c.de_taxas(t, np.full(8, 1 / 8), infraestrutura=np.array([0.25]))
        assert abs(com["indice"][0] - (sem["vida_longa"][0] * sem["seguranca"][0] * 0.25) ** (1 / 3)) < 1e-9

    def test_mortes_trocadas_entre_vizinhas(self):
        """Mesma região, cobertura boa. Cidade 0: polo, mortalidade 1,5 vez a da região e 40% das mortes nos
        hospitais de fora. Cidade 1: sem hospital, 70% das mortes fora e metade da mortalidade da região.
        Cidade 2: normal. Cidade 3: mortalidade alta, mas os hospitais só atendem moradores (alta de verdade)."""
        p = np.full((4, 18), 10000.0)
        o = np.zeros((6, 4, 18))
        o[0, 0], o[0, 1], o[0, 2], o[0, 3] = 30.0, 10.0, 20.0, 30.0
        o[5, 1] = 7.0                                    # 70% dos óbitos da cidade 1 em outra cidade
        hosp = np.array([[500, 200], [0, 0], [300, 30], [500, 20]], dtype=float)
        mun = [{"uf": "XX"}] * 4
        reg = np.zeros(4, dtype=int)
        ruim, motivos = c.registro_ruim(o, p, mun, np.full(4, 0.95), reg, hosp)
        assert list(ruim) == [True, True, False, False], motivos
        assert "hospitais daqui" in motivos[0] and "outra cidade" in motivos[1]

    def test_cidade_com_registro_ruim_usa_a_regiao(self):
        reg = np.array([0, 0])
        p = np.full((2, 18), 1e5)
        m = np.full((2, 18), 0.01)
        m[1] = 0.001                                 # a cidade 1 registra pouco
        t = {"m": m, "md": m[:, c.DCNT], "hom": np.zeros(2), "tra": np.zeros(2),
             "m_reg": np.full((1, 18), 0.01), "md_reg": np.full((1, 8), 0.01)}
        sem = c.de_taxas(t, np.full(8, 1 / 8))
        com = c.de_taxas(t, np.full(8, 1 / 8), np.array([False, True]), reg)
        assert sem["e0"][1] > sem["e0"][0] + 10
        assert abs(com["e0"][1] - com["e0"][0]) < 1e-9

    def test_educacao_janela(self):
        """Saeb: a edição mais recente da janela; os outros: a média dos anos que existem."""
        nan = np.nan
        e = {k: np.full((2, 11), nan) for k in dim.EDUCACAO}
        e["nota_ai"][0, [0, 2]] = [5.0, 6.0]          # 2015 e 2017
        e["tdi_fun"][0, [1, 2]] = [20.0, 10.0]        # 2016 e 2017
        j = dim.educacao_janela(e, 2017)
        assert j["nota_ai"][0] == 6.0
        assert j["tdi_fun"][0] == 15.0
        assert np.isnan(j["nota_ai"][1]) and np.isnan(j["tdi_fun"][1])
        dimensao, _ = dim.educacao_dimensao(j)
        esperado = (dim.nota(np.array([6.0]), "nota_ai")[0] + dim.nota(np.array([15.0]), "tdi_fun")[0]) / 2
        assert abs(dimensao[0] - esperado) < 1e-9
        assert np.isnan(dimensao[1])                   # sem nenhum indicador: sem nota

    def test_nota_em_log(self):
        """Massa salarial: a meio caminho em log entre piso e meta (média geométrica) vale 0,5."""
        piso, meta = dim.PISO_META["massa_salarial"]
        x = np.array([piso, (piso * meta) ** 0.5, meta, meta * 10, 0.0])
        assert np.allclose(dim.nota(x, "massa_salarial"), [0, 0.5, 1, 1, 0])

    def test_renda_dimensao(self):
        """Pobreza sobre a população total; emprego sobre a de 15 anos ou mais; sem RAIS, só a pobreza."""
        n, a = 1, len(dim.ANOS)
        pop = np.zeros((n, a, 18))
        pop[:, :, 0:4] = 25.0       # 100 pessoas de 0 a 14 anos
        pop[:, :, 4:] = 300.0 / 14  # 300 de 15 anos ou mais (faixas 4 a 17)
        r = {k: np.full((n, a), np.nan) for k in ("pobreza_pessoas", "vinculos", "massa_real")}
        r["pobreza_pessoas"][:] = 200.0
        d, v = dim.renda_dimensao(r, pop, 2024)
        assert abs(v["pobreza"][0] - 0.5) < 1e-9
        assert np.isnan(v["emprego_formal"][0])
        assert abs(d[0] - dim.nota(np.array([0.5]), "pobreza")[0]) < 1e-9
        r["vinculos"][:] = 75.0
        d, v = dim.renda_dimensao(r, pop, 2024)
        assert abs(v["emprego_formal"][0] - 0.25) < 1e-9

    def test_trabalho_formal_e_uma_nota_so(self):
        """Renda = média de pobreza e trabalho formal; trabalho formal = média de emprego e massa salarial."""
        a = len(dim.ANOS)
        pop = np.zeros((1, a, 18)); pop[:, :, 4] = 100.0
        r = {"pobreza_pessoas": np.full((1, a), np.nan), "vinculos": np.full((1, a), np.nan),
             "massa_real": np.full((1, a), np.nan)}
        piso, meta = dim.PISO_META["pobreza"]; r["pobreza_pessoas"][:] = 100 * (piso + meta) / 2   # nota 0,5
        piso, meta = dim.PISO_META["emprego_formal"]; r["vinculos"][:] = 100 * meta                # nota 1
        r["massa_real"][:] = 0.0                                                                    # nota 0
        d, _ = dim.renda_dimensao(r, pop, 2024)
        assert abs(d[0] - 0.5) < 1e-9          # (0,5 + (1 + 0)/2) / 2; com três notas iguais seria 0,5 também
        r["massa_real"][:] = 1e6                                                                    # nota 1
        d, _ = dim.renda_dimensao(r, pop, 2024)
        assert abs(d[0] - 0.75) < 1e-9         # (0,5 + 1) / 2; com três notas seria 0,833

    def test_media_geometrica_usa_as_dimensoes_que_existem(self):
        r = c.media_geometrica([np.array([0.25, 0.5]), np.array([1.0, np.nan])])
        assert abs(r[0] - 0.5) < 1e-9 and abs(r[1] - 0.5) < 1e-9
        assert abs(c.media_geometrica([np.array([0.0]), np.array([1.0])])[0] - 0.1) < 1e-9   # piso 0,01

    def test_posicao(self):
        assert list(c.posicao(np.array([0.3, 0.9, 0.5]))) == [3, 1, 2]


if __name__ == "__main__":
    unittest.main()
