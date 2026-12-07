"""Robô do portal da Ortrel (Câmara de Valparaíso de Goiás, GO), sem rede."""

from __future__ import annotations

import json
import urllib.parse
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ortrel

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "GO", "municipio": "Valparaíso de Goiás", "orgao": "camara", "ibge": "5221858",
         "link": "https://transparencia.exemplo.go.gov.br/rh/folha_de_pagamento"}


def reg(nome, cargo, ano, mes, prov, liq):
    return {"nome": nome, "cpf": "***.456.789-**", "cargo": cargo, "proventos": prov, "descontos": 1.0,
            "total_liquido": liq, "ano": str(ano), "mes": f"{mes:02d}", "itens": []}


class SessaoFalsa:
    def __init__(self, status=200):
        self.status, self.pedidos = status, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        if self.status != 200:
            return self.status, "", b"{}"
        dados = [reg("ANA VEREADORA", "AGENTE POLITICO - VEREADOR", 2026, 12, 17146.81, 12000.5),
                 reg("BETO SUPLENTE", "SUPLENTE - VEREADOR", 2026, 12, 17146.81, 12000.5),
                 reg("CAIO SERVIDOR", "ASSESSOR", 2026, 12, 3000, 2500),
                 reg("ANA VEREADORA", "AGENTE POLITICO - VEREADOR", 2026, 11, 17146.81, 12001.0)]
        return 200, "application/json", json.dumps({"folhaPagamento": dados}).encode()


class TestOrtrel(unittest.TestCase):
    def test_api(self):
        self.assertEqual(ortrel.api(ORGAO["link"]),
                         "https://api.transparencia.exemplo.go.gov.br/api/dados/rh/folha_de_pagamento")

    def test_uma_chamada_e_so_vereador_titular(self):
        s = SessaoFalsa()
        linhas, resumo = ortrel.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-12", "vereador", "ANA VEREADORA", 17146.81, 12000.5),
                          ("2026-11", "vereador", "ANA VEREADORA", 17146.81, 12001.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-12", 2))
        self.assertEqual(len(s.pedidos), 1)
        self.assertNotIn("Authorization", s.pedidos[0][1])   # o robô não manda o token do JS
        self.assertFalse(any("456.789" in str(vars(x)) for x in linhas))

    def test_api_paginada_busca_o_cargo_ano_a_ano(self):
        # prefeituras de Acreúna, Simolândia e Terezópolis: a API nova pagina e só filtra por ano e busca
        class Paginada:
            def __init__(self):
                self.q = []

            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
                self.q.append(q)
                pag = {"pagina": 1, "limit": 10, "totalPaginas": 2}
                if not q:
                    regs = [reg("ZE SERVIDOR", "MOTORISTA", 2026, 11, 3000, 2500)]
                elif q == {"ano": "2026", "busca": "PREFEITO", "page": "1", "limit": "100"}:
                    regs = [reg("LIA PREFEITA", "PREFEITO MUNICIPAL", 2026, 11, 25000, 18000),
                            reg("RUI SUBPREFEITO", "SUB-PREFEITO DO DISTRITO", 2026, 11, 8000, 6000)]
                elif q == {"ano": "2026", "busca": "PREFEITO", "page": "2", "limit": "100"}:
                    regs = [reg("LIA PREFEITA", "PREFEITO MUNICIPAL", 2026, 10, 25000, 18100)]
                else:
                    regs, pag = [], {"pagina": 1, "limit": 100, "totalPaginas": 0}
                return 200, "application/json", json.dumps({"folhaPagamento": regs, "paginacao": pag}).encode()

        s = Paginada()
        pref = {**ORGAO, "municipio": "Acreúna", "orgao": "prefeitura"}
        linhas, resumo = ortrel.coletar(pref, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "LIA PREFEITA", 18000.0), ("2026-10", "prefeito", "LIA PREFEITA", 18100.0)])
        self.assertEqual({q.get("ano") for q in s.q[1:]}, {"2026", "2025", "2024"})

    def test_api_com_token_fica_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            ortrel.coletar(ORGAO, 12, SessaoFalsa(401), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
