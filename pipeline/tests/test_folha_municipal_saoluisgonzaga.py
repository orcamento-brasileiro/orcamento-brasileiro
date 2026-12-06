"""Robô do site da Prefeitura de São Luís Gonzaga do Maranhão, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import saoluisgonzaga as slg

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "MA", "municipio": "São Luís Gonzaga do Maranhão", "orgao": "prefeitura", "ibge": "2111409",
         "link": slg.URL}
FORM = '<select name="ano" required class="form-select"><option value="2026">2026</option></select>'
CAB = ("<table><thead><tr><th>Mat.</th><th>Nome</th><th>CPF</th><th>Cargo</th><th>Lotação</th><th>Admissão</th>"
       "<th>CH</th><th>Competência</th><th>Bruto  </th><th>Descontos</th><th>Liquido</th></tr></thead><tbody>")


def linha(comp, nome, cargo, bruto, liq):   # como no site: sem a célula do CPF
    return (f"<tr><td>3878</td><td>{nome}</td><td>{cargo}</td><td>GABINETE</td><td>01/01/2025</td><td>30</td>"
            f"<td>{comp}</td><td>{bruto}</td><td>1.00</td><td>{liq}</td></tr>")


class TestSaoLuisGonzaga(unittest.TestCase):
    def test_ler(self):
        pagina = CAB + linha("9/2026", "EMANOEL CARVALHO FILHO", "PREFEITO", "14000.00", "10342.38") + \
            linha("8/2026", "OUTRO MES", "PREFEITO", "14000.00", "1.00") + "</tbody></table>"
        self.assertEqual(slg.ler(pagina, 2026, 9), [
            {"nome": "EMANOEL CARVALHO FILHO", "cargo": "PREFEITO", "bruto": "14000.00", "liquido": "10342.38"}])

    def test_coletar(self):
        class S:
            pedidos = []

            def texto(self, url, form=None, **kw):
                self.pedidos.append(form)
                if not form:
                    return FORM
                if (form["ano"], form["mes"], form["s"]) == ("2026", "9", "PREFEITO"):
                    return FORM + CAB + linha("9/2026", "EMANOEL CARVALHO FILHO", "PREFEITO", "14000.00",
                                              "10342.38") + linha("9/2026", "LUAN ROGERIO", "VICE PREFEITO",
                                                                  "11200.00", "4393.37") + "</tbody></table>"
                return FORM + CAB + "</tbody></table>"
        linhas, resumo = slg.coletar(ORGAO, 12, S(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-09", "prefeito", "EMANOEL CARVALHO FILHO", 14000.0, 10342.38),
                          ("2026-09", "vice-prefeito", "LUAN ROGERIO", 11200.0, 4393.37)])
        self.assertEqual(resumo["ultimo_mes"], "2026-09")

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            slg.coletar({**ORGAO, "orgao": "camara"}, 12, object(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
