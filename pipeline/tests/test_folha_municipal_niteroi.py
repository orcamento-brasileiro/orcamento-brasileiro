"""Robô da Prefeitura de Niterói (portal da DBSeller), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import niteroi as nt

ORGAO = {"uf": "RJ", "municipio": "Niterói", "orgao": "prefeitura", "ibge": "3303302", "link": ""}
HOJE = date(2026, 12, 5)
API = nt.SITE + "api/folha_pagamentos"
FILTRO = ('<select id="FiltroInstituicao"><option value="">Todas</option><option value="1">CAMARA MUNICIPAL</option>'
          '<option value="31">MUNICIPIO DE NITEROI</option></select>')


def detalhe(bruto, desc):
    return ('<div class="tipo-folha decimo">'
            '<td><strong>Total Bruto</strong></td><td></td><td>1,00</td></div>'
            '<div class="tipo-folha salario"><table>'
            f'<tr><td><strong>Total Bruto</strong></td><td class="x"></td><td class="v">{bruto}</td></tr>'
            f'<tr><td><strong>Total Descontos</strong></td><td class="x"></td><td class="v">{desc}</td></tr>'
            '</table></div>')


ROTAS = {API: FILTRO,
         API + "/getAnos/31": json.dumps({"2026": "2026"}),
         API + "/getMeses/2026/31": json.dumps({"11": "Novembro", "10": "Outubro"}),
         API + "/getCargos/2026/11/31": json.dumps({"1": "PREFEITO", "2": "VICE-PREFEITO", "3": "ASSESSOR"}),
         API + "/getCargos/2026/10/31": json.dumps({"3": "ASSESSOR"}),
         API + "/view/5": detalhe("39.138,15", "10.570,61"),
         API + "/view/6": detalhe("33.410,72", "8.995,57")}
PESSOAS = {"PREFEITO": [{"id": 5, "nome": "RODRIGO NEVES BARRETO", "cargo": "PREFEITO", "cpf": "***.***.***-**",
                         "vinculo": "AGENTE POLITICO", "totalBruto": "39.138,15"}],
           "VICE-PREFEITO": [{"id": 6, "nome": "ISABEL MARQUES SWAN", "cargo": "VICE-PREFEITO",
                              "cpf": "***.***.***-**", "vinculo": "AGENTE POLITICO", "totalBruto": "33.410,72"}]}


class SessaoFalsa:
    def __init__(self):
        self.cargos = []

    def texto(self, url, form=None, **kw):
        if url.endswith("/pesquisar"):
            self.cargos.append(form["cargo"])
            return json.dumps({"rows": PESSOAS.get(form["cargo"], [])})
        return ROTAS[url]


class TestNiteroi(unittest.TestCase):
    def test_instituicao(self):
        self.assertEqual(nt.instituicao(FILTRO, "MUNICIPIO DE NITEROI"), "31")
        self.assertIsNone(nt.instituicao(FILTRO, "OUTRA"))

    def test_detalhe_da_folha_de_salario(self):
        self.assertEqual(nt.ler_detalhe(detalhe("39.138,15", "10.570,61")), (39138.15, 28567.54))

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = nt.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "RODRIGO NEVES BARRETO", 39138.15, 28567.54),
                          ("2026-11", "vice-prefeito", "ISABEL MARQUES SWAN", 33410.72, 24415.15)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(s.cargos, ["PREFEITO", "VICE-PREFEITO"])   # o ASSESSOR nem é pesquisado

    def test_camara_fora(self):
        with self.assertRaises(SemConsulta):
            nt.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
