"""Robô dos portais transparenciamunicipal.online sem rede: respostas falsas."""

import unittest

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
        self.assertIn("ensinar o robô", str(c.exception))

    def test_link_sem_esquema(self):
        http = HttpFalso(403, DESAFIO)
        with self.assertRaises(SemConsulta):
            tm.coletar(BARREIROS | {"link": "jatoba.pe.transparenciamunicipal.online/app/pe/jatoba/1"}, 12, http)
        self.assertEqual(http.pedidos, ["https://jatoba.pe.transparenciamunicipal.online/app/pe/jatoba/1"])

    def test_sem_link(self):
        with self.assertRaises(SemConsulta):
            tm.coletar(BARREIROS | {"link": ""}, 12, HttpFalso(200, b""))


if __name__ == "__main__":
    unittest.main()
