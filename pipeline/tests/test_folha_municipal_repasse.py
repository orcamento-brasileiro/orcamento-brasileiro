"""Testes de robos/_repasse.py (passar a coleta a outro robô), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_repasse
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos._repasse import repassar

CAMARA = {"ibge": "1", "uf": "PB", "municipio": "M", "orgao": "camara", "empresa": "outra:x", "link": "https://x"}


def linha(mandato, cargo):
    return Linha(ibge=1, uf="PB", municipio="M", orgao="camara", empresa="elmar", mandato=mandato, nome="N",
                 cargo=cargo, competencia="2026-10", bruto=1.0, liquido=1.0, situacao="", fonte="f",
                 coletado_em="d")


class TestRepasse(unittest.TestCase):
    def test_fica_com_os_cargos_do_orgao_e_troca_a_empresa(self):
        visto = {}

        def robo(orgao, meses):
            visto.update(orgao)
            return [linha("vereador", "VEREADOR"), linha("prefeito", "PREFEITO")], {"consulta": "c", "ultimo_mes": "m"}

        linhas, resumo = repassar(CAMARA, 12, "https://destino", robo, "Elmar", "fullservices", antes="o site leva ao ")
        self.assertEqual(visto["link"], "https://destino")
        self.assertEqual([(x.cargo, x.empresa) for x in linhas], [("VEREADOR", "fullservices")])
        self.assertEqual(resumo["consulta"], "o site leva ao Elmar (https://destino): c; "
                                             "1 linhas de mandato do outro órgão ficaram de fora")
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertEqual(resumo["ultimo_mes"], "m")

    def test_sem_consulta_diz_para_onde_foi(self):
        def robo(orgao, meses):
            raise SemConsulta("sem folha")

        with self.assertRaisesRegex(SemConsulta, r"^Elmar \(https://d\): sem folha$"):
            repassar(CAMARA, 12, "https://d", robo, "Elmar", "fullservices")


if __name__ == "__main__":
    unittest.main()
