"""Robô da Cecam sem rede: páginas falsas da tela da folha."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cecam

GRADE = '<table id="cphConteudo_ASPxRoundPanel1_gvwFolhaPagamento"><tr><td>No data to display</td></tr></table>'


def popup(aberto: bool) -> str:
    return ("<script>var dxo = new ASPxClientPopupControl('cphConteudo_captcha_popupcaptcha');\n"
            "window['popupcaptcha'] = dxo;\ndxo.closeAction='CloseButton';\ndxo.width=400;\n"
            + ("dxo.showOnPageLoad=true;\n" if aberto else "") + "dxo.AfterCreate();\n</script>")


COM_CAPTCHA = GRADE + popup(True)
CAPTCHA_FECHADO = GRADE + popup(False) + "<script>var x = new ASPxClientPopupControl('outro');\n" \
    "x.showOnPageLoad=true;\nx.AfterCreate();</script>"

ORGAO = {"uf": "SP", "municipio": "Elias Fausto", "orgao": "prefeitura", "ibge": "3514908",
         "empresa": "outra:cecam.com.br",
         "link": "https://eliasfausto-prefeitura.cecam.com.br/PORTAL_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx"}


class HttpFalso:
    def __init__(self, status, pagina=""):
        self.status, self.pagina, self.pedidos = status, pagina, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert corpo is None, "o robô só lê a tela, não manda pesquisa"
        self.pedidos.append(url)
        return self.status, self.pagina.encode()


class TestCecam(unittest.TestCase):
    def test_link(self):
        self.assertEqual(cecam.ler_link(ORGAO["link"]), ORGAO["link"])
        self.assertEqual(
            cecam.ler_link("http://embu-camara.cecam.com.br/portal_transparencia/Shared/wfDashBoard.aspx"),
            "http://embu-camara.cecam.com.br/portal_transparencia/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        self.assertEqual(
            cecam.ler_link("https://cananeia-prefeitura.cecam.com.br/CECAM_TRANSPARENCIA/Pages/Geral/"
                           "wfDespesaFolhaPagamentoExibicao.aspx"),
            "https://cananeia-prefeitura.cecam.com.br/CECAM_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        # domínio próprio do órgão e IP com porta, no formato da Cecam
        self.assertEqual(
            cecam.ler_link("https://portal.barueri.sp.leg.br/portaldatransparencia/Pages/Geral/wfFolhaPagamentoServidor.aspx"),
            "https://portal.barueri.sp.leg.br/portaldatransparencia/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        self.assertEqual(
            cecam.ler_link("http://45.233.213.119//CECAM_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx"),
            "http://45.233.213.119/CECAM_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        self.assertEqual(
            cecam.ler_link("http://177.20.167.138:7878/CECAM_TRANSPARENCIA/Shared/wfDashBoard.aspx"),
            "http://177.20.167.138:7878/CECAM_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        with self.assertRaises(SemConsulta):   # domínio próprio fora do formato da Cecam
            cecam.ler_link("https://www.barueri.sp.gov.br/Transparencia/Demonstrativos.aspx")
        with self.assertRaises(SemConsulta):
            cecam.ler_link("https://x-camara.cecam.com.br/Pages/Geral/wfFolhaPagamento.aspx")
        # portal na raiz do domínio próprio (Câmara de Itu)
        self.assertEqual(
            cecam.ler_link("https://transparencia.camaraitu.sp.gov.br/Pages/Geral/wfFolhaPagamento.aspx"),
            "https://transparencia.camaraitu.sp.gov.br/Pages/Geral/wfFolhaPagamentoServidor.aspx")
        with self.assertRaises(SemConsulta):   # na raiz, só as telas da folha
            cecam.ler_link("https://transparencia.camaraitu.sp.gov.br/Pages/Geral/wfReceitas.aspx")

    def test_captcha(self):
        self.assertTrue(cecam.tem_captcha(COM_CAPTCHA))
        self.assertFalse(cecam.tem_captcha(CAPTCHA_FECHADO))
        self.assertFalse(cecam.tem_captcha(GRADE))

    def test_captcha_vira_sem_consulta(self):
        h = HttpFalso(200, COM_CAPTCHA)
        with self.assertRaisesRegex(SemConsulta, "captcha"):
            cecam.coletar(ORGAO, 12, http=h)
        self.assertEqual(h.pedidos, [ORGAO["link"]])   # um pedido só, sem pesquisa

    def test_404_vira_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            cecam.coletar(ORGAO, 12, http=HttpFalso(404, "Erro 404"))

    def test_500_vira_erro(self):
        with self.assertRaises(ConnectionError):
            cecam.coletar(ORGAO, 12, http=HttpFalso(500))

    def test_sem_grade(self):
        with self.assertRaisesRegex(SemConsulta, "grade"):
            cecam.coletar(ORGAO, 12, http=HttpFalso(200, "<html>início</html>" + popup(True)))

    def test_versao_sem_grade_na_pagina(self):
        # versão 1.35 (Câmara de Mogi das Cruzes): sem a grade, mas com o título da tela e o captcha
        pagina = "<span>Folha de Pagamento por Servidor e Salário</span>" + popup(True)
        with self.assertRaisesRegex(SemConsulta, "captcha"):
            cecam.coletar(ORGAO, 12, http=HttpFalso(200, pagina))

    def test_sem_captcha_pede_revisao(self):
        with self.assertRaisesRegex(RuntimeError, "rever o robô"):
            cecam.coletar(ORGAO, 12, http=HttpFalso(200, CAPTCHA_FECHADO))


if __name__ == "__main__":
    unittest.main()
