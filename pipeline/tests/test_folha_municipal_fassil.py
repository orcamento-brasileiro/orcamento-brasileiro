"""Robô da Fassil sem rede: o portal SCPI falso do teste da Fiorilli, com a página inicial e os erros da Fassil."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fassil, fiorilli
from test_folha_municipal_fiorilli import SessaoFalsa

ORGAO = {"uf": "MT", "municipio": "Comodoro", "orgao": "prefeitura", "ibge": "5103304",
         "empresa": "outra:fassilcloud.net",
         "link": "https://pmcomodoro.fassilcloud.net:865/transparencia/?AcessoIndividual=LnkServidores"}


class Fassil(SessaoFalsa):
    """O SCPI falso, que também responde à página inicial (e sabe se ela foi aberta antes da consulta)."""

    def __init__(self, *a, inicial=200, servidores=None, **k):
        super().__init__(*a, **k)
        self.inicial, self.servidores, self.abriu_inicial = inicial, servidores, False

    def pedir(self, url, form=None, tentativas=None, tempo=None, json_=None):
        if url.endswith("/Default.aspx"):
            self.url_final = url
            self.pedidos.append((url, None))
            self.abriu_inicial = True
            return self.inicial, "<html>inicio</html>"
        if url.endswith("Servidores.aspx") and form is None:
            assert self.abriu_inicial, "a página inicial vem antes (sessão)"
            if self.servidores:
                self.url_final = url
                return self.servidores
        return super().pedir(url, form, tentativas, tempo)


def _coletar(sessao, orgao=ORGAO, meses=12):
    f = fassil.FiorilliFassil(fiorilli.base(orgao["link"]), http=sessao)
    return fassil.coletar(orgao, meses, f)


class RoboFassil(unittest.TestCase):
    def test_empresas_e_base(self):
        self.assertEqual(fassil.EMPRESAS, ("outra:fassilcloud.net",))
        self.assertEqual(fiorilli.base(ORGAO["link"]), "https://pmcomodoro.fassilcloud.net:865/transparencia/")
        self.assertEqual(fiorilli.base("https://pmcjmt.fassilcloud.net:879/transparenciacamara/Default.aspx?"
                                       "AcessoIndividual=LnkServidores"),
                         "https://pmcjmt.fassilcloud.net:879/transparenciacamara/")

    def test_coleta_com_o_codigo_da_fiorilli_e_rotulo_fassil(self):
        s = Fassil()
        linhas, resumo = _coletar(s, {**ORGAO, "orgao": "camara"})
        self.assertEqual(s.pedidos[0][0], "https://pmcomodoro.fassilcloud.net:865/transparencia/Default.aspx")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual({x.empresa for x in linhas}, {"fassil"})
        nov = {(x.nome, x.situacao): x for x in linhas if x.competencia == "2026-11"}
        self.assertEqual(sorted(n for n, _ in nov), ["ANA", "BIA", "DUDA", "ENZO", "ENZO", "GIL"])
        self.assertEqual(nov[("ANA", "Folha Mensal - Novembro")].bruto, 8000.0)
        self.assertEqual(nov[("ANA", "Folha Mensal - Novembro")].liquido, 6500.1)
        self.assertEqual(nov[("ENZO", "13º Salário")].bruto, 4000.0)
        self.assertNotIn("CAIO", {x.nome for x in linhas})  # assessor de vereador
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertTrue(all(x.uf == "MT" and x.municipio == "Comodoro" for x in linhas))

    def test_nada_de_cpf_nas_linhas(self):
        linhas, _ = _coletar(Fassil(), {**ORGAO, "orgao": "camara"})
        for x in linhas:
            self.assertNotIn("cpf", {k.lower() for k in vars(x)})

    def test_erro_500_na_consulta_vira_erro(self):
        s = Fassil(servidores=(500, "Erro no tempo de execução"))
        with self.assertRaises(ConnectionError) as c:
            _coletar(s)
        self.assertIn("erro 500", str(c.exception))

    def test_pagina_inicial_fora_do_ar(self):
        with self.assertRaises(ConnectionError):
            _coletar(Fassil(inicial=503))

    def test_sem_a_consulta(self):
        with self.assertRaises(SemConsulta):
            _coletar(Fassil(servidores=(200, "<html>outra coisa</html>")))

    def test_so_a_pagina_de_erro(self):
        class Erro(Fassil):
            def pedir(self, url, form=None, tentativas=None, tempo=None, json_=None):
                st, p = super().pedir(url, form, tentativas, tempo, json_)
                if url.endswith("Servidores.aspx"):
                    self.url_final = url.replace("Servidores.aspx", "Erro.aspx")
                return st, p
        with self.assertRaises(ConnectionError):
            _coletar(Erro())

    def test_robo_e_achado_pelo_comando(self):
        from orcamento_pipeline.folha_municipal.robos import carregar
        self.assertIs(carregar()["fassil"], fassil)


if __name__ == "__main__":
    unittest.main()
