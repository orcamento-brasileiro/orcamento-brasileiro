"""Robô do portal Inertia da folha (Prefeitura e Câmara de Ji-Paraná, RO), sem rede."""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import publicaro as pr

HOJE = date(2026, 12, 6)
PREFEITURA = {"uf": "RO", "municipio": "Ji-Paraná", "orgao": "prefeitura", "ibge": "1100122",
              "link": "https://transparencia.exemplo.ro.gov.br/folha-pagamento"}
CAMARA = {**PREFEITURA, "orgao": "camara"}
INICIO = {"version": "v123", "props": {
    "empresasSip": [{"CODIGO": 1, "TIPO": 1, "NOME": "PREFEITURA"}, {"CODIGO": 2, "TIPO": 2, "NOME": "CAMARA"}],
    "vinculos": [{"CODIGO": 5, "NOMEVINCULO": "AGENTE POLÍTICO"}, {"CODIGO": 6, "NOMEVINCULO": "EFETIVO"}]}}
REFS = [{"CODIGO": 1, "TIPONOME": "FOLHA MENSAL"}, {"CODIGO": 3, "TIPONOME": "13º SALÁRIO"}]


def serv(nome, cargo, mes, ref, total):
    return {"NOME": nome, "NOMECARGO": cargo, "ANO": 2026, "MES": mes, "REFERENCIA": ref, "TOTALPROVENTOS": total,
            "CPF": "***.456.789-**"}


DADOS = {("1", "11"): [serv("ANA PREFEITA", "PREFEITO", 11, 3, 39600), serv("ANA PREFEITA", "PREFEITO", 11, 1, 39600),
                       serv("BETO VICE", "VICE-PREFEITO", 11, 1, 23200)],
         ("2", "11"): [serv("CAIO VEREADOR", "VEREADORES", 11, 1, 15000), serv("DIA ASSESSORA", "ASSESSOR", 11, 1, 3000)]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        return f'<div id="app" data-page="{html.escape(json.dumps(INICIO))}"></div>'

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.pedidos.append((q, cabecalhos))
        d = DADOS.get((q["empresa"], q["referencia_mes"]), []) if q["referencia_ano"] == "2026" else []
        if "tipo_referencia" in q:
            d = [x for x in d if str(x["REFERENCIA"]) == q["tipo_referencia"]]
        else:
            d = d[:1]   # sem o tipo, o portal mostra a primeira folha do mês (aqui, o 13º)
        props = {"referencias": REFS if d else [], "servidores": {"data": d, "last_page": 1}}
        return 200, "application/json", json.dumps({"props": props}).encode()


class TestPublicaro(unittest.TestCase):
    def test_prefeitura_folha_mensal_dos_agentes_politicos(self):
        s = SessaoFalsa()
        linhas, resumo = pr.coletar(PREFEITURA, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "ANA PREFEITA", 39600.0, None),
                          ("2026-11", "vice-prefeito", "BETO VICE", 23200.0, None)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        q, cab = s.pedidos[0]
        self.assertEqual((q["empresa"], q["vinculo"], cab["X-Inertia"], cab["X-Inertia-Version"]),
                         ("1", "5", "true", "v123"))
        self.assertFalse(any("456.789" in str(vars(x)) for x in linhas))

    def test_camara_sem_filtro_de_vinculo(self):
        s = SessaoFalsa()
        linhas, _ = pr.coletar(CAMARA, 12, s, hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome, x.bruto) for x in linhas], [("vereador", "CAIO VEREADOR", 15000.0)])
        self.assertTrue(all(q["empresa"] == "2" and "vinculo" not in q for q, _ in s.pedidos))

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            pr.coletar({**PREFEITURA, "link": "https://transparencia.exemplo.ro.gov.br/"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
