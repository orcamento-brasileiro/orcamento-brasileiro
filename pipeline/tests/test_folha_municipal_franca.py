"""Robô da Prefeitura de Franca (JSF/PrimeFaces), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import franca

ORGAO = {"uf": "SP", "municipio": "Franca", "orgao": "prefeitura", "ibge": "3516200"}
HOJE = date(2026, 12, 5)
PAGINA = ('<form id="formFiltro" name="formFiltro" method="post"><input type="hidden" name="formFiltro" '
          'value="formFiltro" /><button id="formFiltro:j_idt120" name="formFiltro:j_idt120" class="ui-button" '
          'onclick="PrimeFaces.ab({s:&quot;formFiltro:j_idt120&quot;});return false;" type="submit"></button>'
          '<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" '
          'value="-885:-847" autocomplete="off" /></form>')
CARGOS = ('<?xml version=\'1.0\' encoding=\'UTF-8\'?><partial-response id="j_id1"><changes>'
          '<update id="formFiltro:pnlCargo"><![CDATA[<select id="formFiltro:cmbCargo:cmbInput_input" '
          'name="formFiltro:cmbCargo:cmbInput_input" tabindex="-1"><option value="">Todos</option>'
          '<option value="17">ASSESSOR GABINETE VICEPREFEITO</option><option value="304">PREFEITO</option>'
          '<option value="354">VICE-PREFEITO</option></select>]]></update>'
          '<update id="j_id1:javax.faces.ViewState:0"><![CDATA[-885:-999]]></update></changes></partial-response>')


def resultado(nome, cargo, bruto, liquido):
    return ('<partial-response><changes><update id="formFiltro"><![CDATA[<div id="formFiltro:tblRemuneracaoServidores"'
            ' class="ui-datatable"><table><thead><tr><th></th><th>Matrícula</th><th>Nome</th></tr></thead><tbody>'
            f'<tr><td></td><td>16728</td><td>{nome}</td><td>{cargo}</td><td>1,00</td><td>{bruto}</td><td>9,00</td>'
            f'<td>{liquido}</td></tr></tbody></table></div>]]></update></changes></partial-response>')


RESULTADOS = {("10", "304"): resultado("ALEXANDRE AUGUSTO FERREIRA", "PREFEITO", "29.786,62", "20.392,55"),
              ("10", "354"): resultado("EVERTON DE PAULA", "VICE-PREFEITO", "15.150,56", "6.368,21")}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(form)
        if form is None:
            return PAGINA
        fonte = form["javax.faces.source"]
        if fonte == "formFiltro:cmbMes:cmbInput":
            return CARGOS if form["formFiltro:cmbMes:cmbInput_input"] == "10" else "<partial-response/>"
        if fonte == "formFiltro:j_idt120":
            return RESULTADOS.get((form["formFiltro:cmbMes:cmbInput_input"],
                                   form["formFiltro:cmbCargo:cmbInput_input"]), "<partial-response/>")
        return "<partial-response/>"


class TestFranca(unittest.TestCase):
    def test_um_cargo_por_pagina_nova(self):
        s = SessaoFalsa()
        linhas, resumo = franca.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "ALEXANDRE AUGUSTO FERREIRA", 29786.62, 20392.55),
                          ("2026-10", "vice-prefeito", "EVERTON DE PAULA", 15150.56, 6368.21)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        buscas = [f for f in s.pedidos if f and f["javax.faces.source"] == "formFiltro:j_idt120"]
        self.assertEqual([f["formFiltro:cmbCargo:cmbInput_input"] for f in buscas], ["304", "354"])
        # a pesquisa leva o ViewState novo que veio na resposta do mês
        self.assertTrue(all(f["javax.faces.ViewState"] == "-885:-999" for f in buscas))
        # cada pesquisa de 10/2026 abriu a página de novo (GET sem formulário)
        self.assertGreaterEqual(s.pedidos.count(None), 3)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            franca.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
