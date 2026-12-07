"""Testes do robô da FL Sistemas, sem rede: a grade do Scriptcase (sem ler o CPF) e o filtro da competência.

    uv run -q python -m unittest tests.test_folha_municipal_flsistemas
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import flsistemas

CAMARA = {"ibge": "2301257", "uf": "CE", "municipio": "Araripe", "orgao": "camara",
          "link": "https://araripe.flsistemas.net/transparencia/grid_rh/grid_rh.php"}


def celula(campo, i, valor):
    return f'<span id="id_sc_field_{campo}_{i}" class="x">{valor}</span>'


def grade(linhas):
    out = []
    for i, (nome, cargo, valor, comp) in enumerate(linhas, 1):
        out += [celula("nome", i, nome), celula("cpf", i, "***.123.456-**"), celula("cargo", i, cargo),
                celula("totproventos", i, valor), celula("situacao", i, "ATIVO"), celula("competencia", i, comp)]
    return json.dumps({"setValue": [{"field": "grid", "value": "".join(out)}]})


class Sessao:
    def __init__(self, meses):
        self.meses, self.pedidos = meses, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if form is None:
            return '<form><input type="hidden" name="script_case_init" value="1234"></form>'
        if form["opc"] == "grid_search":
            return grade(self.meses.get(form["parm"].rsplit("_", 1)[1], []))
        return grade([])


class TesteFlSistemas(unittest.TestCase):
    def test_ler_grade_nao_le_cpf(self):
        h = json.loads(grade([("ANA", "VEREADOR", "8.749,33", "10/2026")]))["setValue"][0]["value"]
        linhas = flsistemas.ler_grade(h)
        self.assertEqual(linhas, [{"nome": "ANA", "cargo": "VEREADOR", "totproventos": "8.749,33",
                                   "situacao": "ATIVO", "competencia": "10/2026"}])
        self.assertNotIn("cpf", linhas[0])

    def test_coletar(self):
        s = Sessao({"10/2026": [("ANA", "VEREADOR", "8.749,33", "10/2026"),
                                ("BETO", "ASSESSOR", "2.000,00", "10/2026"),
                                ("CARLA", "VEREADORA", "9.901,91", "09/2026")]})
        linhas, resumo = flsistemas.coletar(CAMARA, 1, flsistemas.Grade(CAMARA["link"], s), hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.competencia, x.bruto) for x in linhas], [("ANA", "2026-10", 8749.33)])
        self.assertEqual(s.pedidos[1][0], "https://araripe.flsistemas.net/transparencia/grid_rh/index.php")
        self.assertEqual(s.pedidos[1][1]["parm"], "200")

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            flsistemas.Grade("https://outro.com.br/x.php")


if __name__ == "__main__":
    unittest.main()
