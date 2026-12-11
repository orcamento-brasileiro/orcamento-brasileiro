"""Robô da Cecam sem rede: páginas falsas da tela da folha e o texto exportado."""

import os
import unittest
from unittest.mock import patch

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cecam

GRADE = '<table id="cphConteudo_ASPxRoundPanel1_gvwFolhaPagamento"><tr><td>No data to display</td></tr></table>'
FORMULARIO = ('<input type="submit" name="ctl00$cphConteudo$btnPesquisar" value="submit" />'
              '<input name="ctl00$cphConteudo$rpnCadastro$cbxMes" value="NOVEMBRO" />'
              '<input name="ctl00$cphConteudo$rpnCadastro$cbxExercicio" value="2025" />')
IMAGEM = ('<img id="cphConteudo_captcha_popupcaptcha_imgvalidarTexto" '
          'src="../../controle/ImageHandler.ashx" />')


def popup(aberto: bool) -> str:
    return ("<script>var dxo = new ASPxClientPopupControl('cphConteudo_captcha_popupcaptcha');\n"
            "window['popupcaptcha'] = dxo;\ndxo.closeAction='CloseButton';\ndxo.width=400;\n"
            + ("dxo.showOnPageLoad=true;\n" if aberto else "") + "dxo.AfterCreate();\n</script>")


COM_CAPTCHA = GRADE + FORMULARIO + IMAGEM + popup(True)
CAPTCHA_FECHADO = GRADE + FORMULARIO + popup(False) + \
    "<script>var x = new ASPxClientPopupControl('outro');\nx.showOnPageLoad=true;\nx.AfterCreate();</script>"

ORGAO = {"uf": "SP", "municipio": "Elias Fausto", "orgao": "prefeitura", "ibge": "3514908",
         "empresa": "outra:cecam.com.br",
         "link": "https://eliasfausto-prefeitura.cecam.com.br/PORTAL_TRANSPARENCIA/Pages/Geral/wfFolhaPagamentoServidor.aspx"}

TXT = (
    "PREFEITURA MUNICIPAL DE CANANEIA                  \t\t\t\t\tData: 10/12/2026 22:31:19\r\n"
    "                                                  \t\t\t\t\tSistema CECAM\r\n"
    "DESPESAS COM FOLHA DE PAGAMENTO POR SERVIDOR      \t\t\t\t\t\r\n"
    "DEPARTAMENTO: TODOS - PERÍODO: 12/2025            \t\t\t\t\t\r\n"
    "Nome                                              \tData de Admissão\tDepartamento\tCargo/Função\t\tValor Base (R$)\r\n"
    "ANDRE LUIZ MARTINS MAFETONI                       \t01/01/2025      \tCHEFIA DE GABINETE\tVICE-PREFEITO\t\tR$ 8.981,40\r\n"
    "ANDRE NOGUEIRA SANCHES                            \t01/01/2025      \tCHEFIA DE GABINETE\tPREFEITO MUNICIPAL\t\tR$ 13.472,10\r\n"
    "TOTAL                                             \t                \t        \t        \t\t22853,50\r\n"
)


class SessaoFalsa:
    def __init__(self, status=200, pagina=""):
        self.status, self.pagina, self.pedidos = status, pagina, []

    def pedir(self, url, form=None, cabecalhos=None):
        self.pedidos.append(url)
        if form is not None:
            return 200, "", b"1|#||4|1|updatePanel|uppContent||"
        return self.status, "", self.pagina.encode()


class SessaoDivergente(SessaoFalsa):
    def pedir(self, url, form=None, cabecalhos=None):
        self.pedidos.append(url)
        if form is not None:
            return 200, "", b"1|#||4|40|updatePanel|uppContent|Captcha divergente com a imagem|"
        return 200, "", b"imagem"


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

    def test_linhas_txt(self):
        linhas = cecam._linhas_txt(TXT)
        self.assertEqual([(l["nome"], l["cargo"], l["bruto"]) for l in linhas], [
            ("ANDRE LUIZ MARTINS MAFETONI", "VICE-PREFEITO", "R$ 8.981,40"),
            ("ANDRE NOGUEIRA SANCHES", "PREFEITO MUNICIPAL", "R$ 13.472,10"),
        ])

    def test_linhas_grade(self):
        pagina = ('<tr id="gvw_DXDataRow0"><td>FULANO</td><td>01/01/2025</td>'
                  '<td>GABINETE</td><td>VEREADOR</td><td>4.500,00</td></tr>')
        self.assertEqual(cecam._linhas_grade(pagina),
                         [{"nome": "FULANO", "cargo": "VEREADOR", "bruto": "4.500,00",
                           "liquido": None, "situacao": ""}])

    def test_periodo(self):
        campos = {}
        cecam._periodo(campos, 2025, 3)
        self.assertEqual(campos["cphConteudo_rpnCadastro_cbxExercicio_VI"], "2025")
        self.assertEqual(campos["ctl00$cphConteudo$rpnCadastro$cbxExercicio$DDD$L"], "2025")
        self.assertEqual(campos["cphConteudo_rpnCadastro_cbxMes_VI"], "3")
        self.assertEqual(campos["ctl00$cphConteudo$rpnCadastro$cbxMes"], "MARÇO")
        self.assertEqual(campos["ctl00$cphConteudo$rpnCadastro$cbxMes$DDD$L"], "3")

    def test_absorver_delta(self):
        resposta = ("1|#||4|hiddenField|__VIEWSTATE|novo|3|hiddenField|__EVENTVALIDATION|val|"
                    '<input type="submit" name="ctl00$cphConteudo$btnPesquisar" value="submit" />')
        campos, botoes = {}, set()
        cecam._absorver_delta(resposta, campos, botoes)
        self.assertEqual(campos["__VIEWSTATE"], "novo")
        self.assertEqual(campos["__EVENTVALIDATION"], "val")
        self.assertIn("ctl00$cphConteudo$btnPesquisar", botoes)

    def test_captcha_sem_chave(self):
        with patch.dict(os.environ, {"CAPSOLVER_API_KEY": ""}):
            with self.assertRaisesRegex(SemConsulta, "CAPSOLVER"):
                cecam.coletar(ORGAO, 12, s=SessaoFalsa(200, COM_CAPTCHA))

    def test_captcha_divergente_recomeca(self):
        with patch.object(cecam, "_capsolver", return_value="abcd"):
            with self.assertRaises(cecam._CaptchaDivergente):
                cecam._entrar(SessaoDivergente(), ORGAO["link"], COM_CAPTCHA)

    def test_404_vira_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            cecam.coletar(ORGAO, 12, s=SessaoFalsa(404, "Erro 404"))

    def test_500_vira_erro(self):
        with self.assertRaises(ConnectionError):
            cecam.coletar(ORGAO, 12, s=SessaoFalsa(500))

    def test_sem_grade(self):
        with self.assertRaisesRegex(SemConsulta, "grade"):
            cecam.coletar(ORGAO, 12, s=SessaoFalsa(200, "<html>início</html>" + popup(True)))

    def test_sem_formulario_pede_identificacao(self):
        # versão 1.35 sem a grade e com a janela de "Solicitação de Identificação" (Câmara de Arujá)
        pagina = "<span>Folha de Pagamento por Servidor e Salário</span>" + popup(True)
        with self.assertRaisesRegex(SemConsulta, "identificação"):
            cecam.coletar(ORGAO, 12, s=SessaoFalsa(200, pagina))


if __name__ == "__main__":
    unittest.main()
