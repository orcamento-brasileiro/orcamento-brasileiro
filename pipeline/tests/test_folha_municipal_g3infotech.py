"""Robô da G3 Infotech (Câmaras do Piauí), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_g3infotech
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import g3infotech as g3

HOJE = date(2026, 12, 6)
CAM = {"uf": "PI", "municipio": "Inhuma", "orgao": "camara", "ibge": "2204709", "link": "https://inhuma.pi.leg.br/servidores"}
ENT = {"_id": "abc123", "name": "Câmara Municipal de Inhuma - PI", "type": "legislativeChamber"}


def achar(site):
    return ENT if site == "https://www.inhuma.pi.leg.br" else None


def linha(nome, cargo, lotacao, bruto, liq, mes, ano=2026):
    return {"name": nome, "position": cargo, "department": lotacao, "grossSalary": bruto, "netSalary": liq,
            "referenceMonth": mes, "referenceYear": ano, "cpf": "000.000.000-00"}


class Sessao:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.pedidos.append(q)
        assert q["governmentEntity"] == "abc123"
        mes, pagina = int(q["referenceMonth"]), int(q["page"])
        rows = []
        if (q["referenceYear"], mes) == ("2026", 10):
            rows = [[linha("ANA", "PRESIDENTE", "VEREADORES MESA DIRETORA", 9904.7, 7373.29, 10),
                     linha("BIA", "MOTORISTA", "CONTRATO TEMPORARIO", 1621, 1499.43, 10)],
                    [linha("CAIO", "NÃO INFORMADO", "DEMAIS VEREADORES", 6776.9, 2912.32, 10),
                     linha("DUDA", "VEREADOR", "DEMAIS VEREADORES", 6776.9, 5000.0, 10)]][pagina - 1]
        corpo = {"rows": rows, "pages": {"page": pagina, "lastPage": 2 if rows else 1}}
        return 200, "application/json", json.dumps(corpo).encode()


class G3(unittest.TestCase):
    def test_camara(self):
        s = Sessao()
        linhas, resumo = g3.coletar(CAM, 1, s, hoje=HOJE, achar=achar)
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "ANA", "VEREADOR - PRESIDENTE", 9904.7, 7373.29),
                          ("2026-10", "CAIO", "VEREADOR", 6776.9, 2912.32),
                          ("2026-10", "DUDA", "VEREADOR", 6776.9, 5000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})

    def test_cargo_da_mesa_so_na_camara(self):
        r = linha("ANA", "PRESIDENTE", "VEREADORES MESA DIRETORA", 1, 1, 10)
        self.assertEqual(g3.cargo_da_linha(r, "camara"), "VEREADOR - PRESIDENTE")
        self.assertEqual(g3.cargo_da_linha(r, "prefeitura"), "PRESIDENTE")

    def test_formas_do_site(self):
        self.assertIn("https://www.inhuma.pi.leg.br", g3.formas_do_site(CAM["link"]))
        self.assertIn("saojuliao.pi.leg.br", g3.formas_do_site("https://www.saojuliao.pi.leg.br/relacao"))

    def test_outro_orgao(self):
        with self.assertRaisesRegex(SemConsulta, "outro órgão"):
            g3.entidade({**CAM, "municipio": "Pedro II"}, achar)
        with self.assertRaisesRegex(SemConsulta, "outro órgão"):
            g3.entidade({**CAM, "orgao": "prefeitura"}, achar)

    def test_sem_cadastro(self):
        with self.assertRaisesRegex(SemConsulta, "não tem órgão"):
            g3.entidade(CAM, lambda site: None)


if __name__ == "__main__":
    unittest.main()
