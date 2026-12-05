"""Robô de Uberlândia (Power BI público do portal), sem rede."""

from __future__ import annotations

import gzip
import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import uberlandia as ub

ORGAO = {"uf": "MG", "municipio": "Uberlândia", "orgao": "prefeitura", "ibge": "3170206", "link": ub.PAINEL}
HOJE = date(2026, 12, 5)
MX = {"models": [{"id": 7, "dbName": "ds-1"}], "exploration": {"report": {"objectId": "rp-1"}}}
ESQUEMA = [{"N": "G0", "T": 1, "DN": "D0"}, {"N": "G1", "T": 1, "DN": "D1"}, {"N": "G2", "T": 1},
           {"N": "G3", "T": 4}, {"N": "M0", "T": 3}, {"N": "M1", "T": 3}]
DSR = {"results": [{"result": {"data": {"dsr": {"DS": [{
    "PH": [{"DM0": [
        {"S": ESQUEMA, "C": [0, 0, "PROCURADOR", 202611, "35725.87", "18265.55"]},
        {"C": [1, 1, 202611, 25975, 10537.25], "Ø": 4},           # cargo efetivo nulo
        {"C": [202610, 25975, 10537.25], "R": 3, "Ø": 4},           # nome e cargo repetidos da linha anterior
    ]}],
    "ValueDicts": {"D0": ["PAULO SERGIO FERREIRA", "VANDERLEI PELIZER PEREIRA"],
                   "D1": ["PREFEITO MUNICIPAL", "VICE PREFEITO"]}}]}}}}]}


class SessaoFalsa:
    def __init__(self):
        self.corpos = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        assert cabecalhos["X-PowerBI-ResourceKey"] == ub.CHAVE
        if "modelsAndExploration" in url:
            return 200, "application/json", gzip.compress(json.dumps(MX).encode())
        self.corpos.append(json_corpo)
        return 200, "application/json", json.dumps(DSR).encode()


class TestUberlandia(unittest.TestCase):
    def test_ler_dsr(self):
        self.assertEqual(ub.ler_dsr(DSR)[2],
                         ["VANDERLEI PELIZER PEREIRA", "VICE PREFEITO", None, 202610, 25975, 10537.25])

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = ub.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "PAULO SERGIO FERREIRA", 35725.87, 18265.55),
                          ("2026-11", "vice-prefeito", "VANDERLEI PELIZER PEREIRA", 25975.0, 10537.25),
                          ("2026-10", "vice-prefeito", "VANDERLEI PELIZER PEREIRA", 25975.0, 10537.25)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        corpo = s.corpos[0]
        self.assertEqual(corpo["modelId"], 7)
        q = json.dumps(corpo).lower()
        self.assertIn('"202412l"', q)   # 24 meses para trás
        for coluna in ("cpf", "nascimento", "nm_mae", "nm_pai"):
            self.assertNotIn(coluna, q)

    def test_camara_fora_do_painel(self):
        with self.assertRaises(SemConsulta):
            ub.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
