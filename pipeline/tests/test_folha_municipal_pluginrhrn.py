"""Testes do robô pluginrhrn (plugin.php?slug=recursos_humanos, RN), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_pluginrhrn
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import pluginrhrn

HOJE = "orcamento_pipeline.folha_municipal.robos._mensal.date"
PAGINA = """<select class="prh-select" name="vinculo"><option value="">Todos</option>
<option value="Agente Político">Agente Político</option><option value="Comissionado">Comissionado</option></select>"""


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if q.get("page") == "index.php":
            return PAGINA
        return json.dumps(self.respostas.get((q.get("vinculo"), q.get("competencia")), []))


class TestPluginRh(unittest.TestCase):
    def test_vinculos(self):
        self.assertEqual(pluginrhrn.vinculos_eletivos(PAGINA), ["Agente Político"])
        self.assertEqual(pluginrhrn.vinculos_eletivos(
            '<select name="vinculo"><option value="ELETIVO"></option><option value="ELETIVO - CONSELHO TUTELAR">'
            '</option><option value="EFETIVO"></option></select>'), ["ELETIVO", "ELETIVO - CONSELHO TUTELAR"])

    def test_so_o_mes_pedido(self):
        ver = {"Nome": "ARNALDO", "Cargo": "VEREADOR", "Vínculo": "Agente Político", "Situação": "Ativo",
               "Competência": "04/2026", "Bruta": "7600.00", "Líquida": "6319.74"}
        ex = {**ver, "Nome": "FULANO", "Situação": "Exonerado", "Competência": "", "Bruta": "", "Líquida": ""}
        s = SessaoFalsa({("Agente Político", "2026-04-01"): [ver, ex],
                         ("Agente Político", "2026-05-01"): [{**ver, "Competência": "04/2026"}]})
        orgao = {"ibge": "2401909", "uf": "RN", "municipio": "Caiçara do Rio do Vento", "orgao": "camara",
                 "link": "https://caicaradoriodovento.rn.leg.br/plugin.php?slug=recursos_humanos&page=index.php"}
        with mock.patch(HOJE, **{"today.return_value": date(2026, 6, 6)}):
            linhas, _ = pluginrhrn.coletar(orgao, 2, s)
        self.assertEqual([(x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-04", "vereador", 7600.0, 6319.74)])


if __name__ == "__main__":
    unittest.main()
