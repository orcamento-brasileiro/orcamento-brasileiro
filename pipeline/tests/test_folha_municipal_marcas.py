"""Marcas de quando não há folha: fora do ar (2 dias), não achamos, sem folha mensal, barreira; sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_marcas
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from orcamento_pipeline.folha_municipal import marcas

BASE = dict(uf="SP", municipio="Cidade Inventada", ibge="3500001", orgao="camara", empresa="falsa",
            link="https://exemplo.invalido/folha")


def orgao(situacao, erro="", **extra):
    return {**BASE, "situacao": situacao, "erro": erro, **extra}


def tentativa(dia, situacao="erro", erro="ConnectionError: x <urlopen error timed out>", bloqueio=""):
    return {"momento": f"{dia}T12:00:00+00:00", "situacao": situacao, "erro": erro, "bloqueio": bloqueio}


class TestForaDoAr(unittest.TestCase):
    def test_nao_respondeu(self):
        self.assertTrue(marcas.nao_respondeu("ConnectionError: o portal não responde na porta 80 (nem sem a porta)"))
        self.assertTrue(marcas.nao_respondeu("ConnectionError: x <urlopen error [Errno 8] nodename nor servname "
                                             "provided, or not known>"))
        self.assertTrue(marcas.nao_respondeu("ConnectionError: o portal só abre a página de erro (Erro.aspx)"))
        # do nosso lado: navegador fechado, proxy, Bright Data, robô lento
        self.assertFalse(marcas.nao_respondeu("TargetClosedError: Frame.evaluate: Target page, context or browser "
                                              "has been closed"))
        self.assertFalse(marcas.nao_respondeu("RuntimeError: não consegui depois de 3 tentativas: page.goto: "
                                              "net::ERR_TUNNEL_CONNECTION_FAILED"))
        self.assertFalse(marcas.nao_respondeu("TimeoutError: o portal passou de 30 min (lento); parei este órgão"))

    def test_dois_dias_diferentes(self):
        o = orgao("erro", "ConnectionError: x timed out")
        um_dia = marcas.marcar(o, [tentativa("2026-12-10"), tentativa("2026-12-10")], None)
        self.assertEqual((um_dia["marca"], um_dia["mostrar"]), ("a-confirmar", "nao"))
        dois = marcas.marcar(o, [tentativa("2026-12-10"), tentativa("2026-12-12")], None)
        self.assertEqual((dois["marca"], dois["mostrar"], dois["datas"]),
                         ("fora-do-ar", "sim", "10/12/2026 e 12/12/2026"))
        self.assertIn("10/12/2026 e 12/12/2026", dois["frase"])

    def test_resposta_no_meio_zera_a_contagem(self):
        o = orgao("erro", "ConnectionError: x timed out")
        t = [tentativa("2026-12-01"), tentativa("2026-12-05", "respondeu", ""), tentativa("2026-12-10")]
        self.assertEqual(marcas.marcar(o, t, None)["marca"], "a-confirmar")

    def test_erro_que_pode_ser_do_robo_nao_vira_fora_do_ar(self):
        o = orgao("erro", "TargetClosedError: Target page, context or browser has been closed")
        t = [tentativa("2026-12-10", erro=o["erro"]), tentativa("2026-12-12", erro=o["erro"])]
        m = marcas.marcar(o, t, None)
        self.assertEqual(m["marca"], "a-confirmar")
        self.assertIn("pode ser do robô", m["motivo"])

    def test_site_do_mapa_que_voltou_vira_nao_avaliado(self):
        o = orgao("fonte-conhecida", empresa="fora-do-ar")
        self.assertEqual(marcas.marcar(o, [], None)["marca"], "a-confirmar")
        m = marcas.marcar(o, [tentativa("2026-12-20", "respondeu", "")], None)
        self.assertEqual((m["marca"], m["mostrar"]), ("nao-avaliado", "sim"))


class TestNaoAchamos(unittest.TestCase):
    def test_sem_link(self):
        for o in (orgao("sem-fonte"), orgao("nao-avaliado"), orgao("fonte-conhecida", empresa="print")):
            m = marcas.marcar(o, [], None)
            self.assertEqual((m["marca"], m["frase"]), ("nao-achamos", "Ainda não achamos a folha deste órgão."))

    def test_robo_nao_achou_a_pagina(self):
        m = marcas.marcar(orgao("sem-consulta", "código do portal Memory não achado no link nem no site do órgão"),
                          [], None)
        self.assertEqual(m["marca"], "nao-achamos")

    def test_nunca_diz_que_nao_existe(self):
        for frase in marcas.FRASES.values():
            self.assertNotIn("não existe", frase)
            self.assertNotIn("não publica", frase)

    def test_sem_robo(self):
        self.assertEqual(marcas.marcar(orgao("fonte-conhecida", empresa="site-proprio"), [], None)["marca"],
                         "nao-avaliado")
        m = marcas.marcar(orgao("sem-consulta", "versão nova do Portal Fácil (Next.js), ainda sem robô"), [], None)
        self.assertEqual(m["marca"], "nao-avaliado")


class TestSemFolhaMensal(unittest.TestCase):
    ERRO = "a folha de pagamento do portal está vazia (nenhum mês publicado)"

    def test_so_vai_ao_site_depois_da_busca_a_mao(self):
        m = marcas.marcar(orgao("sem-consulta", self.ERRO), [], None)
        self.assertEqual((m["marca"], m["mostrar"]), ("sem-folha-mensal", "nao"))
        busca = {"achou": "nao", "data": "21/12/2026"}
        m = marcas.marcar(orgao("sem-consulta", self.ERRO), [], busca)
        self.assertEqual(m["mostrar"], "sim")
        self.assertTrue(m["frase"].endswith("(busca à mão em 21/12/2026)."))

    def test_busca_a_mao_que_achou(self):
        busca = {"achou": "sim", "data": "21/12/2026", "link": "https://exemplo.invalido/achada"}
        m = marcas.marcar(orgao("sem-consulta", self.ERRO), [], busca)
        self.assertEqual(m["marca"], "nao-avaliado")
        self.assertIn("achada", m["motivo"])


class TestBarreira(unittest.TestCase):
    def test_barreira_sem_folha(self):
        m = marcas.marcar(orgao("sem-consulta", "a Cloudflare pede verificação de navegador (403 'Just a moment')"),
                          [], None)
        self.assertEqual((m["marca"], m["barreira"]), ("barreira", "anti-robo"))
        self.assertEqual(m["frase"], "O portal bloqueia programas que leem a página antes de mostrar a folha.")

    def test_coletado_com_barreira_declarada(self):
        robo = SimpleNamespace(BARREIRA={"camara": "cpf"})
        m = marcas.marcar(orgao("coletado"), [], None, robo)
        self.assertEqual((m["marca"], m["barreira"], m["mostrar"]), ("", "cpf", "sim"))
        self.assertEqual(marcas.marcar(orgao("coletado"), [], None)["barreira"], "")

    def test_barreira_da_tentativa_e_fora_do_ar_por_rede(self):
        # erro de rede num portal com barreira: conta como fora do ar, e a barreira continua anotada
        o = orgao("erro", "ConnectionError: x timed out")
        t = [tentativa("2026-12-10", bloqueio="captcha"), tentativa("2026-12-12", bloqueio="captcha")]
        m = marcas.marcar(o, t, None)
        self.assertEqual((m["marca"], m["barreira"]), ("fora-do-ar", "captcha"))


if __name__ == "__main__":
    unittest.main()
