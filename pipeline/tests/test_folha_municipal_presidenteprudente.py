"""Robô da Prefeitura de Presidente Prudente, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import presidenteprudente as pp

ORGAO = {"uf": "SP", "municipio": "Presidente Prudente", "orgao": "prefeitura", "ibge": "3541406"}
HOJE = date(2026, 12, 5)
CAB = '"Nome";"Cargo";"Admissão";"Remuneração Bruta";"Categoria";"Provento";"Valor"\n'
OUT = (CAB + '"ABEL MALAQUIAS DO NASCIMENTO";"SERVIÇOS GERAIS";08/05/2006;3.022,84;EFETIVO;;\n'
       ';;;;;SALÁRIO;1.984,14\n;;;;;DESCONTOS;-710,18\n'
       '"JOSE OSANAM ALBUQUERQUE JUNIOR";"VICE-PREFEITO";01/01/2025;14.141,7;PREFEITO E VICE;;\n'
       ';;;;;SUBSÍDIO;14.141,7\n;;;;;DESCONTOS;-5.141,98\n'
       '"MILTON CARLOS DE MELLO";"PREFEITO MUNICIPAL";01/01/2025;28.283,39;PREFEITO E VICE;;\n'
       ';;;;;SUBSÍDIO;28.283,39\n;;;;;DESCONTOS;-7.585,55\n'
       '"FULANO";"CHEFE DE GABINETE DO PREFEITO";01/01/2025;9.000;COMISSIONADO;;\n;;;;;DESCONTOS;-1.000\n')
NOV = (CAB + '"MILTON CARLOS DE MELLO";"PREFEITO MUNICIPAL";01/01/2025;37.711,19;PREFEITO E VICE;;\n'
       ';;;;;1/3 DE FÉRIAS;9.427,8\n;;;;;SUBSÍDIO;28.283,39\n;;;;;DESCONTOS;-9.269,47\n')


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, **kw):
        self.pedidos.append(url)
        csvs = {"/csv/2026/11": NOV, "/csv/2026/10": OUT}
        for fim, txt in csvs.items():
            if url.endswith(fim):
                return 200, "text/csv;charset=UTF-8", ("﻿" + txt).encode("utf-8")
        return 404, "text/html", b"<html>404</html>"


class TestPresidentePrudente(unittest.TestCase):
    def test_bruto_e_liquido_pelos_descontos(self):
        s = SessaoFalsa()
        linhas, resumo = pp.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "MILTON CARLOS DE MELLO", "PREFEITO MUNICIPAL", 37711.19, 28441.72),
                          ("2026-10", "vice-prefeito", "JOSE OSANAM ALBUQUERQUE JUNIOR", "VICE-PREFEITO", 14141.7,
                           8999.72),
                          ("2026-10", "prefeito", "MILTON CARLOS DE MELLO", "PREFEITO MUNICIPAL", 28283.39, 20697.84)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(s.pedidos[0], pp.BASE + "/csv/2026/12")

    def test_erro_do_servidor_nao_vira_mes_vazio(self):
        s = SessaoFalsa()
        s.pedir = lambda url, form=None, **kw: (500, "", b"")
        with self.assertRaises(ConnectionError):
            pp.coletar(ORGAO, 12, s, hoje=HOJE)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            pp.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
