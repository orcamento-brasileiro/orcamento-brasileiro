"""Robô da API de remuneração de São José do Rio Preto, sem rede (e o de Ribeirão Preto, que não visita nada)."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ribeiraopreto as rp
from orcamento_pipeline.folha_municipal.robos import riopreto as r
from orcamento_pipeline.folha_municipal.robos._mensal import antes

ORGAO = {"uf": "SP", "municipio": "São José do Rio Preto", "orgao": "prefeitura", "ibge": "3549805"}
A1, M1 = antes(date.today().year, date.today().month)
A2, M2 = antes(A1, M1)
NOMES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def comp(a, m):
    return f"{NOMES[m - 1]} / {a}"


def reg(a, m, nome, cargo, bruto, liq):
    return {"competence": comp(a, m), "company": "Prefeitura", "nome": nome, "cargo": cargo, "totalBruto": bruto,
            "totalLiquido": liq, "secretaria": "Gabinete Do Prefeito"}


class SessaoFalsa:
    def __init__(self):
        self.buscas = []

    def texto(self, url, form=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        filtros = {"competencias": [comp(A1, M1), comp(A2, M2)]}
        ano = int(q["year"])
        mes = r.NOMES_MES.index(q["month"]) + 1
        self.buscas.append(q["search"])
        if (ano, mes) not in ((A1, M1), (A2, M2)):
            return json.dumps({"registros": [], "pagination": {"totalPages": 1}, "filters": filtros})
        if q["search"] == "prefeito":
            pagina = int(q["page"])
            regs = ([reg(ano, mes, "Fabio Rogerio Candido", "Prefeito Municipal", 28564.94, 21057.32),
                     reg(ano, mes, "David M. Cardozo", "Subprefeito", 10847.64, 8212.28)] if pagina == 1 else
                    [reg(ano, mes, "Fabio F. D. Marcondes", "Vice-Prefeito", 0, 0),
                     reg(ano, mes, "Rodrigo R. Carmona", "Secretario Chefe Do Gabinete Do Prefeito", 20064.94, 1)])
            return json.dumps({"registros": regs, "pagination": {"page": pagina, "totalPages": 2},
                               "filters": filtros})
        return json.dumps({"registros": [reg(ano, mes, "Fabio F. D. Marcondes", "Vice-Prefeito", 0, 0),
                                         reg(ano, mes, "Fabio F. D. Marcondes", "Secretario", 20064.94, 14894.82)],
                           "pagination": {"totalPages": 1}, "filters": filtros})


class TestRioPreto(unittest.TestCase):
    def test_competencia(self):
        self.assertEqual(r.competencia("Março / 2026"), (2026, 3))
        self.assertEqual(r.competencia("Outubro / 2026"), (2026, 10))
        self.assertIsNone(r.competencia("x"))

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = r.coletar(ORGAO, 12, s)
        c1 = f"{A1}-{M1:02d}"
        do_mes = sorted((x.mandato, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas if x.competencia == c1)
        self.assertEqual(do_mes, [
            ("prefeito", "Fabio Rogerio Candido", 28564.94, 21057.32, ""),
            ("vice-prefeito", "Fabio F. D. Marcondes", 0.0, 0.0, "recebe como Secretario: bruto R$ 20064,94")])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"], len(linhas)), (c1, 2, 4))


class TestRibeiraoPreto(unittest.TestCase):
    def test_sem_consulta_sem_visitar(self):
        for org in ("prefeitura", "camara"):
            with self.assertRaises(SemConsulta):
                rp.coletar({"uf": "SP", "municipio": "Ribeirão Preto", "orgao": org, "ibge": "3543402"}, 12)


if __name__ == "__main__":
    unittest.main()
