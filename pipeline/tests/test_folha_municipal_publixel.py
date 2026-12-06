"""Testes do robô da Publixel (GO e TO), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_publixel
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import publixel

PREF = {"ibge": "5221452", "uf": "GO", "municipio": "Trombas", "orgao": "prefeitura", "empresa": "publixel",
        "link": "https://trombas.go.gov.br/transparencia/servidores"}
HTML = '<html><script type="module" crossorigin src="/transparencia/assets/index-7cd55f03.js"></script></html>'
JS = 'baseURL:"https://api-transparencia.publixel.com.br"});pt.interceptors.request.use(e=>(e.headers["x-tenant-id"]="trombas",e));'
HOJE = date.today()


def reg(nome, cargo, bruto=None, liquido=None):
    r = {"nome": nome, "cargo": cargo, "cpf": "xxx.823.321-xx", "tipoDeVinculo": "Prefeito", "situacao": "Ativo"}
    if bruto is not None:
        r |= {"proventos": bruto, "descontos": bruto - liquido, "totalLiquido": liquido}
    return r


class SessaoFalsa:
    def __init__(self, folhas, html=HTML, js=JS):
        self.folhas, self.html, self.js, self.pedidos = folhas, html, js, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        if url.endswith("/transparencia/servidores"):
            return 200, "text/html", self.html.encode()
        if url.endswith(".js"):
            return 200, "text/javascript", self.js.encode()
        assert url.startswith(publixel.API) and cabecalhos["x-tenant-id"] == "trombas", url
        q = parse_qs(urlsplit(url).query)
        regs = self.folhas.get((int(q["ano"][0]), int(q["mes"][0])), [])
        return 200, "application/json", json.dumps({"total": len(regs), "registros": regs}).encode()


def mes_antes(a, m):
    return (a - 1, 12) if m == 1 else (a, m - 1)


class TestPublixel(unittest.TestCase):
    def test_tenant_do_javascript(self):
        self.assertEqual(publixel.tenant(SessaoFalsa({}), PREF["link"]), "trombas")

    def test_sem_portal(self):
        with self.assertRaises(SemConsulta):
            publixel.tenant(SessaoFalsa({}, html="<html></html>"), PREF["link"])

    def test_coletar_pula_mes_sem_valor_e_fica_com_prefeito_e_vice(self):
        anterior = mes_antes(HOJE.year, HOJE.month)
        folhas = {(HOJE.year, HOJE.month): [reg("DELVAIR", "PREFEITO MUNICIPAL")],   # aberto, ainda sem valor
                  anterior: [reg("DELVAIR", "PREFEITO MUNICIPAL", 15000, 5850.71),
                             reg("POLLYANA", "VICE - PREFEITO", 7500, 3174.24),
                             reg("EDILEIA", "Assessor Especial do Prefeito II", 1621, 1499.43),
                             reg("JOAO", "MOTORISTA")]}
        linhas, resumo = publixel.coletar(PREF, 1, SessaoFalsa(folhas))
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("DELVAIR", "prefeito", 15000.0, 5850.71), ("POLLYANA", "vice-prefeito", 7500.0, 3174.24)])
        self.assertEqual(resumo["ultimo_mes"], "%d-%02d" % anterior)
        self.assertIn("tenant trombas", resumo["consulta"])

    def test_cpf_nao_sai(self):
        self.assertNotIn("cpf", publixel.linhas([reg("A", "PREFEITO", 1, 1)])[0])


if __name__ == "__main__":
    unittest.main()
