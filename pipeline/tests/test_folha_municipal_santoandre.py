"""Robô da folha da Prefeitura de Santo André, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import santoandre as sa
from orcamento_pipeline.folha_municipal.robos._mensal import antes

ORGAO = {"uf": "SP", "municipio": "Santo André", "orgao": "prefeitura", "ibge": "3547809"}
A1, M1 = antes(date.today().year, date.today().month)
A2, M2 = antes(A1, M1)


def tabela(*linhas):
    cab = ("<table><tr> <td><b>Funcionário:</b></td> <td><b>Cargo:</b></td> <td><b>Categoria:</b></td> "
           "<td><b>Salário Base/Subsídios:</b></td> <td><b>Salário Líquido:</b></td></tr>")
    corpo = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in ln) + "</tr>" for ln in linhas)
    total = "<tr><td colspan='3'> Total: </td><td> R$ 1,00 </td><td> R$ 1,00 </td></tr></table>"
    return cab + corpo + total


class SessaoFalsa:
    def __init__(self):
        self.cargos_pedidos = []

    def texto(self, url, form=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        op = q["tip_opcao"]
        if op == "list_cargo":
            return json.dumps(["A ;     3088,", "ASSESSOR ESPECIAL DO PREFEITO", "PREFEITO", "VICE-PREFEITO"])
        if op == "list_ano":
            return json.dumps([str(a) for a in sorted({A1, A2})])
        if op == "list_mes":
            return json.dumps([f"{m:02d}" for a, m in ((A1, M1), (A2, M2)) if a == int(q["num_ano"])])
        if op == "write_funcionario_2":
            self.cargos_pedidos.append(q["dsc_cargo"])
            if q["dsc_cargo"] == "PREFEITO":
                return json.dumps(tabela(["GILVAN F. S. JUNIOR", "PREFEITO", "PREFEITO", "R$ 41.463,62",
                                          "R$ 30.141,56"]))
            return json.dumps(tabela(["SILVANA M. L. MEDEIROS", "VICE-PREFEITO", "VICE PREFEITO", "R$ 27.305,79",
                                      "R$ 19.964,50"]))
        raise AssertionError(url)


class TestSantoAndre(unittest.TestCase):
    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = sa.coletar(ORGAO, 12, s)
        c1 = f"{A1}-{M1:02d}"
        self.assertEqual(sorted((x.mandato, x.nome, x.bruto, x.liquido) for x in linhas if x.competencia == c1),
                         [("prefeito", "GILVAN F. S. JUNIOR", 41463.62, 30141.56),
                          ("vice-prefeito", "SILVANA M. L. MEDEIROS", 27305.79, 19964.5)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"], len(linhas)), (c1, 2, 4))
        self.assertEqual(set(s.cargos_pedidos), {"PREFEITO", "VICE-PREFEITO"})

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            sa.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
