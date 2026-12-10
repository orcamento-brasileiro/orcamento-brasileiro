"""Coleta mensal: juntar_politicos guarda os meses antigos só quando pedido (--manter-historico), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_historico
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline.folha_municipal import comum
from orcamento_pipeline.folha_municipal.comum import Linha, ler_csv

K = ("SP", "Cidade Inventada", "camara")


def linha(nome, comp, bruto, municipio="Cidade Inventada"):
    return Linha(ibge=3500000, uf="SP", municipio=municipio, orgao="camara", empresa="x", mandato="vereador",
                 nome=nome, cargo="VEREADOR", competencia=comp, bruto=bruto, liquido=bruto * 0.8, situacao="",
                 fonte="https://exemplo.invalido/folha", coletado_em="2026-12-07")


class TestHistorico(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(comum, "PASTA_POLITICOS", Path(self.tmp.name))
        self.p.start()
        antigas = [linha("FULANO", "2025-10", 100.0), linha("FULANO", "2026-09", 100.0),
                   linha("FULANO", "2026-10", 100.0), linha("BELTRANO", "2026-01", 50.0, municipio="Outra")]
        comum.juntar_politicos("x", antigas, {K, ("SP", "Outra", "camara")})

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def meses(self, municipio="Cidade Inventada"):
        return sorted((r["competencia"], r["bruto"]) for r in ler_csv(comum.politicos_do_robo("x"))
                      if r["municipio"] == municipio)

    def test_padrao_troca_tudo(self):
        comum.juntar_politicos("x", [linha("FULANO", "2026-10", 120.0), linha("FULANO", "2026-11", 120.0)], {K})
        self.assertEqual(self.meses(), [("2026-10", "120.0"), ("2026-11", "120.0")])
        self.assertEqual(self.meses("Outra"), [("2026-01", "50.0")])   # órgão não refeito fica como estava

    def test_manter_historico(self):
        comum.juntar_politicos("x", [linha("FULANO", "2026-10", 120.0), linha("FULANO", "2026-11", 120.0)], {K},
                               manter_antes_de="2026-10")
        # 2025-10 e 2026-09 (antes da janela) ficam; 2026-10 é trocado pelo novo
        self.assertEqual(self.meses(), [("2025-10", "100.0"), ("2026-09", "100.0"), ("2026-10", "120.0"),
                                        ("2026-11", "120.0")])

    def test_mes_antigo_que_veio_de_novo_nao_duplica(self):
        # portal atrasado: a coleta trouxe 2026-09, que é anterior à janela; vale o novo
        comum.juntar_politicos("x", [linha("FULANO", "2026-09", 130.0)], {K}, manter_antes_de="2026-10")
        self.assertEqual(self.meses(), [("2025-10", "100.0"), ("2026-09", "130.0")])


if __name__ == "__main__":
    unittest.main()
