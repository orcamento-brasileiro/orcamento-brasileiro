"""Testes do robô do Portal IOP (e da busca comum de `_repasse.procurar`), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_portaliop
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import _repasse, portaliop

CANARANA = {"ibge": "2906204", "uf": "BA", "municipio": "Canarana", "orgao": "camara",
            "link": "https://cmcanarana.ba.gov.br/portal-da-transparencia/", "site": "https://cmcanarana.ba.gov.br/"}
FATOR = "https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cm_canarana"
PAGINAS = {
    CANARANA["link"]: '<a href="/licitacoes/">Licitações</a><a href="/folha-de-pagamentos/">Folha de pagamentos</a>'
                      '<a href="https://outro.site/folha">Folha de outro site</a>',
    "https://cmcanarana.ba.gov.br/folha-de-pagamentos/": f'<iframe src="{FATOR}"></iframe>',
}


def abrir(url):
    if url not in PAGINAS:
        raise ConnectionError(url)
    return url, PAGINAS[url]


def linha(nome, mandato):
    return Linha(ibge=1, uf="BA", municipio="Canarana", orgao="camara", empresa="fator", mandato=mandato, nome=nome,
                 cargo=mandato.upper(), competencia="2026-10", bruto=1.0, liquido=None, situacao="", fonte=FATOR,
                 coletado_em="2026-12-06")


class TesteProcurar(unittest.TestCase):
    def test_pistas_mesmo_site_folha_primeiro(self):
        self.assertEqual(_repasse.pistas(PAGINAS[CANARANA["link"]] + '<a href="/transparencia">T</a>',
                                         CANARANA["link"]),
                         ["https://cmcanarana.ba.gov.br/folha-de-pagamentos/", "https://cmcanarana.ba.gov.br/transparencia"])

    def test_procurar(self):
        url, vistos = _repasse.procurar([CANARANA["link"], CANARANA["site"]], abrir_=abrir)
        self.assertEqual(url, FATOR)
        self.assertEqual(vistos, [CANARANA["link"], "https://cmcanarana.ba.gov.br/folha-de-pagamentos/"])

    def test_procurar_segue_redirecionamento_e_prefere_folha(self):
        def redireciona(url):
            return ("https://impublicacoes.org/transparencia131/folhapag.php?id=ba_pm_x",
                    '<a href="https://impublicacoes.org/transparencia131/diarias_.php?id=ba_pm_x">Diárias</a>')
        url, _ = _repasse.procurar(["https://x.ba.gov.br/transparencia/pessoal"], abrir_=redireciona)
        self.assertEqual(url, "https://impublicacoes.org/transparencia131/folhapag.php?id=ba_pm_x")


class TestePortalIop(unittest.TestCase):
    def test_coletar(self):
        robos = {"fator": lambda o, m: ([linha("ANA", "vereador"), linha("PREF", "prefeito")], {"consulta": o["link"]})}
        linhas, resumo = portaliop.coletar(CANARANA, 12, abrir, robos)
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("ANA", "portaliop")])
        self.assertTrue(resumo["consulta"].startswith("Fator Sistemas (" + FATOR))

    def test_sem_portal(self):
        with self.assertRaises(SemConsulta):
            portaliop.coletar({**CANARANA, "link": "https://nada/", "site": ""}, 12, abrir)


if __name__ == "__main__":
    unittest.main()
