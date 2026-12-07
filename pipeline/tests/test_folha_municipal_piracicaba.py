"""Robô da Prefeitura de Piracicaba, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import piracicaba

ORGAO = {"uf": "SP", "municipio": "Piracicaba", "orgao": "prefeitura", "ibge": "3538709"}
HOJE = date(2026, 12, 5)


def reg(mes, nome, cargo, bruto, liquido):
    return {"mes_ordinal": str(mes), "ano_exercicio": "2026", "numero_funcional": 914665, "nome_funcionario": nome,
            "cargo_funcionario": cargo, "funcao_funcionario": cargo, "salario_bruto": bruto, "descontos": 1,
            "salario_liquido": liquido, "mes_extenso": piracicaba.MESES[mes - 1]}


FOLHA = {10: [reg(10, "HELIO DONIZETE ZANATTA", "PREFEITO MUNICIPAL", 25500, 18679.88),
              reg(10, "SERGIO JOSE DIAS PACHECO JUNIOR", "VICE - PREFEITO MUNICIPAL", 12750, 9696.82),
              reg(10, "ALVARO LUIS SAVIANI", "SECRETÁRIO MUNICIPAL DE ADMINISTRAÇÃO E GOVERNO", 18500, 13604.88)],
         9: [reg(9, "HELIO DONIZETE ZANATTA", "PREFEITO MUNICIPAL", 25500, 18679.88)]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.pedidos.append(q)
        mes = piracicaba.MESES.index(q["mes_extenso"]) + 1
        regs = FOLHA.get(mes, []) if q["ano_exercicio"] == "2026" else []
        return (f'<table id="my-table"></table><div id="records" style="display: none;">\n'
                f'{json.dumps(regs)}\n</div>')


class TestPiracicaba(unittest.TestCase):
    def test_so_prefeito_e_vice_do_relatorio_de_agentes_politicos(self):
        s = SessaoFalsa()
        linhas, resumo = piracicaba.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "HELIO DONIZETE ZANATTA", 25500.0, 18679.88),
                          ("2026-10", "vice-prefeito", "SERGIO JOSE DIAS PACHECO JUNIOR", 12750.0, 9696.82),
                          ("2026-09", "prefeito", "HELIO DONIZETE ZANATTA", 25500.0, 18679.88)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual((s.pedidos[0]["filtered"], s.pedidos[0]["mes_extenso"]), ("1", "Dezembro"))

    def test_mes_de_outro_mes_fica_de_fora(self):
        pag = '<div id="records" style="display: none;">' + json.dumps(FOLHA[9]) + "</div>"
        self.assertEqual(piracicaba.ler(pag, 2026, 10), [])

    def test_camara_nao_esta_no_relatorio(self):
        with self.assertRaises(SemConsulta):
            piracicaba.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
