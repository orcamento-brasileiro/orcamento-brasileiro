"""Robô do Portal da Transparência de Cambé/PR, sem rede: respostas falsas no formato JSF/PrimeFaces do portal."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cambe

LINK = ("https://transparencia.cambe.pr.gov.br:8443/portal/administrativa/pessoal/"
        "relacao_remuneracao_servidores_erh.xhtml")
ORGAO = {"uf": "PR", "municipio": "Cambé", "orgao": "prefeitura", "ibge": "4103701", "link": LINK}


def _select(campo, valores):
    ops = '<option value="" selected="selected">Selecione...</option>' + "".join(
        f'<option value="{v}">{v}</option>' for v in valores)
    return f'<select id="{campo}" name="{campo}" tabindex="-1">{ops}</select>'


PAGINA = ('<html><form id="servidores">' + _select("cmbAnoExercicio_input", ["2026", "2025"])
          + _select("cmbMesCompetencia_input", [])
          + '<input type="hidden" name="javax.faces.ViewState" value="vs1" /></form></html>')
TITULOS = ["Matrícula", "Nome", "Cargo", "Classe", "Nível", "Vencimento", "Outras Vantagens",
           "Previdência Municipal", "INSS", "IRRF", "Outros Descontos"]
CAB = ("<thead><tr>" + "".join(
    f'<th><span class="ui-column-title">{t}</span>'
    + (f'<label id="resultados:j_idt113:filter_label">Filter by {t}</label>'
       f'<input id="resultados:j_idt113:filter" name="resultados:j_idt113:filter" />' if t == "Cargo" else "")
    + "</th>" for t in TITULOS) + "</tr></thead>")
FOLHA = {(2026, 11): [("1", "CONRADO SCHELLER", "PREFEITO", "R$ 25.298,61", "R$ 0,00", "R$ 3.513,42", "R$ 0,00",
                       "R$ 5.026,44", "R$ 202,74"),
                      ("2", "JOSE CAMARGO", "VICE PREFEITO", "R$ 11.502,25", "R$ 0,00", "R$ 0,00", "R$ 988,07",
                       "R$ 1.930,53", "R$ 2.019,08"),
                      ("3", "ANA CHEFE", "CHEFE DE GABINETE DO PREFEITO", "R$ 9.000,00", "R$ 0,00", "R$ 0,00",
                       "R$ 900,00", "R$ 800,00", "R$ 0,00"),
                      ("4", "ODAIR PAVIANI", "PRESIDENTE DA CAMARA", "R$ 11.074,15", "R$ 0,00", "R$ 0,00",
                       "R$ 988,07", "R$ 1.812,80", "R$ 2.618,85"),
                      ("5", "LUIS FAZAN", "ASSESSOR DA PRESIDENCIA", "R$ 5.199,22", "R$ 455,88", "R$ 0,00",
                       "R$ 529,39", "R$ 71,34", "R$ 0,00"),
                      ("6", "ISAIAS FARIAS", "VEREADOR (1º SECRETÁRIO)", "R$ 9.411,72", "R$ 0,00", "R$ 0,00",
                       "R$ 988,07", "R$ 1.355,64", "R$ 2.823,52")],
         (2026, 10): [("1", "CONRADO SCHELLER", "PREFEITO", "R$ 25.298,61", "R$ 0,00", "R$ 3.513,42", "R$ 0,00",
                       "R$ 5.026,44", "R$ 202,74")]}
MESES = {2026: ["10", "11"], 2025: []}


def _tabela(pessoas):
    trs = "".join(f'<tr data-ri="{i}" class="ui-widget-content">'
                  + "".join(f"<td>{c}</td>" for c in (p[0], p[1], p[2], "99", "1") + p[3:]) + "</tr>"
                  for i, p in enumerate(pessoas))
    return f'<div id="resultados"><table>{CAB}<tbody id="resultados_data">{trs}</tbody></table></div>'


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        return PAGINA

    def pedir(self, url, form=None, cabecalhos=None):
        self.pedidos.append(form)
        src = form["javax.faces.source"]
        if src == "cmbAnoExercicio":
            corpo = _select("cmbMesCompetencia_input", MESES[int(form["cmbAnoExercicio_input"])])
        else:
            pessoas = FOLHA.get((int(form["cmbAnoExercicio_input"]), int(form["cmbMesCompetencia_input"])), [])
            if src == "resultados":
                termo = form["resultados:j_idt113:filter"]
                pessoas = [p for p in pessoas if termo in p[2]]
            corpo = _tabela(pessoas[:25])
        return 200, "text/xml", f"<partial-response><![CDATA[{corpo}]]></partial-response>".encode()


class Partes(unittest.TestCase):
    def test_filtro_e_colunas(self):
        r = _tabela([])
        self.assertEqual(cambe.filtro_cargo(r), "resultados:j_idt113:filter")
        self.assertEqual(cambe.colunas(r)[:3], ["MATRICULA", "NOME", "CARGO"])

    def test_bruto_e_liquido(self):
        r = _tabela(FOLHA[(2026, 11)][:1])
        self.assertEqual(cambe.linhas(r, cambe.colunas(r)),
                         [{"nome": "CONRADO SCHELLER", "cargo": "PREFEITO", "bruto": 25298.61, "liquido": 16556.01}])


class Coletar(unittest.TestCase):
    def setUp(self):
        hoje = mock.patch("orcamento_pipeline.folha_municipal.robos._mensal.date")
        self.addCleanup(hoje.stop)
        hoje.start().today.return_value = date(2026, 12, 6)

    def test_prefeitura(self):
        s = SessaoFalsa()
        linhas, resumo = cambe.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "CONRADO SCHELLER", 25298.61, 16556.01),
                          ("2026-11", "vice-prefeito", "JOSE CAMARGO", 11502.25, 6564.57),
                          ("2026-10", "prefeito", "CONRADO SCHELLER", 25298.61, 16556.01)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        filtros = {f["resultados:j_idt113:filter"] for f in s.pedidos if f["javax.faces.source"] == "resultados"}
        self.assertEqual(filtros, {"PREFEIT"})

    def test_camara(self):
        linhas, _ = cambe.coletar({**ORGAO, "orgao": "camara", "link": LINK.replace("/portal/", "/portal/camara/")},
                                  12, SessaoFalsa())
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas if x.competencia == "2026-11"),
                         [("ISAIAS FARIAS", "vereador"), ("ODAIR PAVIANI", "vereador")])

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            cambe.coletar({**ORGAO, "link": "https://www.cambe.pr.gov.br/"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
