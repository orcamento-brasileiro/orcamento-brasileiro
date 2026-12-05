"""Robô do portal da Prefeitura de Rio Branco, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import riobranco as rbr

ORGAO = {"uf": "AC", "municipio": "Rio Branco", "orgao": "prefeitura", "ibge": "1200401",
         "link": "https://transparencia.riobranco.ac.gov.br/portal-transparencia/servidor/"}
HOJE = date(2026, 12, 5)

PAGINA = """<html><form id="Formulario" name="Formulario" method="post">
<input type="hidden" name="Formulario" value="Formulario" />
<select name="Formulario:j_idt71"><option value="1874567">2024</option><option value="2492234">2025</option>
<option value="2873896" selected="selected">2026</option></select>
<select name="Formulario:j_idt75"><option value="">Todos os Meses</option><option value="1">Janeiro</option>
<option value="9">Setembro</option></select>
<input id="Formulario:j_idt102" name="Formulario:j_idt102" type="text" value="" />
<input id="Formulario:j_idt108" name="Formulario:j_idt108" type="text" value="X" disabled="disabled" />
<select name="Formulario:j_idt112"><option value="NORMAL">Normal</option><option value="TODOS">TODOS</option></select>
<input id="Formulario:accargo:accargo_input" name="Formulario:accargo:accargo_input" type="text" />
<input id="Formulario:accargo:accargo_hinput" name="Formulario:accargo:accargo_hinput" type="hidden" />
</form><input type="hidden" name="javax.faces.ViewState" value="vs-1" /></html>"""

AUTOCOMPLETE = """<?xml version='1.0'?><partial-response><changes><update id="Formulario:accargo:accargo"><![CDATA[
<li data-item-value="234667" data-item-label="1 - PREFEITO                    ">1 - PREFEITO</li>
<li data-item-value="234821" data-item-label="221 - CHEFE DO GABINETE DO PREFEITO">x</li>
<li data-item-value="234686" data-item-label="650 - VICE PREFEITO">650 - VICE PREFEITO</li>]]></update>
<update id="j_id1:javax.faces.ViewState:0"><![CDATA[vs-2]]></update></changes></partial-response>"""


def linha(nome, tipo, cargo, bruto, liquido):
    tds = ["1", "", nome, tipo, "04/04/2026", cargo, "AGENTE POLÍTICO", "40", bruto, "R$ 0,00", bruto, "R$ 1,00",
           liquido]
    return "<tr>" + "".join(f"<td>{t}</td>" for t in tds) + "</tr>"


def tabela(*linhas):
    total = "<tr>" + "<td></td>" * 8 + "<td>Total Vencimento Base: R$ 0,00</td>" + "<td></td>" * 4 + "</tr>"
    return ("<partial-response><changes><update id='Formulario'><![CDATA[<table><thead><tr><th>Salário Liquído</th>"
            "</tr></thead><tbody>" + "".join(linhas) + total + "</tbody></table>]]></update></changes>"
            "</partial-response>")


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(form)
        if form is None:
            return PAGINA
        if form.get("javax.faces.partial.event") != "itemSelect":
            return AUTOCOMPLETE
        cargo, ano, mes = form["Formulario:accargo:accargo_itemSelect"], form["Formulario:j_idt71"], \
            form["Formulario:j_idt75"]
        if cargo == "234667" and ano == "2873896" and mes in ("9", "8"):
            return tabela(linha("543961/4-ALYSSON BESTENE LINS", "Normal", "1 - PREFEITO", "R$ 35.000,00",
                                "R$ 25.888,95"),
                          linha("543961/4-ALYSSON BESTENE LINS", "Férias", "1 - PREFEITO", "R$ 11.000,00",
                                "R$ 9.000,00"))
        return tabela()


class TestRioBranco(unittest.TestCase):
    def test_so_folha_normal_do_prefeito(self):
        s = SessaoFalsa()
        linhas, resumo = rbr.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-09", "prefeito", "ALYSSON BESTENE LINS", 35000.0, 25888.95),
                          ("2026-08", "prefeito", "ALYSSON BESTENE LINS", 35000.0, 25888.95)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-09", 2))
        selecoes = [f for f in s.pedidos if f and f.get("javax.faces.partial.event") == "itemSelect"]
        # só os cargos de prefeito e vice; o ViewState novo do autocomplete; o campo desabilitado não vai
        self.assertEqual({f["Formulario:accargo:accargo_itemSelect"] for f in selecoes}, {"234667", "234686"})
        self.assertTrue(all(f["javax.faces.ViewState"] == "vs-2" for f in selecoes))
        self.assertTrue(all("Formulario:j_idt108" not in f and f["Formulario:j_idt112"] == "TODOS" for f in selecoes))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            rbr.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
