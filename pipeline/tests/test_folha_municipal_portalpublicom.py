"""Portal da Publicom nos domínios próprios do Maranhão (Paço do Lumiar, Açailândia), sem rede.

Os modelos antigos de tabela estão em test_folha_municipal_robos_pequenos."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portalpublicom as pp

HOJE = date(2026, 12, 6)
PACO = {"uf": "MA", "municipio": "Paço do Lumiar", "orgao": "prefeitura", "ibge": "2107506",
        "empresa": "outra:portalpublicom.com.br",
        "link": "https://www.pacodolumiar.ma.gov.br/transparencia/pessoal/folha-pagamento"}
ACAI = {**PACO, "municipio": "Açailândia", "ibge": "2100055",
        "link": "https://acailandia.ma.gov.br/transparencia/pessoal/folha-pagamento"}
TIPO = '<select name="tipo" id="tipo"><option selected value="7">Folha mensal</option></select>'


def paco(nome, cargo, bruto):
    return (f"<tr><td>{nome}</td><td>{cargo}</td><td>GABINETE</td><td>01/01/2025</td><td></td><td>40</td>"
            f"<td>{bruto}</td></tr>")


def acai(nome, cargo, base, liq):
    return (f"<tr><td>{nome}</td><td>***.456.789-**</td><td>{cargo}</td>"
            f"<td>Base: R$ {base} Descontos R$ 1.000,00 Líquido: R$ {liq}</td><td>GABINETE</td><td>40</td>"
            f"<td>01/01/2025</td><td></td></tr>")


class SessaoFalsa:
    def __init__(self, folha):
        self.folha, self.consultas = folha, []

    def texto(self, url, form=None, **kw):
        return TIPO

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        self.consultas.append(q)
        r = self.folha(q)
        if r is None:
            return 404, "", b""
        return 200, "text/html", r.encode()


class TestPortalPublicomDominiosProprios(unittest.TestCase):
    def test_host(self):
        self.assertEqual(pp.host(PACO["link"]), "www.pacodolumiar.ma.gov.br")
        self.assertEqual(pp.host(ACAI["link"]), "acailandia.ma.gov.br")
        with self.assertRaises(SemConsulta):
            pp.host("https://www.outracidade.ma.gov.br/transparencia/pessoal/folha-pagamento")

    def test_modelos_novos(self):
        self.assertEqual(pp.ler("<table><tbody>" + paco("ANA PREFEITA", "001 - PREFEITO", "25.000,00") + "</tbody>"),
                         [{"nome": "ANA PREFEITA", "cargo": "PREFEITO", "bruto": "25.000,00", "liquido": None}])
        self.assertEqual(pp.ler("<table><tbody>" + acai("BETO VICE", "VICE-PREFEITO", "18.865,00", "13.870,00")
                                + "</tbody>"),
                         [{"nome": "BETO VICE", "cargo": "VICE-PREFEITO", "bruto": "18.865,00",
                           "liquido": "13.870,00"}])

    def test_mes_pequeno_le_tudo_e_404_e_mes_vazio(self):
        def folha(q):
            if q["mes"] != "10":
                return None   # Açailândia: mês sem folha dá 404
            return "<table><tbody>" + acai("BETO VICE", "VICE-PREFEITO", "18.865,00", "13.870,00") + \
                acai("CAIO", "PROFESSOR", "3.000,00", "2.000,00") + "</tbody></table>"

        s = SessaoFalsa(folha)
        linhas, resumo = pp.coletar(ACAI, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vice-prefeito", "BETO VICE", 18865.0, 13870.0)])
        self.assertTrue(all(q["tipo"] == "7" for q in s.consultas))
        self.assertFalse(any("456.789" in str(vars(x)) for x in linhas))

    def test_mes_grande_busca_os_eleitos_pelo_nome(self):
        nav = "".join(f'<a href="?f=&amp;page={n}">{n}</a>' for n in (1, 2, 650))

        def folha(q):
            if q["mes"] != "10":
                return "<table><tbody></tbody></table>"
            if q["nome"] == "":
                return "<table><tbody>" + paco("QUALQUER", "PROFESSOR", "2.000,00") + "</tbody></table>" + nav
            return "<table><tbody>" + {"ANA MARIA": paco("ANA MARIA PREFEITA", "PREFEITO", "25.000,00"),
                                       "BETO JOSE": paco("BETO JOSE VICE", "VICE-PREFEITO", "19.000,00")
                                       }.get(q["nome"], "") + "</tbody></table>"

        s = SessaoFalsa(folha)
        eleitos = [("PREFEITO", "ANA MARIA PREFEITA"), ("VICE-PREFEITO", "BETO JOSÉ VICE"), ("VEREADOR", "CAIO X")]
        with mock.patch.object(pp, "eleitos_2024", return_value=eleitos):
            linhas, resumo = pp.coletar(PACO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto) for x in linhas],
                         [("2026-10", "prefeito", "ANA MARIA PREFEITA", 25000.0),
                          ("2026-10", "vice-prefeito", "BETO JOSE VICE", 19000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertFalse(any(q["nome"] == "" and q["page"] != "1" for q in s.consultas))   # não leu as 650 páginas
        self.assertNotIn("CAIO X", {q["nome"] for q in s.consultas})


if __name__ == "__main__":
    unittest.main()
