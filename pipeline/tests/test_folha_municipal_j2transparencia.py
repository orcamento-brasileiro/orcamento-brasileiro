"""Testes do robô da J2 Transparência, sem rede: a API de servidores (sem ler o CPF) e a folha não carregada.

    uv run -q python -m unittest tests.test_folha_municipal_j2transparencia
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import j2transparencia as j2

CAMARA = {"ibge": "2700706", "uf": "AL", "municipio": "Belém", "orgao": "camara",
          "link": "https://transparencia.belem.al.leg.br/"}


class Sessao:
    def __init__(self, por_mes):
        self.por_mes, self.urls = por_mes, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        ano, mes = (int(x.split("=")[1]) for x in url.split("?")[1].split("&"))
        return 200, "application/json", json.dumps(self.por_mes.get((ano, mes))).encode()


class TesteJ2(unittest.TestCase):
    def test_ler_api_nao_le_cpf(self):
        d = json.dumps({"Servidores": [{"nome": "ANA", "cpf": "***.111.222-**", "cargo": "VEREADOR",
                                        "regime": "ELETIVO", "bruto": "6000,00", "liquido": "5000,00"}]})
        self.assertEqual(j2.ler_api(d), [{"nome": "ANA", "cargo": "VEREADOR", "bruto": "6000,00",
                                          "liquido": "5000,00", "situacao": "ELETIVO"}])
        self.assertEqual(j2.ler_api("null"), [])

    def test_coletar(self):
        s = Sessao({(2026, 11): {"Servidores": [{"nome": "ANA", "cargo": "VEREADOR", "bruto": "6000,00",
                                                 "liquido": "5000,00"},
                                                {"nome": "BIA", "cargo": "ASSESSOR", "bruto": "1", "liquido": "1"}]}})
        linhas, resumo = j2.coletar(CAMARA, 1, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.competencia, x.bruto, x.liquido) for x in linhas],
                         [("ANA", "2026-11", 6000.0, 5000.0)])
        self.assertTrue(s.urls[0].startswith("https://transparencia.belem.al.leg.br/api/servidores.php?ano=2026"))

    def test_nada_carregado(self):
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha carregada"):
            j2.coletar(CAMARA, 12, Sessao({}), hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
