"""Robô dos portais próprios de Belo Horizonte, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import belohorizonte as bh

ORGAO = {"uf": "MG", "municipio": "Belo Horizonte", "orgao": "prefeitura", "ibge": "3106200"}


def reg(nome, cargo, bruto, liquido, tipo="Mensal"):
    return {"FolhaServNome": nome, "FolhaServTipoCargoNome": "AGENTE POLITICO", "FolhaServTipoCargoDesc": cargo,
            "FolhaServTipoPgto": tipo, "FolhaServTotalBruto": bruto, "FolhaServLiquido": liquido,
            "FolhaServSituacao": "Ativo"}


FOLHA = {
    (2026, 10): [reg("SECRETARIA UM", "SECRETARIO", "30912.9500", "22008.6400"),
                 reg("ALVARO PREFEITO", "PREFEITO", "35744.0500", "26420.3200"),
                 reg("JOAO CHEFE", "CHEFE DE GABINETE DO PREFEITO", "30912.9500", "23679.9700"),
                 reg("EX VER", "EX-VEREADOR (PAGTO JUDICIAL)", "1000.0000", "900.0000"),
                 reg("ALVARO PREFEITO", "PREFEITO", "17872.0200", "15000.0000", "Décimo Terceiro")],
    (2026, 9): [reg("ALVARO PREFEITO", "PREFEITO", "35864.0500", "26540.3200"),
                reg("VICE FULANO", "VICE-PREFEITO", "30000.0000", "22000.0000")],
}


class HttpFalso:
    def __init__(self, por_pagina=2):
        self.pedidos, self.por_pagina = [], por_pagina

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(corpo)
        f = corpo["filtros"]
        todos = FOLHA.get((f["FolhaServExercicio"], f["FolhaServMes"]), [])
        p = corpo["pagina"]
        pagina = todos[(p - 1) * self.por_pagina:p * self.por_pagina]
        return 200, json.dumps({"registros": len(todos), "folha_pagamento": pagina}).encode()


class TestBeloHorizonte(unittest.TestCase):
    def test_prefeito_e_vice_da_folha_mensal(self):
        http = HttpFalso()
        linhas, resumo = bh.coletar(ORGAO, 2, http, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "ALVARO PREFEITO", 35744.05, 26420.32),
                          ("2026-09", "prefeito", "ALVARO PREFEITO", 35864.05, 26540.32),
                          ("2026-09", "vice-prefeito", "VICE FULANO", 30000.0, 22000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # dezembro e novembro vazios; outubro em 3 páginas; só o tipo de cargo de mandato é pedido
        self.assertEqual({p["filtros"]["FolhaServTipoCargoNome"] for p in http.pedidos}, {"AGENTE POLITICO"})
        self.assertEqual([p["pagina"] for p in http.pedidos if p["filtros"]["FolhaServMes"] == 10], [1, 2, 3])

    def test_sem_prefeito(self):
        with self.assertRaises(SemConsulta):
            bh.coletar(ORGAO, 2, HttpFalso(), hoje=date(2020, 1, 1))

    def test_camara_tem_pergunta_contra_robos(self):
        with self.assertRaises(SemConsulta):
            bh.coletar({**ORGAO, "orgao": "camara"}, 12, HttpFalso())


if __name__ == "__main__":
    unittest.main()
