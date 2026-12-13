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

SELECAO = """<form id="form-table"><select id="idorgao">
<option value="2" selected>PREFEITURA MUNICIPAL DE ITUMBIARA</option>
<option value="1">CAMARA MUNICIPAL DE ITUMBIARA</option></select></form>"""

TABELA = """<table data-url="servidor/remuneracao" data-result="3">
<thead><tr>
<th>Nome</th><th>Cargo</th><th>Remuneração bruta</th><th>Remuneração líquida</th>
</tr></thead><tbody>
<tr><td>FULANO DE TAL</td><td>PREFEITO</td><td>R$ 18.000,00</td><td>R$ 13.000,50</td></tr>
<tr><td>BELTRANA</td><td>SECRETÁRIA DE SAÚDE</td><td>R$ 9.000,00</td><td>R$ 7.000,00</td></tr>
<tr><td>VEREADORA SILVA</td><td>VEREADORA</td><td>6.000,00</td><td>5.000,00</td></tr>
</tbody></table>"""

# Colunas reais da Centi: não há "líquido"; o bruto é o "Total proventos".
TABELA_CENTI = """<table data-url="servidor/remuneracao" data-result="2">
<thead><tr><th>Mat.</th><th>Nome</th><th>Data admissão</th><th>Cargo</th>
<th>Salário base</th><th>Total proventos</th><th>Total desc. obrigatórios</th></tr></thead><tbody>
<tr><td>143620</td><td>ANDRÉ SOUSA ALVES</td><td>01/01/2025</td><td>VEREADOR</td>
<td>0,00</td><td>6.601,27</td><td>1.333,05</td></tr>
<tr><td>1</td><td>FULANO DE TAL</td><td>01/01/2025</td><td>PREFEITO</td>
<td>0,00</td><td>R$ 18.000,00</td><td>2.000,00</td></tr>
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

    def test_examinar(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            centi.examinar(404, "Erro 404", ORGAO["link"])
        with self.assertRaises(ConnectionError):
            centi.examinar(500, "", ORGAO["link"])
        with self.assertRaisesRegex(SemConsulta, "formulário"):
            centi.examinar(200, "<html>início</html>", ORGAO["link"])
        with self.assertRaisesRegex(RuntimeError, "rever o robô"):
            centi.examinar(200, SEM_CAPTCHA, ORGAO["link"])
        centi.examinar(200, COM_CAPTCHA, ORGAO["link"])

    def test_sem_brightdata_vira_erro(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BRIGHTDATA_BROWSER_WSS", None)
            os.environ.pop("CENTI_HCAPTCHA_TOKEN", None)
            with self.assertRaisesRegex(RuntimeError, "Bright Data"):
                centi.coletar(ORGAO, 12)

    def test_idorgao_e_escolha_do_orgao(self):
        self.assertEqual(centi._idorgao(ORGAO["link"], COM_CAPTCHA), "11")
        self.assertEqual(centi._idorgao("https://x.centi.com.br/servidor/remuneracao",
                                        '<select id="idorgao"><option value="7">A</option></select>'), "7")
        url = "https://camaraitumbiara.centi.com.br/servidor/remuneracao"
        self.assertEqual(centi._escolher_orgao(url, SELECAO, "camara"), "1")
        self.assertEqual(centi._escolher_orgao(url, SELECAO, "prefeitura"), "2")
        self.assertEqual(centi._escolher_orgao(ORGAO["link"], SELECAO, "camara"), "11")

    def test_orgao_ausente_no_portal(self):
        # A Prefeitura de São Félix do Araguaia não está no select (só Câmara, Previdência e Fundo).
        so_camara = ('<select id="idorgao"><option value="3" selected>CAMARA MUNICIPAL</option>'
                     '<option value="4">INST. DE PREVIDENCIA</option></select>')
        with self.assertRaisesRegex(SemConsulta, "não lista o órgão 'prefeitura'"):
            centi._escolher_orgao("https://x.centi.com.br/servidor/remuneracao", so_camara, "prefeitura")

    def test_competencias_respeita_os_anos_do_select(self):
        class Pagina:
            def __init__(self, anos):
                self.anos = anos

            def eval_on_selector_all(self, seletor, _js):
                return self.anos

        comps = centi._competencias(Pagina(["2024", "2025"]), date(2026, 12, 13), 1)
        self.assertEqual(comps[0], (2025, 12))
        self.assertEqual(comps[-1], (2025, 1))   # o piso de 24 meses deixa 2024 de fora
        # sem anos no select, volta à caminhada a partir do mês atual
        self.assertEqual(centi._competencias(Pagina([]), date(2026, 3, 1), 1)[:2],
                         [(2026, 3), (2026, 2)])

    def test_tabela(self):
        regs = centi.tabela(TABELA)
        self.assertEqual([r["cargo"] for r in regs], ["PREFEITO", "SECRETÁRIA DE SAÚDE", "VEREADORA"])
        self.assertEqual(regs[0], {"nome": "FULANO DE TAL", "cargo": "PREFEITO",
                                   "bruto": 18000.0, "liquido": 13000.5})
        self.assertEqual(regs[2]["bruto"], 6000.0)

    def test_tabela_centi_real(self):
        regs = centi.tabela(TABELA_CENTI)
        self.assertEqual([r["nome"] for r in regs], ["ANDRÉ SOUSA ALVES", "FULANO DE TAL"])
        self.assertEqual([r["cargo"] for r in regs], ["VEREADOR", "PREFEITO"])
        self.assertEqual(regs[0]["bruto"], 6601.27)
        self.assertIsNone(regs[0]["liquido"])

    def test_sem_tabela(self):
        self.assertEqual(centi.tabela("<div>Nenhum resultado encontrado.</div>"), [])

    def test_mes_atras(self):
        self.assertEqual(centi._mes_atras(date(2026, 1, 15), 0), (2026, 1))
        self.assertEqual(centi._mes_atras(date(2026, 1, 15), 1), (2025, 12))
        self.assertEqual(centi._mes_atras(date(2026, 3, 1), 3), (2025, 12))

    @patch.dict(os.environ, {"CENTI_HCAPTCHA_TOKEN": "tok"}, clear=False)
    def test_coleta_com_token_manual(self):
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
