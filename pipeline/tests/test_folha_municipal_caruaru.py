"""Robô do portal da Câmara de Caruaru, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import caruaru as cr

ORGAO = {"uf": "PE", "municipio": "Caruaru", "orgao": "camara", "ibge": "2604106",
         "link": "https://transparencia.caruaru.pe.leg.br/folha"}


def linha(nome, cargo, lotacao, venc, liq):
    return {"matricula": "1", "cpf": "00000000000", "nome": nome, "cargo": cargo, "lotacao": lotacao,
            "descricao": "Eletivo", "vencimentos": venc, "valor_liquido_f": liq}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.endswith("/folha/anos"):
            d = ["2026", "2025"]
        elif u.path.endswith("/folha/meses/2026"):
            d = [13, 10, 9]
        elif u.path.endswith("/folha/dados"):
            rows = []
            if (q["ano"], q["mes"]) == ("2026", "10"):
                rows = [linha("WALTER CARDOSO LEITE", "VEREADOR", "GABINETE VEREADOR WALTER", "19340.00", "4.532,43"),
                        linha("FULANO ASSESSOR", "ASSESSOR PARLAMENTAR", "GABINETE VEREADOR WALTER", "3000.00",
                              "2.700,00")]
            elif (q["ano"], q["mes"]) == ("2026", "9"):
                rows = [linha("WALTER CARDOSO LEITE", "VEREADOR", "GABINETE VEREADOR WALTER", "19340.00", "4.600,00")]
            d = {"rows": rows, "total": len(rows), "page": 1, "perPage": 100}
        else:
            return 404, "", b""
        return 200, "application/json", json.dumps(d).encode()


class TestCaruaru(unittest.TestCase):
    def test_so_vereadores_e_so_meses_publicados(self):
        s = SessaoFalsa()
        linhas, resumo = cr.coletar(ORGAO, 12, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas],
                         [("2026-10", "WALTER CARDOSO LEITE", 19340.0, 4532.43, "Eletivo"),
                          ("2026-09", "WALTER CARDOSO LEITE", 19340.0, 4600.0, "Eletivo")])
        self.assertEqual(resumo["meses_publicados"], 2)
        dados = [dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)) for u in s.urls if "/dados" in u]
        self.assertEqual({(d["mes"], d["busca"]) for d in dados}, {("10", "VEREAD"), ("9", "VEREAD")})
        self.assertFalse(any("cpf" in vars(x) for x in linhas))

    def test_prefeitura_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            cr.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
