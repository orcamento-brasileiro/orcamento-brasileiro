"""Robô da folha da Prefeitura de Aracaju, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import aracaju

ORGAO = {"uf": "SE", "municipio": "Aracaju", "orgao": "prefeitura", "ibge": "2800308",
         "link": "https://normativos.aracaju.se.gov.br/folha"}
HOJE = date(2026, 12, 5)
COMPS = [{"ano": 2026, "mes": 10, "tipo": "MENSAL", "id": 1196}, {"ano": 2026, "mes": 9, "tipo": "MENSAL", "id": 104},
         {"ano": 2025, "mes": 12, "tipo": "DECIMO", "id": 109}]


def reg(nome, cargo, funcao, bruto, liquido):
    return {"nome": nome, "cargo": cargo, "funcao": funcao, "vinculo": "Agentes Políticos", "bruto": bruto,
            "totalDescontos": 1, "liquido": liquido}


FOLHA = {(2026, 10): [reg("EMILIA CORREA SANTOS BEZERRA", "Agentes Políticos", "Prefeita", 31134.75, 22765.06),
                      reg("JOSE RICARDO MARQUES DOS SANTOS", "Vice-Prefeito", "Vice-Prefeito", 26304.44, 15314.19),
                      reg("SECRETARIO", "Agentes Políticos", "Secretario Municipal", 18489.24, 13597.06)],
         (2026, 9): [reg("EMILIA CORREA SANTOS BEZERRA", "Agentes Políticos", "Prefeita", 31134.75, 22765.06)]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if url.endswith("/competencias"):
            return json.dumps(COMPS)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        ano, mes = int(q["ano"]), int(q["mes"])
        return json.dumps({"meta": {"totalPages": 1}, "data": FOLHA.get((ano, mes), []),
                           "competencia": {"ano": ano, "mes": mes, "tipo": q["tipo"]}})


class TestAracaju(unittest.TestCase):
    def test_so_folha_mensal_da_prefeita_e_do_vice(self):
        s = SessaoFalsa()
        linhas, resumo = aracaju.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "EMILIA CORREA SANTOS BEZERRA", "Prefeita", 31134.75, 22765.06),
                          ("2026-10", "vice-prefeito", "JOSE RICARDO MARQUES DOS SANTOS", "Vice-Prefeito", 26304.44,
                           15314.19),
                          ("2026-09", "prefeito", "EMILIA CORREA SANTOS BEZERRA", "Prefeita", 31134.75, 22765.06)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # só pede as competências mensais publicadas, sempre com o vínculo de agentes políticos
        folhas = [dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)) for u in s.pedidos[1:]]
        self.assertEqual([(f["ano"], f["mes"], f["tipo"], f["vinculo"]) for f in folhas],
                         [("2026", "10", "MENSAL", "Agentes Políticos"), ("2026", "9", "MENSAL", "Agentes Políticos")])

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            aracaju.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
