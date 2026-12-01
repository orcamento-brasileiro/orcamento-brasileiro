"""CAPAG (capag.py): qual recurso do Tesouro é o de posição mais recente."""

from __future__ import annotations

import unittest

from orcamento_pipeline import capag


class PosicaoMaisRecente(unittest.TestCase):
    def test_vale_a_data_da_posicao_e_nao_a_da_publicacao(self):
        # como estava no Tesouro em 23/11/2026: a posição de junho foi publicada depois da de setembro
        recursos = [
            {"name": "Capag Municípios 2025 - 09/11/2025", "created": "2025-11-10T21:07:14"},
            {"name": "Capag Municípios 2026 - 01/09/2026", "created": "2026-11-23T15:15:52"},
            {"name": "Capag Municípios 2026 - 01/06/2026", "created": "2026-11-23T18:37:28"},
        ]
        self.assertEqual(max(recursos, key=capag.posicao)["name"], "Capag Municípios 2026 - 01/09/2026")

    def test_sem_data_no_nome_vale_o_ano_e_a_revisao_ganha_da_primeira(self):
        recursos = [
            {"name": "Capag Estados 2018", "created": "2022-11-08T10:37:03"},      # publicado depois do de 2022
            {"name": "Capag Estados 2022", "created": "2022-11-07T23:02:50"},
            {"name": "Capag Estados 2024", "created": "2025-01-13T14:36:00"},
            {"name": "Capag Estados 2024 - Revisão", "created": "2025-04-24T19:14:17"},
        ]
        self.assertEqual(max(recursos, key=capag.posicao)["name"], "Capag Estados 2024 - Revisão")

    def test_nome_sem_ano_fica_por_ultimo(self):
        recursos = [{"name": "Metodologia", "created": "2027-01-01T00:00:00"}, {"name": "CAPAG Estados 2021", "created": "2021-11-16T23:41:48"}]
        self.assertEqual(max(recursos, key=capag.posicao)["name"], "CAPAG Estados 2021")


if __name__ == "__main__":
    unittest.main()
