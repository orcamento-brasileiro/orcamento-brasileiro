"""Robô do portal de remunerações da Prefeitura de Caxias do Sul, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import caxiasdosul as cx

ORGAO = {"uf": "RS", "municipio": "Caxias do Sul", "orgao": "prefeitura", "ibge": "4305108",
         "link": "https://remuneracoes.caxias.rs.gov.br/"}


def mes_atras(n: int) -> tuple[int, int]:
    h = date.today()
    i = h.year * 12 + h.month - 1 - n
    return i // 12, i % 12 + 1


A1, A2 = mes_atras(0), mes_atras(1)
R1, R2 = "%d-%02d-01" % A1, "%d-%02d-01" % A2
API = {"status": "success", "response": [
    {"reference": {"value": R1}, "categories": [{"value": "estagiarios"}, {"value": "mensal"}]},
    {"reference": {"value": R2[:8] + "02"}, "categories": [{"value": "suplementar-mensal"}]},
    {"reference": {"value": R2}, "categories": [{"value": "mensal"}, {"value": "13-salario"}]},
]}
META = {"response": {"columns": {"employee": [
    {"key": "nome"},
    {"key": "cargo", "options": {"filterValues": ["ADMINISTRADOR", "PREFEITO MUNICIPAL", "SUBPREFEITO",
                                                  "VICE PREFEITO MUNICIPAL"]}}]}}}


def rec(nome, cargo, bruto, liq):
    return {"id": "x", "nome": nome, "cargo": cargo, "folha": {"total_bruto": bruto, "descontos": 1.0,
                                                                  "total_liquido": liq}}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        if url.endswith("/api"):
            return json.dumps(API)
        if url.endswith("/meta"):
            return json.dumps(META)
        if "/mensal?" in url:
            if R1.replace("-", "/") in url:
                rs = [rec("ADILO ANGELO DIDOMENICO", "PREFEITO MUNICIPAL", 28959.55, 21188.05),
                      rec("EDSON HUMBERTO NESPOLO", "VICE PREFEITO MUNICIPAL", 20282.72, 14949.49)]
            else:
                rs = [rec("ADILO ANGELO DIDOMENICO", "PREFEITO MUNICIPAL", 28959.55, 21188.05)]
            return json.dumps({"status": "success", "response": {"records": rs, "total": len(rs)}})
        raise AssertionError(url)


class TestCaxiasDoSul(unittest.TestCase):
    def test_referencias_so_mensal(self):
        self.assertEqual(cx.referencias(API), {A1: R1, A2: R2})

    def test_cargos_de_mandato(self):
        self.assertEqual(cx.cargos_de_mandato(META, {"prefeito", "vice-prefeito"}),
                         ["PREFEITO MUNICIPAL", "VICE PREFEITO MUNICIPAL"])

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = cx.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            ("%d-%02d" % A1, "prefeito", "ADILO ANGELO DIDOMENICO", 28959.55, 21188.05),
            ("%d-%02d" % A1, "vice-prefeito", "EDSON HUMBERTO NESPOLO", 20282.72, 14949.49),
            ("%d-%02d" % A2, "prefeito", "ADILO ANGELO DIDOMENICO", 28959.55, 21188.05)])
        self.assertEqual(resumo["meses_publicados"], 2)
        # o filtro de cargo pede só os de mandato (SUBPREFEITO fica fora)
        pedido = [u for u in s.urls if "/mensal?" in u][0]
        self.assertIn("cargo=PREFEITO%20MUNICIPAL,VICE%20PREFEITO%20MUNICIPAL", pedido)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            cx.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
