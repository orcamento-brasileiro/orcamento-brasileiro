"""Robô do portal da Prefeitura de Santarém, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import santarem as st

ORGAO = {"uf": "PA", "municipio": "Santarém", "orgao": "prefeitura", "ibge": "1506807",
         "link": "https://transparencia.santarem.pa.gov.br/servidores/folha-de-pagamento"}
COMPETENCIAS = {"Exercício 2026": [{"exercise": 2026, "month": "09"}, {"exercise": 2026, "month": "10"}],
                "Exercício 2025": [{"exercise": 2025, "month": "12"}]}
ROLES = {"data": [{"id": 1458, "label": "CHEFE DE GABINETE DO PREFEITO"}, {"id": 2822, "label": "PREFEITO(A)"},
                  {"id": 600, "label": "VICE-PREFEITO"}, {"id": 599, "label": "VICE-DIRETOR(A) DE ESCOLA"}]}


def pessoa(nome, cargo, bruto, liq):
    return {"movement": {"earnings": f"R$ {bruto}", "discounts": "R$ 1.00", "net_salary": f"R$ {liq}"},
            "person": {"name": nome, "cpf": "***.123.456-**"},
            "lotation": {"role": cargo, "bond": "AGENTE POLÍTICO"}}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.endswith("payroll/competencies"):
            d = COMPETENCIAS
        elif "/payroll/roles/" in u.path:
            d = ROLES
        elif "/payroll/competency/2026/10" in u.path:
            d = {"data": {"PREFEITO(A)": [pessoa("JOSE MARIA TAPAJOS", "PREFEITO(A)", "25500.00", "18679.88")],
                          "VICE-PREFEITO": [pessoa("CARLOS EDUARDO CARDOSO MARTINS", "VICE-PREFEITO", "18000.00",
                                                   "6908.46")]}.get(q["role"], []),
                 "meta": {"last_page": 1}}
        elif "/payroll/competency/2026/9" in u.path:
            d = {"data": [pessoa("JOSE MARIA TAPAJOS", "PREFEITO(A)", "25500.00", "18679.88")] if q["role"] ==
                 "PREFEITO(A)" else [], "meta": {"last_page": 1}}
        else:
            d = {"data": [], "meta": {"last_page": 1}}
        return 200, "application/json", json.dumps(d).encode()


class TestSantarem(unittest.TestCase):
    def test_so_prefeito_e_vice_pelo_nome_do_cargo(self):
        s = SessaoFalsa()
        linhas, resumo = st.coletar(ORGAO, 2, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "JOSE MARIA TAPAJOS", 25500.0, 18679.88),
                          ("2026-10", "vice-prefeito", "CARLOS EDUARDO CARDOSO MARTINS", 18000.0, 6908.46),
                          ("2026-09", "prefeito", "JOSE MARIA TAPAJOS", 25500.0, 18679.88)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        roles = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)).get("role") for u in s.urls}
        self.assertEqual(roles - {None}, {"PREFEITO(A)", "VICE-PREFEITO"})
        # mês fora da lista de competências não é pedido
        self.assertFalse(any("/2026/11" in u or "/2026/12" in u for u in s.urls))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            st.coletar({**ORGAO, "orgao": "camara"}, 2, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
