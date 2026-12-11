"""Robô da Centi sem rede: páginas e tabelas falsas da tela de remuneração."""

import os
import unittest
from datetime import date
from unittest.mock import patch

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import centi

COM_CAPTCHA = """<form id="form-table" autocomplete="off" novalidate>
<select id="idorgao" name="idorgao"><option value="11" selected>CAMARA</option></select>
<script src="https://js.hcaptcha.com/1/api.js" async defer></script>
<div class="h-captcha" data-sitekey="x" data-callback="onCaptchaSuccess"></div>
<input type="submit" value="Pesquisar"></form>"""

SEM_CAPTCHA = '<form id="form-table" novalidate><input type="submit" value="Pesquisar"></form>'

TABELA = """<table data-url="servidor/remuneracao" data-result="3">
<thead><tr>
<th>Nome</th><th>Cargo</th><th>Remuneração bruta</th><th>Remuneração líquida</th>
</tr></thead><tbody>
<tr><td>FULANO DE TAL</td><td>PREFEITO</td><td>R$ 18.000,00</td><td>R$ 13.000,50</td></tr>
<tr><td>BELTRANA</td><td>SECRETÁRIA DE SAÚDE</td><td>R$ 9.000,00</td><td>R$ 7.000,00</td></tr>
<tr><td>VEREADORA SILVA</td><td>VEREADORA</td><td>6.000,00</td><td>5.000,00</td></tr>
</tbody></table>"""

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

    @patch.dict(os.environ, {}, clear=False)
    def test_captcha_sem_solucionador_vira_sem_consulta(self):
        os.environ.pop("CAPSOLVER_API_KEY", None)
        os.environ.pop("CENTI_HCAPTCHA_TOKEN", None)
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

    def test_idorgao(self):
        self.assertEqual(centi._idorgao(ORGAO["link"], COM_CAPTCHA), "11")
        self.assertEqual(centi._idorgao("https://x.centi.com.br/servidor/remuneracao",
                                        '<select id="idorgao"><option value="7">A</option></select>'), "7")

    def test_tabela(self):
        regs = centi.tabela(TABELA)
        self.assertEqual([r["cargo"] for r in regs], ["PREFEITO", "SECRETÁRIA DE SAÚDE", "VEREADORA"])
        self.assertEqual(regs[0], {"nome": "FULANO DE TAL", "cargo": "PREFEITO",
                                   "bruto": 18000.0, "liquido": 13000.5})
        self.assertEqual(regs[2]["bruto"], 6000.0)

    def test_sem_tabela(self):
        self.assertEqual(centi.tabela("<div>Nenhum resultado encontrado.</div>"), [])

    @patch.dict(os.environ, {"CENTI_HCAPTCHA_TOKEN": "tok"}, clear=False)
    def test_coleta_com_token(self):
        meses = 2

        def post(url, dados, token, prazo=60):
            self.assertEqual(token, "tok")
            self.assertEqual(dados["h-captcha-response"], "tok")
            self.assertEqual(dados["idorgao"], "11")
            return 200, TABELA.encode()

        with patch.object(centi, "_post", post):
            linhas, resumo = centi.coletar(ORGAO, meses, http=HttpFalso(200, COM_CAPTCHA))
        self.assertEqual(len(linhas), 2 * meses)            # prefeito + vereadora em cada mês
        self.assertEqual({x.mandato for x in linhas}, {"prefeito", "vereador"})
        self.assertEqual({x.nome for x in linhas}, {"FULANO DE TAL", "VEREADORA SILVA"})
        self.assertEqual(resumo["meses_publicados"], meses)
        self.assertTrue(resumo["ultimo_mes"])
        self.assertEqual(resumo["cargos"], "PREFEITO; VEREADORA")
        hoje = date.today()
        self.assertEqual(linhas[0].competencia, f"{hoje.year}-{hoje.month:02d}")


if __name__ == "__main__":
    unittest.main()
