"""Santos, Barueri e Indaiatuba: sem o que cada robô precisa, ele diz o motivo antes de abrir o navegador.

Os três usam o Playwright (grupo opcional `atende`), mas as checagens vêm antes: falta de identidade do requerente,
das chaves do Homerow ou da lista de eleitos vira um `SemConsulta` claro, sem rede e sem navegador. O teste apaga as
variáveis da máquina e bloqueia o import do Playwright, então roda igual com ou sem ele instalado.
"""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import barueri, indaiatuba, santos

SEM_PLAYWRIGHT = {"playwright": None, "playwright.sync_api": None}   # import vira ImportError
IDENTIDADE = {"REQUERENTE_NOME": "FULANO", "REQUERENTE_CPF": "00000000000", "REQUERENTE_EMAIL": "a@b.c",
              "REQUERENTE_TELEFONE": "11999999999"}


def _sem_credenciais() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(("REQUERENTE_", "HOMEROW_"))}


class TestSemConsulta(unittest.TestCase):
    def _motivo(self, robo, orgao: dict, env: dict[str, str]) -> str:
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.dict(sys.modules, SEM_PLAYWRIGHT):
            with self.assertRaises(SemConsulta) as e:
                robo.coletar({"uf": "SP", "municipio": "X", "ibge": "1", **orgao}, 12)
        return str(e.exception)

    def test_cada_robo_diz_o_motivo(self):
        for robo, trecho in ((santos, "eleitos de 2024"), (barueri, "requerente"), (indaiatuba, "CPF")):
            with self.subTest(robo=robo.__name__):
                self.assertIn(trecho, self._motivo(robo, {"orgao": "prefeitura"}, _sem_credenciais()))
                self.assertEqual(len(robo.EMPRESAS), 1)

    def test_barueri_com_identidade_e_sem_homerow(self):
        motivo = self._motivo(barueri, {"orgao": "prefeitura"}, {**_sem_credenciais(), **IDENTIDADE})
        self.assertIn("HOMEROW_AGENT_KEY", motivo)

    def test_santos_camara_fica_com_o_portaltp(self):
        self.assertIn("portaltp", self._motivo(santos, {"orgao": "camara"}, _sem_credenciais()))


if __name__ == "__main__":
    unittest.main()
