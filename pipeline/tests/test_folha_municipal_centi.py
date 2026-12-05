"""Robô da Centi sem rede: páginas falsas da tela de remuneração."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import centi

COM_CAPTCHA = """<form id="form-table" autocomplete="off" novalidate>
<select id="idorgao" name="idorgao"><option value="11" selected>CAMARA</option></select>
<script src="https://js.hcaptcha.com/1/api.js" async defer></script>
<div class="h-captcha" data-sitekey="x" data-callback="onCaptchaSuccess"></div>
<input type="submit" value="Pesquisar"></form>"""

SEM_CAPTCHA = '<form id="form-table" novalidate><input type="submit" value="Pesquisar"></form>'

ORGAO = {"uf": "GO", "municipio": "Cachoeira Dourada", "orgao": "camara", "ibge": "5204250",
         "empresa": "outra:centi.com.br",
         "link": "https://cachoeiradourada.centi.com.br/servidor/remuneracao?idorgao=11"}


class HttpFalso:
    def __init__(self, status, pagina=""):
        self.status, self.pagina, self.pedidos = status, pagina, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert corpo is None, "o robô só lê a tela, não manda busca"
        self.pedidos.append(url)
        return self.status, self.pagina.encode()


class TestCenti(unittest.TestCase):
    def test_link(self):
        self.assertEqual(centi.ler_link(ORGAO["link"]),
                         "https://cachoeiradourada.centi.com.br/servidor/remuneracao?idorgao=11")
        self.assertEqual(centi.ler_link("http://altoboavista.centi.com.br/"),
                         "https://altoboavista.centi.com.br/servidor/remuneracao")
        with self.assertRaises(SemConsulta):
            centi.ler_link("https://www.camaravicentinopolis.go.gov.br/transparencia")

    def test_captcha_vira_sem_consulta(self):
        h = HttpFalso(200, COM_CAPTCHA)
        with self.assertRaisesRegex(SemConsulta, "hCaptcha"):
            centi.coletar(ORGAO, 12, http=h)
        self.assertEqual(h.pedidos, [centi.ler_link(ORGAO["link"])])   # um pedido só, sem busca

    def test_404_vira_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            centi.coletar(ORGAO, 12, http=HttpFalso(404, "Erro 404"))

    def test_500_vira_erro(self):
        with self.assertRaises(ConnectionError):
            centi.coletar(ORGAO, 12, http=HttpFalso(500))

    def test_sem_formulario(self):
        with self.assertRaisesRegex(SemConsulta, "formulário"):
            centi.coletar(ORGAO, 12, http=HttpFalso(200, "<html>início</html>"))

    def test_sem_captcha_pede_revisao(self):
        with self.assertRaisesRegex(RuntimeError, "rever o robô"):
            centi.coletar(ORGAO, 12, http=HttpFalso(200, SEM_CAPTCHA))


if __name__ == "__main__":
    unittest.main()
