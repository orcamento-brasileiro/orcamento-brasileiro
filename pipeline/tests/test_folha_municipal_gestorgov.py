"""Robô do GestorGov (prefeituras de Roraima), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_gestorgov
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gestorgov as gg

HOJE = date(2026, 12, 6)
LINK = "https://portal.caracarai.rr.gov.br/recursos-humanos/servidores-e-remuneracao"
PREF = {"uf": "RR", "municipio": "Caracaraí", "orgao": "prefeitura", "ibge": "1400209", "link": LINK}


def tr(i, nome, cargo, situacao="ATIVO"):
    tds = [nome, "7777", situacao, "GABINETE", cargo, "COMISSIONADO"]
    return f'<tr data-id="{i}">' + "".join(f'<td data-label="x">{x}</td>' for x in tds) + "<td><div>ver</div></td></tr>"


LISTA = "<table><tbody id='servidores'>" + tr(41, "DIANIERY", "PREFEITA MUNICIPAL") + tr(107, "JULIO", "VICE PREFEITO") \
    + tr(143, "RENATO", "AUXILIAR ADMINISTRATIVO") + "</tbody></table>"


def servidor(mes_ano, *blocos):
    corpo = "".join(f"<div><span>Base de Cálculo</span> <b>{b}</b><p>Remuneração Bruta</p><p>R$ {br}</p>"
                    f"<p>Deduções</p><p>R$ {d}</p><p>Remuneração Líquida</p><p>R$ {liq}</p></div>"
                    for b, br, d, liq in blocos)
    return (f"<span class='btn_mes_ano' data-servidor='1' data-mes='06' data-ano='2026'>JUNHO/2026</span>"
            f"<p>Mês de Referência: <span class='mes_ano_referencia'>{mes_ano}</span></p><h3>REMUNERAÇÃO</h3>{corpo}")


class Sessao:
    def __init__(self, lista=LISTA):
        self.lista, self.urls = lista, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        assert form is None and json_corpo is None   # nada de POST (o ajax dos outros meses pede o token CSRF)
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        if u.path.endswith("/41"):
            return 200, "text/html", servidor("JUNHO/2026", ("calculo mensal", "16.649,03", "4.386,10", "12.262,93"),
                                              ("adiantamento 13° salario", "8.324,52", "0,00", "8.324,52")).encode()
        if u.path.endswith("/107"):
            return 200, "text/html", servidor("JUNHO/2026", ("calculo mensal", "8.324,52", "4.641,74", "3.682,78")).encode()
        if u.path.endswith("/143"):
            return 200, "text/html", servidor("MAIO/2026", ("calculo mensal", "1.000,00", "0,00", "1.000,00")).encode()
        return 200, "text/html", self.lista.encode()


class GestorGov(unittest.TestCase):
    def test_prefeitura(self):
        s = Sessao()
        linhas, resumo = gg.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2026-06", "prefeito", "DIANIERY", 16649.03, 12262.93),
                          ("2026-06", "vice-prefeito", "JULIO", 8324.52, 3682.78)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-06", 1))
        self.assertIn(LINK + "?s=PREFEIT", s.urls)
        self.assertNotIn(LINK + "/143", s.urls)   # só abre a página de quem tem cargo de mandato

    def test_ler_servidor_sem_base_mensal(self):
        self.assertEqual(gg.ler_servidor(servidor("ABRIL/2026", ("Folha Mensal", "18.000,00", "4.757,62", "13.242,38"))),
                         ((2026, 4), 18000.0, 13242.38))

    def test_sem_mandato_vira_sem_eleitos(self):
        lista = "<table>" + tr(143, "RENATO", "AUXILIAR ADMINISTRATIVO") + "</table>"
        linhas, resumo = gg.coletar(PREF, 12, Sessao(lista), hoje=HOJE)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "2026-05")

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            gg.base_do_link("https://portal.caracarai.rr.gov.br/")


if __name__ == "__main__":
    unittest.main()
