"""Robô do portal da Integral Tecnologia (Câmara de Caucaia), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import integraltecnologia as it

ORGAO = {"uf": "CE", "municipio": "Caucaia", "orgao": "camara", "ibge": "2303709",
         "link": "https://transparencia.integraltecnologia.tec.br/3"}


def f(nome, cargo, prov, liq):
    return {"matricula": 1, "nome": nome, "orgao": "CAMARA MUNICIPAL DE CAUCAIA", "setor": "Camara Municipal de Caucaia",
            "cargo": cargo, "provento": prov, "desconto": 1.0, "liquido": liq}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        if url.endswith("entidade/meses/3"):
            d = ["102026", "132025", "112026", "122025"]
        elif url.endswith("funcionario/3/11/2026"):
            d = [f("ANTONIO LUIZ DE ARAUJO MENEZES", "VEREADOR-PRESIDENTE", 41730.0, 16394.56),
                 f("CARLOS AUGUSTO MEDEIROS DE SOUSA", "VEREADOR(A)", 35472.0, 13989.46),
                 f("MARIA DE LOURDES", "CHEFE DE GABINETE DA PRESIDENCIA C-13", 13800.0, 7483.7)]
        elif url.endswith("funcionario/3/10/2026"):
            d = [f("CARLOS AUGUSTO MEDEIROS DE SOUSA", "VEREADOR 1\" SECRETARIO", 35472.0, 13989.46)]
        else:
            d = []
        return 200, "application/json", json.dumps(d).encode()


class TestIntegral(unittest.TestCase):
    def test_entidade_do_link(self):
        self.assertEqual(it.entidade("https://transparencia.integraltecnologia.tec.br/3"), "3")
        with self.assertRaises(SemConsulta):
            it.entidade("https://transparencia.integraltecnologia.tec.br/")
        with self.assertRaises(SemConsulta):
            it.entidade("https://outro.com.br/3")

    def test_so_vereadores_dos_meses_publicados(self):
        s = SessaoFalsa()
        linhas, resumo = it.coletar(ORGAO, 2, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "ANTONIO LUIZ DE ARAUJO MENEZES", "VEREADOR-PRESIDENTE", 41730.0, 16394.56),
                          ("2026-11", "CARLOS AUGUSTO MEDEIROS DE SOUSA", "VEREADOR(A)", 35472.0, 13989.46),
                          ("2026-10", "CARLOS AUGUSTO MEDEIROS DE SOUSA", "VEREADOR 1\" SECRETARIO", 35472.0,
                           13989.46)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # dezembro de 2026 não está na lista: não é pedido
        self.assertFalse(any(u.endswith("/12/2026") for u in s.urls))


if __name__ == "__main__":
    unittest.main()
