"""Testes do robô da Primax, sem rede: o relatório, a lista de folhas (só a mensal) e o JSON da folha.

    uv run -q python -m unittest tests.test_folha_municipal_primaxonline
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import primaxonline as px

PREF = {"ibge": "3306008", "uf": "RJ", "municipio": "Três Rios", "orgao": "prefeitura",
        "link": "https://www1.primaxonline.com.br/contabil/cgi-bin/pesqgridpt.php?obj=X2Z1bjE=&qrw=U0VMRUNU",
        "site": "https://tresrios.rj.gov.br/"}
RELATORIO = """<input type="hidden" name="prc" id="prc" value="MjkuMTM4LjM3Ny8wMDAxLTkz">
<input type="hidden" name="etd" id="etd" value="MDE=">
<img onclick="pesquisa('X2Zmbw==','3484c359b608ac93','PESQUISA DE CADASTROS/MONTAGENS DE FOLHAS')">"""


def item(n, desc):
    return f'<a onclick=\'valida(&quot;_ffo&quot;,&quot;{n}&quot;,&quot;{desc}&quot;)\'>{desc}</a>'


LISTA = [("002331", "NORMAL - OUTUBRO - 2026 - TIPO: NORMAL - DATA DA FOLHA: 01\\/10\\/2026 - DATA DO PAGTO: 29\\/10\\/2026"),
         ("002330", "FERIAS - JULHO / 2026 - TIPO: FERIAS - DATA DA FOLHA: 01\\/10\\/2026"),
         ("002329", "SUPLEMENTAR- 09-2026 - TIPO: NORMAL - DATA DA FOLHA: 01\\/09\\/2026"),
         ("002328", "SETEMBRO-2026 - TIPO: NORMAL - DATA DA FOLHA: 01\\/09\\/2026"),
         ("002327", "MARÇO-2026 - TIPO: NORMAL - DATA DA FOLHA: 01\\/03\\/2026"),
         ("002326", "FL NORMAL - MARÇO-2026 - TIPO: NORMAL - DATA DA FOLHA: 01\\/03\\/2026"),
         ("000167", "NORMAL - TIPO: NORMAL/MENSAL - DATA DA FOLHA: 01\\/02\\/2026")]


class PrimaxFalsa(px.Primax):
    def __init__(self, folhas):
        self.relatorio, self.folhas, self.pedidas = "https://www1.primaxonline.com.br/x/flhrel053.php?ref=y", folhas, []

    def abrir(self):
        self.prc, self.etd, self.qrw = px.ler_relatorio(RELATORIO)

    def lista(self):
        return px.ler_lista("".join(item(n, d) for n, d in LISTA))

    def folha(self, numero):
        self.pedidas.append(numero)
        return px.ler_folha(json.dumps(self.folhas.get(numero, {})))


class TestePrimax(unittest.TestCase):
    def test_ler_relatorio(self):
        self.assertEqual(px.ler_relatorio(RELATORIO), ("MjkuMTM4LjM3Ny8wMDAxLTkz", "MDE=", "3484c359b608ac93"))
        with self.assertRaises(SemConsulta):
            px.ler_relatorio("<html/>")

    def test_folhas_mensais(self):
        lista = px.ler_lista("".join(item(n, d) for n, d in LISTA))
        self.assertEqual(px.folhas_mensais(lista),
                         {(2026, 10): "002331", (2026, 9): "002328", (2026, 3): "002326", (2026, 2): "000167"})

    def test_ler_folha_nao_le_admissao(self):
        d = {"folha": "002331", "item1": {"servidor": "000010-10-JONAS MASCARENHAS MACEDO", "dt_admissao": "01/01/2025",
                                          "sal_bruto": "28680.48", "cargo": "002-PREFEITO",
                                          "regime": "06-AGENTE POLITICO"}}
        self.assertEqual(px.ler_folha(json.dumps(d)), [{"nome": "JONAS MASCARENHAS MACEDO", "cargo": "PREFEITO",
                                                        "bruto": "28680.48", "liquido": None,
                                                        "situacao": "AGENTE POLITICO"}])

    def test_coletar(self):
        folhas = {"002331": {"item1": {"servidor": "1-1-JONAS", "sal_bruto": "28680.48", "cargo": "002-PREFEITO"},
                             "item2": {"servidor": "2-1-ARSONVAL", "sal_bruto": "21003.38", "cargo": "182-VICE PREFEITO"},
                             "item3": {"servidor": "3-1-ANA", "sal_bruto": "3000.00", "cargo": "10-PROFESSOR"}},
                  "002328": {"item1": {"servidor": "1-1-JONAS", "sal_bruto": "28680.48", "cargo": "002-PREFEITO"}}}
        pr = PrimaxFalsa(folhas)
        linhas, resumo = px.coletar(PREF, 2, pr, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.competencia, x.bruto) for x in linhas],
                         [("JONAS", "prefeito", "2026-10", 28680.48), ("ARSONVAL", "vice-prefeito", "2026-10", 21003.38),
                          ("JONAS", "prefeito", "2026-09", 28680.48)])
        self.assertEqual(pr.pedidas, ["002331", "002328"])
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_achar_relatorio_pelo_site(self):
        class S:
            def texto(self, url, form=None, **kw):
                return {"https://tresrios.rj.gov.br/": '<a href="https://transparenciapmtr.primaxonline.com.br">T</a>',
                        "https://transparenciapmtr.primaxonline.com.br/":
                            '<a href="https://www1.primaxonline.com.br/contabil/transparencia/flhrel053.php?ref=x">'
                            'CARGOS E SALÁRIOS</a>'}[url]
        self.assertEqual(px.achar_relatorio(PREF, S()),
                         "https://www1.primaxonline.com.br/contabil/transparencia/flhrel053.php?ref=x")


if __name__ == "__main__":
    unittest.main()
