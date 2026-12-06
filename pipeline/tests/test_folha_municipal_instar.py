"""Testes do robô da Instar, sem rede: o sistema de folha achado no site (com o refresh do `<meta>`) e a Cecam.

    uv run -q python -m unittest tests.test_folha_municipal_instar
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import instar

PREF = {"ibge": "4107108", "uf": "PR", "municipio": "Diamante do Norte", "orgao": "prefeitura",
        "empresa": "outra:instar.com.br", "link": "https://www.diamantedonorte.pr.gov.br/",
        "site": "https://www.diamantedonorte.pr.gov.br/"}
ELO = "https://diamantedonorte.eloweb.net/portaltransparencia/1/"


class Sessao:
    def __init__(self, paginas: dict):
        self.paginas = paginas

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(f"{url}: 404")
        return self.paginas[url]


def robos(chamados):
    def fazer(nome):
        def coletar(orgao, meses):
            chamados.append((nome, orgao["link"]))
            return [], {"consulta": nome, "ultimo_mes": "2026-10", "meses_publicados": 1}
        return coletar, nome
    return {k: fazer(k) for k in ("webrun", "elotech", "scpi", "cecam")}


class TestInstar(unittest.TestCase):
    def test_sistema(self):
        self.assertEqual(instar.sistema("https://folha.esocialconsultoria.com/pmgentiodoouro/form.jsp?sys=FOL"),
                         ("webrun", "https://folha.esocialconsultoria.com/pmgentiodoouro/form.jsp?sys=FOL"))
        self.assertEqual(instar.sistema(ELO), ("elotech", ELO))
        self.assertEqual(instar.sistema("http://186.227.16.54:5656/Transparencia/"),
                         ("scpi", "http://186.227.16.54:5656/Transparencia/Default.aspx?AcessoIndividual=LnkServidores"))
        self.assertIsNone(instar.sistema("https://www.x.gov.br/portal/transparencia/46/estrutura-de-pessoal/"))

    def test_refresh_leva_a_elotech(self):
        s = Sessao({PREF["link"]: "<html>início</html>",
                    "https://www.diamantedonorte.pr.gov.br/portal/transparencia":
                        f'<meta http-equiv="refresh" content="0; url={ELO}">',
                    ELO: "<html>Elotech</html>"})
        ch = []
        _, resumo = instar.coletar(PREF, 12, s, robos(ch))
        self.assertEqual(ch, [("elotech", ELO)])
        self.assertTrue(resumo["consulta"].startswith("elotech"))

    def test_link_do_pntp_ja_e_o_scpi(self):
        org = {**PREF, "link": "http://186.227.16.54:5656/Transparencia/"}
        ch = []
        instar.coletar(org, 12, Sessao({}), robos(ch))
        self.assertEqual(ch, [("scpi", "http://186.227.16.54:5656/Transparencia/Default.aspx?"
                                       "AcessoIndividual=LnkServidores")])

    def test_cecam_pelo_holerite_no_mesmo_servidor(self):
        org = {**PREF, "link": "https://www.eldorado.sp.gov.br/portal/secretarias/19/recursos-humanos",
               "site": "https://www.eldorado.sp.gov.br/"}
        pagina = ('<a href="http://179.0.124.90/port/">Transparência</a>'
                  '<a href="http://179.0.124.90/CECAM.RH">Holerite Online</a>')
        s = Sessao({org["link"]: pagina, "https://www.eldorado.sp.gov.br/portal/transparencia":
                    '<meta http-equiv="refresh" content="0; url=/portal">',
                    "https://www.eldorado.sp.gov.br/portal": pagina, org["site"]: pagina})
        ch = []
        instar.coletar(org, 12, s, robos(ch))
        self.assertEqual(ch, [("cecam", "http://179.0.124.90/port/Pages/Geral/wfFolhaPagamentoServidor.aspx")])

    def test_sem_folha(self):
        s = Sessao({PREF["link"]: '<a href="/portal/transparencia/46/estrutura-de-pessoal/">Estrutura de Pessoal</a>',
                    "https://www.diamantedonorte.pr.gov.br/portal/transparencia": ""})
        with self.assertRaisesRegex(SemConsulta, "estrutura de pessoal"):
            instar.coletar(PREF, 12, s, robos([]))

    def test_site_fora_do_ar_e_erro(self):
        with self.assertRaises(ConnectionError):
            instar.coletar(PREF, 12, Sessao({}), robos([]))


if __name__ == "__main__":
    unittest.main()
