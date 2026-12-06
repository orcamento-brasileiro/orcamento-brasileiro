"""A empresa pela marca da página e os links da folha de um site próprio (mapa.py), sem rede."""

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal import mapa


class TestMarca(unittest.TestCase):
    def test_marca_no_iframe(self):
        html = '<iframe src="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cm_x"></iframe>'
        self.assertEqual(mapa._marca(html, "https://www.x.ba.gov.br/folha"), "fator")

    def test_marcas_novas_com_robo(self):
        casos = {
            '<a href="https://painel.siganet.net.br/x">Siganet</a>': "outra:siganet.net.br",
            '<script src="https://www.solucoespublicas.com/js/a.js"></script>': "outra:solucoespublicas.com",
            "<footer>Desenvolvido por SOFTCAM</footer>": "outra:softcam.com.br",
            '<a href="https://portalbatalha.tcgestaopublica.com.br/">Portal</a>': "outra:tcgestaopublica.com.br",
            '<a href="https://www.jpsistemasal.com.br">JP</a>': "jp-sistemas",
            '<a href="https://saiconecta.imap.org.br/">SAI</a>': "outra:io.org.br",
        }
        for html, emp in casos.items():
            with self.subTest(emp=emp):
                self.assertEqual(mapa._marca(html, "https://www.x.al.gov.br/"), emp)

    def test_app_da_imap_no_dominio_proprio(self):
        html = '<script src="main.f7e0280e19ae155d.js" type="module"></script>'
        self.assertEqual(mapa._marca(html, "https://transparencia.x.ba.gov.br/"), "outra:io.org.br")

    def test_marca_nova_e_valor_do_robo(self):
        from orcamento_pipeline.folha_municipal import robos
        todos = {e for r in robos.carregar().values() for e in r.EMPRESAS}
        for nome, _ in mapa.ASSINATURAS[-6:] + mapa.ASSINATURAS_APP:
            self.assertIn(nome, todos)

    def test_sem_marca(self):
        self.assertIsNone(mapa._marca("<p>Folha</p>", "https://www.x.ba.gov.br/folha"))


class TestLinksDaFolha(unittest.TestCase):
    def test_moldura_primeiro_e_outro_dominio_antes(self):
        html = """
        <a href="/noticias">Notícias</a>
        <a href="/servidores">Servidores</a>
        <a href="https://portal.empresa.com.br/folha?id=1">Folha de Pagamento</a>
        <a href="/arquivos/folha.pdf">Folha (PDF)</a>
        <a href="mailto:rh@x.gov.br">RH</a>
        <iframe src="https://sistema.outra.com.br/remuneracao"></iframe>
        """
        self.assertEqual(mapa._links_da_folha(html, "https://www.x.sp.gov.br/transparencia"), [
            "https://sistema.outra.com.br/remuneracao",
            "https://portal.empresa.com.br/folha?id=1",
            "https://www.x.sp.gov.br/servidores",
        ])

    def test_rota_de_spa_e_entidades_html(self):
        html = '<a href="#/folha-pagamento">Folha</a><a href="folha.php?mes=1&amp;ano=2026">Mês</a><a href="#topo">x</a>'
        self.assertEqual(mapa._links_da_folha(html, "https://t.x.rj.gov.br/"),
                         ["https://t.x.rj.gov.br/#/folha-pagamento", "https://t.x.rj.gov.br/folha.php?mes=1&ano=2026"])


class TestAssinaturaDaFolha(unittest.TestCase):
    def test_segue_o_link_da_folha_para_portal_conhecido(self):
        paginas = {"http://www.x.mg.gov.br/": ('<a href="https://pmx.cidadesmg.com.br/portaltransparencia/x">'
                                                 'Folha de pagamento</a>', "http://www.x.mg.gov.br/")}
        with mock.patch.object(mapa, "_abrir", side_effect=lambda u, timeout=20: paginas[u]):
            self.assertEqual(mapa.assinatura_da_folha("www.x.mg.gov.br/"),
                             ("outra:cidadesmg.com.br", "https://pmx.cidadesmg.com.br/portaltransparencia/x"))

    def test_marca_na_pagina_da_folha(self):
        paginas = {
            "https://www.x.ba.gov.br/": ('<a href="/folhadepagamento">Folha de Pagamento</a>', "https://www.x.ba.gov.br/"),
            "https://www.x.ba.gov.br/folhadepagamento": (
                '<iframe src="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_x"></iframe>',
                "https://www.x.ba.gov.br/folhadepagamento"),
        }
        with mock.patch.object(mapa, "_abrir", side_effect=lambda u, timeout=20: paginas[u]):
            self.assertEqual(mapa.assinatura_da_folha("https://www.x.ba.gov.br/"),
                             ("fator", "https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_x"))

    def test_link_direto_para_empresa_conhecida(self):
        paginas = {"https://www.x.pr.gov.br/": ('<a href="https://x.atende.net/transparencia/item/relacao-funcionario'
                                                 '-x-salario">Remuneração</a>', "https://www.x.pr.gov.br/")}
        with mock.patch.object(mapa, "_abrir", side_effect=lambda u, timeout=20: paginas[u]):
            self.assertEqual(mapa.assinatura_da_folha("https://www.x.pr.gov.br/"),
                             ("ipm", "https://x.atende.net/transparencia/item/relacao-funcionario-x-salario"))

    def test_fora_do_ar(self):
        with mock.patch.object(mapa, "_abrir", side_effect=TimeoutError):
            self.assertEqual(mapa.assinatura_da_folha("https://www.x.pr.gov.br/"), ("fora-do-ar", None))


if __name__ == "__main__":
    unittest.main()
