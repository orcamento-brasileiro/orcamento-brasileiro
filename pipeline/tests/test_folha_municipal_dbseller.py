"""Robô do portal da DBSeller em Angular (#/folha-pagamento), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import dbseller as db

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "RS", "municipio": "Itaqui", "orgao": "camara", "ibge": "4310603",
         "link": "https://transparencia.itaqui.rs.gov.br/#/folha-pagamento"}
SITE = "https://transparencia.itaqui.rs.gov.br/"
API = SITE + "api/folha_pagamentos"
FILTRO = ('<select id="FiltroInstituicao"><option value="">Todas</option>'
          '<option value="2">CAMARA MUNICIPAL DE ITAQUI</option>'
          '<option value="4">FUNDO DE APOSENTARIA E PENSÃO DO SERV.</option>'
          '<option value="1">PREFEITURA MUNICIPAL DE ITAQUI</option></select>')


def detalhe(bruto, desc):
    return ('<div class="tipo-folha salario"><table>'
            f'<tr><td><strong>Total Bruto</strong></td><td></td><td>{bruto}</td></tr>'
            f'<tr><td><strong>Total Descontos</strong></td><td></td><td>{desc}</td></tr></table></div>')


ROTAS = {API: FILTRO,
         API + "/getAnos/2": json.dumps({"2026": "2026"}),
         API + "/getMeses/2026/2": json.dumps({"11": "Novembro"}),
         API + "/getCargos/2026/11/2": json.dumps({"VEREADOR": "VEREADOR", "ASSESSOR": "ASSESSOR"}),
         API + "/view/9": detalhe("8.000,00", "1.500,00")}


class SessaoFalsa:
    def __init__(self, rotas=None):
        self.rotas, self.form = rotas or ROTAS, []

    def texto(self, url, form=None, **kw):
        if url.endswith("/pesquisar"):
            self.form.append(form)
            return json.dumps({"rows": [{"id": 9, "nome": "ANA VEREADORA", "cargo": "VEREADOR",
                                         "cpf": "***", "vinculo": "AGENTE POLITICO"}] if form["cargo"] == "VEREADOR"
                               else []})
        return self.rotas[url]


class TestDBSeller(unittest.TestCase):
    def test_instituicao_do_orgao(self):
        self.assertEqual(db.do_orgao(FILTRO, "camara"), ("2", "CAMARA MUNICIPAL DE ITAQUI"))
        self.assertEqual(db.do_orgao(FILTRO, "prefeitura"), ("1", "PREFEITURA MUNICIPAL DE ITAQUI"))
        so_fundo = '<select id="FiltroInstituicao"><option value="4">FUNDO MUNICIPAL</option></select>'
        self.assertIsNone(db.do_orgao(so_fundo, "prefeitura"))

    def test_portal(self):
        self.assertEqual(db.portal(ORGAO["link"]), SITE)

    def test_coleta_da_camara(self):
        s = SessaoFalsa()
        linhas, resumo = db.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "ANA VEREADORA", 8000.0, 6500.0)])
        self.assertEqual([f["cargo"] for f in s.form], ["VEREADOR"])   # o ASSESSOR nem é pesquisado
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_lista_no_formato_do_jqgrid(self):
        class Antiga(SessaoFalsa):
            def texto(self, url, form=None, **kw):
                if url.endswith("/pesquisar"):
                    return json.dumps({"rows": [{"id": "9", "cell": ["101", "ANA VEREADORA", "VEREADOR", "VEREADORES"]}]
                                       if form["cargo"] == "VEREADOR" else []})
                return super().texto(url, form, **kw)
        linhas, _ = db.coletar(ORGAO, 12, Antiga(), hoje=HOJE)
        self.assertEqual([(x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("ANA VEREADORA", "VEREADOR", 8000.0, 6500.0)])

    def test_recaptcha_vira_sem_consulta(self):
        s = SessaoFalsa({API: FILTRO + '<div class="g-recaptcha" data-sitekey="x"></div>'})
        with self.assertRaises(SemConsulta):
            db.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual(s.form, [])


if __name__ == "__main__":
    unittest.main()
