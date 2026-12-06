"""Testes do robô da folha do portaisgov.com.br (Prefeitura de Gurupi), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_portaisgov
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portaisgov as pg

LINK = "https://portaisgov.com.br/folha-pagamento?orgao=2601&v=84"
PREF = {"ibge": "1709500", "uf": "TO", "municipio": "Gurupi", "orgao": "prefeitura", "empresa": "portaisgov",
        "link": LINK}
PAGINA = ("<script>const PROXY='https://gurupi-proxy.exemplo.workers.dev'; "
          "function orgaoAtual(){return new URLSearchParams(location.search).get('orgao')||'2601'}</script>")
HOJE = date.today()


def reg(nome, cargo, prov=1621, liq=1463):
    return {"nome_servidor": nome, "nome_cargo": cargo, "cpf": "***.***.***-04", "data_admissao": "2012-10-01",
            "nome_vinculo": "ELETIVO", "situacao_funcionario": "Ativo", "proventos": prov, "liquido": liq}


class SessaoFalsa:
    def __init__(self, folhas, pagina=PAGINA, por_pagina=2):
        self.folhas, self.pagina, self.por_pagina, self.pedidos = folhas, pagina, por_pagina, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if url.startswith("https://portaisgov.com.br/"):
            return 200, "text/html", self.pagina.encode()
        q = parse_qs(urlsplit(url).query)
        assert q["orgao"] == ["2601"] and q["isFolhaPaga"] == ["true"], url
        todos = self.folhas.get((int(q["anoInicial"][0]), int(q["mesInicial"][0])), [])
        p = int(q["pagina"][0])
        dados = todos[(p - 1) * self.por_pagina:p * self.por_pagina]
        return 200, "application/json", json.dumps({"ok": True, "totalRegistros": len(todos), "data": dados}).encode()


class TestPortaisgov(unittest.TestCase):
    def setUp(self):
        pg.POR_PAGINA = 2   # páginas pequenas no teste

    def tearDown(self):
        pg.POR_PAGINA = 1000

    def test_proxy_e_orgao_da_pagina(self):
        self.assertEqual(pg.proxy_e_orgao(SessaoFalsa({}), LINK), ("https://gurupi-proxy.exemplo.workers.dev", "2601"))
        self.assertEqual(pg.proxy_e_orgao(SessaoFalsa({}), "https://portaisgov.com.br/folha-pagamento")[1], "2601")
        with self.assertRaises(SemConsulta):
            pg.proxy_e_orgao(SessaoFalsa({}, pagina="<html></html>"), LINK)
        with self.assertRaises(SemConsulta):
            pg.proxy_e_orgao(SessaoFalsa({}), "https://outro.gov.br/folha")

    def test_coletar_percorre_as_paginas_e_fica_com_prefeito_e_vice(self):
        folhas = {(HOJE.year, HOJE.month): [reg("ABEL", "APOSENTADO(A) - SM"), reg("JOSI", "PREFEITO MUNICIPAL", 24504.27, 17712.93),
                                            reg("ANA", "MOTORISTA"), reg("ADA", "VICE PREFEITO MUNICIPAL", 19603.41, 14164.16),
                                            reg("BIA", "VEREADOR")]}
        s = SessaoFalsa(folhas)
        linhas, resumo = pg.coletar(PREF, 1, s)
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("ADA", "vice-prefeito", 19603.41, 14164.16), ("JOSI", "prefeito", 24504.27, 17712.93)])
        self.assertEqual(sum("pagina=" in u for u in s.pedidos), 3)
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")

    def test_cpf_e_admissao_nao_saem(self):
        r = pg.linhas([reg("JOSI", "PREFEITO MUNICIPAL")])[0]
        self.assertNotIn("cpf", r)
        self.assertNotIn("2012-10-01", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
