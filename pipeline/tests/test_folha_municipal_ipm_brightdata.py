import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from orcamento_pipeline.folha_municipal import cli, comum, ipm_brightdata as bd
from orcamento_pipeline.folha_municipal.robos import ipm

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    sync_playwright = None


ORGAO = dict(uf="PR", ibge="4101408", municipio="Apucarana", orgao="prefeitura", empresa="ipm",
             link="https://apucarana.atende.net/transparencia")
FONTE = bd.fonte_mensal(ORGAO)


def registro(nome="Pessoa", cargo="PREFEITA", mes="202611", **campos):
    return {"valor": {"uninomerazao": nome, "cardescricao": cargo, "PeriodoFolha.odoMesAno": mes, **campos}}


class BrightData(unittest.TestCase):
    def test_relatorio_em_dominio_municipal(self):
        link = "https://prefa.cascavel.pr.gov.br/transparencia/item/relacao-funcionario-x-salario"
        orgao = dict(ORGAO, link=link)
        with patch.dict(os.environ, {"IPM_SO_ATENDE": "0"}):
            self.assertEqual(bd.fonte_mensal(orgao), link)
        with patch.dict(os.environ, {"IPM_SO_ATENDE": "1"}):
            with self.assertRaises(comum.SemConsulta):
                bd.fonte_mensal(orgao)

    def test_mes_valores_e_privacidade(self):
        itens = [registro(provento=0, liquido="0,00", cpf="campo extra"),
                 registro("Outra Pessoa", "Professora", provento="R$ 3.450,98")]
        linhas = bd.normalizar_pagina(itens, ORGAO, "2026-11", FONTE, "2026-12-13")
        self.assertEqual([(r["mandato"], r["bruto"], r["liquido"]) for r in linhas],
                         [("prefeito", "0.00", "0.00"), ("", "3450.98", None)])
        self.assertEqual(set(linhas[0]), set(comum.CAMPOS))
        for linha in [registro(mes="202610", bruto=100), registro(salarioBase=100)]:
            with self.assertRaises(ValueError):
                bd.normalizar_pagina([linha], ORGAO, "2026-11", FONTE, "2026-12-13")

    def test_cli_retentativa_preserva_mes_validado(self):
        def consulta(o, meses, ao_receber):
            linhas = bd.normalizar_pagina([registro(bruto=1), registro("Outra", "Professora", liquido=2)],
                                          o, "2026-11", FONTE, "2026-12-13")
            ao_receber("2026-11", linhas, FONTE)
            raise bd.Verificacao("consulta de 2026-10 exige verificação humana")

        with tempfile.TemporaryDirectory() as pasta:
            p = Path(pasta)
            comum.gravar_csv(p/"orgaos.csv", [ORGAO], list(ORGAO))
            with patch.object(cli, "ORGAOS", p/"orgaos.csv"), patch.object(comum, "PASTA_DADOS", p), \
                    patch.object(comum, "PASTA_POLITICOS", p/"politicos"), patch.object(comum, "PASTA_ESTADO", p/"estado"), \
                    patch.dict(os.environ, {"IPM_BROWSER_BRIGHTDATA": "1"}, clear=True), \
                    patch.object(bd, "consultar", side_effect=consulta), patch.object(ipm, "_executar") as legado:
                cli.coletar("ipm", {"PR"}, 2, 1, None)
                self.assertEqual(comum.ler_csv(bd.arquivo_tentativas())[0]["situacao"], "parcial")
                arquivos = [comum.politicos_do_robo("ipm"), comum.estado_do_robo("ipm"),
                            p/"ipm-servidores-mensal"/ORGAO["ibge"]/"prefeitura"/"2026-11.csv"]
                copia = [a.read_bytes() for a in arquivos]
                with patch.object(bd, "consultar", side_effect=bd.Verificacao("verificação humana")):
                    cli.coletar("ipm", {"PR"}, 2, 1, None, so_falhas=True)
                self.assertEqual(comum.ler_csv(bd.arquivo_tentativas())[0]["situacao"], "verificacao-humana")
                self.assertEqual([a.read_bytes() for a in arquivos], copia)
                legado.assert_not_called()

    @unittest.skipUnless(sync_playwright, "Playwright opcional")
    def test_navegador_remoto_antes_da_primeira_navegacao(self):
        pw = Mock()
        browser = pw.chromium.connect_over_cdp.return_value
        ctx = Mock()
        ctx.pages = [Mock()]
        browser.contexts = [ctx]
        cdp = ctx.new_cdp_session.return_value
        def consulta(page, *args):
            cdp.send.assert_called_once_with("Captcha.setAutoSolve", {"autoSolve": False})
            return [], {}
        with patch("playwright.sync_api.sync_playwright") as fabrica, \
                patch.object(bd, "consultar_pagina", side_effect=consulta) as consultar, \
                patch.dict(os.environ, {"BRIGHTDATA_BROWSER_WSS": "wss://credencial-privada@exemplo.invalid",
                                        "IPM_BROWSER_BRIGHTDATA": "1"}, clear=True):
            fabrica.return_value.__enter__.return_value = pw
            self.assertEqual(ipm.coletar(ORGAO, 1), ([], {}))
            browser.close.assert_called_once()
            cdp.send.side_effect = Error("wss://credencial-privada@exemplo.invalid")
            with self.assertRaises(RuntimeError) as erro:
                ipm.coletar(ORGAO, 1)
            self.assertNotIn("credencial", str(erro.exception))
            self.assertEqual(consultar.call_count, 1)
            pw.chromium.connect_over_cdp.side_effect = Error("wss://credencial-privada@exemplo.invalid")
            with self.assertRaises(RuntimeError) as erro:
                ipm.coletar(ORGAO, 1)
            self.assertNotIn("credencial", str(erro.exception))

    @unittest.skipUnless(sync_playwright, "Playwright opcional")
    def test_sinal_de_verificacao_visivel(self):
        with sync_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                self.skipTest("Chromium opcional")
            with pw.chromium.launch() as browser:
                page = browser.new_page()
                def servir(route):
                    corpo = ("<p>Verificação</p>" if "cloudflare.com" in route.request.url
                             else '<iframe hidden src="https://challenges.cloudflare.com/exemplo"></iframe>')
                    route.fulfill(content_type="text/html; charset=utf-8", body=corpo)
                page.route("**/*", servir)
                page.goto(FONTE)
                self.assertFalse(bd.com_verificacao(page))
                page.locator("iframe").evaluate("el => el.hidden = false")
                with self.assertRaisesRegex(bd.Verificacao, "verificação humana"):
                    bd.esperar(page, lambda: None, "consulta de 2026-11", None)
                abrir = Mock()
                respostas = iter([None, "folha"])
                self.assertEqual(bd.esperar(page, lambda: next(respostas), "consulta", abrir), "folha")
                abrir.assert_called_once_with("consulta")

    @unittest.skipUnless(sync_playwright, "Playwright opcional")
    def test_formulario_paginado_e_falta_de_pagina(self):
        formulario = """
        <label>Entidade<select id="ent"><option>CÂMARA DE APUCARANA</option>
        <option>MUNICÍPIO DE APUCARANA</option></select></label>
        <label>Mês/Ano<select id="mes"><option>10/2026</option><option>11/2026</option></select></label>
        <button onclick="buscar(1)">Consultar</button>
        <button title="Próxima página" onclick="buscar(2)">Avançar</button>
        <script>function buscar(pg) {fetch('atende.php?pg='+pg+'&mes='+mes.value+'&ent='+ent.selectedIndex)}</script>
        """
        with sync_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                self.skipTest("Chromium opcional")
            with pw.chromium.launch() as browser:
                for incompleto in (False, True):
                    consultas, recebidos = [], []
                    page = browser.new_page()
                    def servir(route):
                        from urllib.parse import parse_qs, urlsplit
                        url = urlsplit(route.request.url)
                        if url.path.endswith("/atende.php"):
                            q = parse_qs(url.query)
                            pg, mes = q["pg"][0], q["mes"][0]
                            consultas.append((pg, mes, q["ent"][0]))
                            pessoa = registro("Primeira", "PREFEITA", mes, bruto=100) if pg == "1" else registro(
                                "Segunda", "Professora", mes, liquido=78)
                            route.fulfill(content_type="application/json", body=json.dumps({"total": 2, "dados": [pessoa]}))
                        elif "/item/embed/" in url.path:
                            form = formulario.replace('title="Próxima página"', 'hidden') if incompleto else formulario
                            route.fulfill(content_type="text/html; charset=utf-8", body=form)
                        else:
                            route.fulfill(content_type="text/html", body='<iframe src="/item/embed/form.html"></iframe>')
                    page.route("**/*", servir)
                    def gravar(mes, dados, fonte):
                        recebidos.append((mes, [r["mandato"] for r in dados], fonte))
                    if incompleto:
                        with self.assertRaisesRegex(ValueError, "grade incompleta"):
                            bd.consultar_pagina(page, ORGAO, FONTE, 2, gravar)
                        self.assertFalse(recebidos)
                    else:
                        eleitos, _ = bd.consultar_pagina(page, ORGAO, FONTE, 2, gravar)
                        self.assertEqual([r.competencia for r in eleitos], ["2026-11", "2026-10"])
                        self.assertEqual(recebidos, [(m, ["prefeito", ""], FONTE) for m in ("2026-11", "2026-10")])
                        self.assertEqual(consultas, [(p, m, "1") for m in ("11/2026", "10/2026") for p in ("1", "2")])
                    page.close()
