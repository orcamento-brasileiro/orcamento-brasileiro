"""Robô dos sites de Câmara da DocXpert (Câmara de Barcarena, PA), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import docxpert as dx

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "PA", "municipio": "Barcarena", "orgao": "camara", "ibge": "1501303",
         "link": "https://www.exemplo.pa.leg.br/pg-folhapag2.php"}
CAB = ("<table><thead><tr><th>Nome</th><!--<th>CPF</th>--><th>Sal Bruto</th><th>Sal Base</th><th>Vantagens</th>"
       "<th>Descontos</th><th>Líquido</th></tr></thead><tbody>")


def linha(nome, cargo, bruto, liquido):
    return (f"<tr><td>{nome}<br><span>{cargo}</span></td><!--<td>***.456.789-**</td>--><td>{bruto}</td>"
            f"<td>{bruto}</td><td>0,00</td><td>1,00</td><td>{liquido}</td></tr>")


class SessaoFalsa:
    def __init__(self, status=200):
        self.status, self.pedidos = status, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        if self.status != 200:
            return self.status, "", b""
        if "mes=10" in url:
            corpo = CAB + linha("ANA VEREADORA", "VEREADOR", "15.500,00", "11.000,00") + \
                linha("BETO ASSESSOR", "ASSESSOR PARLAMENTAR", "3.000,00", "2.700,00") + "</tbody></table>"
        else:
            corpo = CAB + "</tbody></table>"
        return 200, "text/html", corpo.encode()


class TestDocXpert(unittest.TestCase):
    def test_vereadores_do_mes(self):
        s = SessaoFalsa()
        linhas, resumo = dx.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ANA VEREADORA", "VEREADOR", 15500.0, 11000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        url, cab = s.pedidos[0]
        self.assertTrue(url.startswith("https://www.exemplo.pa.leg.br/buscaRemuneracao.php?ano=2026&mes=12"))
        self.assertEqual(cab["X-Requested-With"], "XMLHttpRequest")

    def test_sem_a_consulta_e_prefeitura(self):
        with self.assertRaises(SemConsulta):
            dx.coletar(ORGAO, 12, SessaoFalsa(404), hoje=HOJE)
        with self.assertRaises(SemConsulta):
            dx.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
