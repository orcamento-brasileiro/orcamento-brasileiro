"""Robô do portal da Câmara de Parauapebas, sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import parauapebas as pb

ORGAO = {"uf": "PA", "municipio": "Parauapebas", "orgao": "camara", "ibge": "1505536",
         "link": "https://transparencia.parauapebas.pa.leg.br/rh/folha-de-pagamento/"}
FORM = """<form method="get"><select name="ano" class="form-control" id="id_ano">
<option value="2026">2026</option><option value="2025">2025</option></select>
<select name="cargo" class="form-control" id="id_cargo"><option value="" selected>Todos</option>
<option value="12">ASSESSOR PARLAMENTAR I</option><option value="63">VEREADOR</option></select></form>"""
CABECALHO = ("Ano,Mês,Matrícula,Nome,Cargo,Venc. Referência,Gratificações,Gratif. Pessoais,Auxílios,Férias,"
             "Redutor Constitucional,Descontos Legais,Remun. Líquida\r\n")
CSV_2026 = ("﻿" + CABECALHO +
            '2026,10,0570963,ALEX PAMPLONA OHANA,VEREADOR,"13.809,12","0,00","0,00","0,00","0,00","0,00",'
            '"3.605,13","10.203,99"\r\n'
            '2026,9,0570963,ALEX PAMPLONA OHANA,VEREADOR,"13.809,12","100,00","0,00","0,00","0,00","50,00",'
            '"3.605,13","10.253,99"\r\n'
            '2026,13,0570963,ALEX PAMPLONA OHANA,VEREADOR,"13.809,12","0,00","0,00","0,00","0,00","0,00",'
            '"0,00","13.809,12"\r\n')


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        if url.endswith("/rh/folha-de-pagamento/"):
            return FORM
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        return CSV_2026 if q["ano"] == "2026" else "﻿" + CABECALHO


class TestParauapebas(unittest.TestCase):
    def test_csv_do_ano_do_cargo_vereador(self):
        s = SessaoFalsa()
        linhas, resumo = pb.coletar(ORGAO, 12, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "ALEX PAMPLONA OHANA", 13809.12, 10203.99),
                          ("2026-09", "ALEX PAMPLONA OHANA", 13859.12, 10253.99)])   # +100 − 50 do redutor
        self.assertEqual(resumo["meses_publicados"], 2)
        csvs = [dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query, keep_blank_values=True))
                for u in s.urls if "2csv" in u]
        self.assertEqual({(c["cargo"], c["mes"]) for c in csvs}, {("63", "")})
        self.assertEqual(len([c for c in csvs if c["ano"] == "2026"]), 1)   # o ano inteiro num pedido só

    def test_prefeitura_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            pb.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
