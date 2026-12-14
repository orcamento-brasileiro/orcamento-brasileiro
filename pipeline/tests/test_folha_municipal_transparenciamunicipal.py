"""Robô dos portais transparenciamunicipal.online sem rede: respostas falsas."""

import os
import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparenciamunicipal as tm

DESAFIO = (b'<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title></head><body>'
           b"<script>(function(){window._cf_chl_opt = {cType: 'managed'}})();</script></body></html>")

BARREIROS = {"uf": "PE", "municipio": "Barreiros", "orgao": "camara", "ibge": "2601409",
             "empresa": "outra:transparenciamunicipal.online",
             "link": "https://barreiros.pe.transparenciamunicipal.online/app/pe/barreiros/2/servidores/"
                     "remuneracao-dos-servidores"}


class HttpFalso:
    def __init__(self, status, corpo):
        self.status, self.corpo, self.pedidos = status, corpo, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        return self.status, self.corpo


@mock.patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": ""})
class TestTransparenciaMunicipal(unittest.TestCase):
    def test_desafio_da_cloudflare_vira_sem_consulta(self):
        http = HttpFalso(403, DESAFIO)
        with self.assertRaises(SemConsulta) as c:
            tm.coletar(BARREIROS, 12, http)
        self.assertIn("Cloudflare", str(c.exception))
        self.assertEqual(http.pedidos, [BARREIROS["link"]])   # um pedido só, sem insistir

    def test_bloqueio_da_cloudflare_tambem(self):
        with self.assertRaises(SemConsulta):
            tm.coletar(BARREIROS, 12, HttpFalso(403, b"<title>Attention Required! | Cloudflare</title>"
                                                     b"Sorry, you have been blocked"))

    def test_outro_403_e_erro(self):
        with self.assertRaises(ConnectionError):
            tm.coletar(BARREIROS, 12, HttpFalso(403, b"<h1>Forbidden</h1>"))

    def test_portal_aberto_avisa_que_falta_ensinar_o_robo(self):
        with self.assertRaises(RuntimeError) as c:
            tm.coletar(BARREIROS, 12, HttpFalso(200, b"<html><body>Remunera\xc3\xa7\xc3\xa3o</body></html>"))
        self.assertIn("ainda não sabe lê-lo", str(c.exception))

    def test_link_sem_esquema(self):
        http = HttpFalso(403, DESAFIO)
        with self.assertRaises(SemConsulta):
            tm.coletar(BARREIROS | {"link": "jatoba.pe.transparenciamunicipal.online/app/pe/jatoba/1"}, 12, http)
        self.assertEqual(http.pedidos, ["https://jatoba.pe.transparenciamunicipal.online/app/pe/jatoba/1/servidores/"
                                        "remuneracao-dos-servidores"])

    def test_sem_link(self):
        with self.assertRaises(SemConsulta):
            tm.coletar(BARREIROS | {"link": ""}, 12, HttpFalso(200, b""))


VITORIA = {"uf": "PE", "municipio": "Vitória de Santo Antão", "orgao": "prefeitura", "ibge": "2616407",
           "empresa": "outra:transparenciamunicipal.online",
           "link": "https://vitoriadesantoantao.pe.transparenciamunicipal.online/app/pe/vitoria-de-santo-antao/1/"
                   "servidores/remuneracao-dos-servidores"}


class NavegadorFalso:
    """Faz o papel do BrightData/ChromeReal: `abrir` passa ou é bloqueado; `post` devolve uma folha recortada."""

    def __init__(self, nome, log, bloqueado=False):
        self.nome, self.log, self.bloqueado, self.tokens = nome, log, bloqueado, {}

    def abrir(self, url):
        self.log.append(("abrir", self.nome))
        if self.bloqueado:
            raise ConnectionError(f"a Cloudflare bloqueou o acesso do {self.nome} a este portal: {url}")
        self.tokens = {"_token": "t", "snife": "s"}

    def post(self, params):
        if (params["ano"], params["mes"]) != ("2026", "11"):
            return {"result": True, "dados": []}
        return {"result": True, "dados": [
            {"nome": "FULANO DE TAL", "cargo": "PREFEITO", "total_bruto": "30.000,00", "total_liquido": "22.000,00"},
            {"nome": "BELTRANA", "cargo": "PROFESSOR", "total_bruto": "4.000,00", "total_liquido": "3.500,00"}]}

    def fechar(self):
        self.log.append(("fechar", self.nome))


class TestCaminhos(unittest.TestCase):
    def navegadores(self, log, bloqueia=()):
        return {n: (lambda n=n: NavegadorFalso(n, log, n in bloqueia)) for n in ("brightdata", "chrome")}

    def test_caminhos(self):
        self.assertEqual(tm.caminhos(BARREIROS, ""), [])
        self.assertEqual(tm.caminhos(BARREIROS, "wss://x"), ["brightdata"])
        self.assertEqual(tm.caminhos(VITORIA, ""), ["chrome"])
        self.assertEqual(tm.caminhos(VITORIA, "wss://x"), ["brightdata", "chrome"])

    @mock.patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": "wss://x"})
    def test_chrome_quando_o_bright_data_e_bloqueado(self):
        log = []
        linhas, resumo = tm.coletar(VITORIA, 1, navegadores=self.navegadores(log, bloqueia={"brightdata"}))
        self.assertEqual(log, [("abrir", "brightdata"), ("fechar", "brightdata"), ("abrir", "chrome"),
                               ("fechar", "chrome")])
        self.assertEqual([(li.nome, li.mandato, li.bruto, li.liquido) for li in linhas],
                         [("FULANO DE TAL", "prefeito", 30000.0, 22000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    @mock.patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": "wss://x"})
    def test_orgao_nao_liberado_nao_abre_o_chrome(self):
        log = []
        with self.assertRaises(ConnectionError):
            tm.coletar(BARREIROS, 1, navegadores=self.navegadores(log, bloqueia={"brightdata"}))
        self.assertEqual(log, [("abrir", "brightdata"), ("fechar", "brightdata")])

    @mock.patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": "wss://x"})
    def test_bright_data_que_passa_nao_abre_o_chrome(self):
        log = []
        tm.coletar(VITORIA, 1, navegadores=self.navegadores(log))
        self.assertEqual(log, [("abrir", "brightdata"), ("fechar", "brightdata")])

    @mock.patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": ""})
    def test_sem_bright_data_vai_direto_ao_chrome_no_orgao_liberado(self):
        log = []
        tm.coletar(VITORIA, 1, navegadores=self.navegadores(log))
        self.assertEqual(log, [("abrir", "chrome"), ("fechar", "chrome")])


if __name__ == "__main__":
    unittest.main()
