"""Índice de Transparência Verificada dos estados: as notas do Governo e da Assembleia e a linha do site.

    uv run -q python -m unittest tests.test_folha_municipal_estados
"""

from __future__ import annotations

import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline.folha_municipal import estados, indice_site

PORTAL = dict(uf="", orgao="governo", tema="folha-servidores", robo="", formato="", partes="", teto="", portal="",
              barreira="", marca="", nota="")


def gravar(p: Path, linhas: list[dict]) -> Path:
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    return p


class TestGoverno(unittest.TestCase):
    def test_janela_menor_que_12_conta_sobre_os_meses_lidos(self):
        # o RN: o robô só lê 6 meses, por limite nosso; os 6 vieram
        p = {**PORTAL, "formato": "api", "partes": "0.5", "teto": "1"}
        n = estados.nota_governo(p, {"de": "2026-05", "ate": "2026-10", "meses": 6}, "2026-11-23")
        self.assertEqual((n["meses_com_valor"], n["meses_lidos"], n["disponibilidade"]), (6, 6, 100))
        self.assertEqual((n["atraso_meses"], n["atualidade"]), (1, 100))
        self.assertEqual((n["nota_formato"], n["completude"], n["faltam"]), (85, 83, "partes_detalhe"))

    def test_sem_partes_e_sem_teto(self):
        p = {**PORTAL, "formato": "aberto", "partes": "0", "teto": "0"}
        n = estados.nota_governo(p, {"de": "2025-09", "ate": "2026-09", "meses": 13}, "2026-11-23")
        self.assertEqual((n["meses_com_valor"], n["meses_lidos"]), (12, 12))
        self.assertEqual((n["atraso_meses"], n["atualidade"]), (2, 75))
        self.assertEqual((n["completude"], n["faltam"]), (33, "partes; teto"))


class TestAssembleia(unittest.TestCase):
    def test_meses_na_janela_e_cnpj(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            linhas = [dict(uf="XX", dep="1", nome="", ano=a, mes=m, cat="", forn="", doc=doc, v="10")
                      for a, m, doc in [(2025, 11, "12345678000199"), (2026, 3, "12345678000199"), (2026, 10, "123")]]
            gravar(pasta / "2026.csv", linhas)
            os.utime(pasta / "2026.csv", (1_795_000_000, 1_795_000_000))  # 18/11/2026
            n = estados.nota_assembleia({**PORTAL, "formato": "aberto"}, pasta)
        # a janela são os 12 meses antes de nov/2026: nov/2025 a out/2026
        self.assertEqual((n["mes_coleta"], n["meses_com_valor"], n["disponibilidade"]), ("2026-11", 3, 25))
        self.assertEqual((n["atraso_meses"], n["atualidade"]), (1, 100))
        self.assertEqual((n["completude"], n["faltam"]), (100, ""))  # 2 de 3 com CNPJ

    def test_sem_cache_nao_tem_nota(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(estados.nota_assembleia(PORTAL, Path(d)))


class TestLinhaDoSite(unittest.TestCase):
    def linhas(self, portais, notas):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            with mock.patch.object(estados, "PORTAIS", gravar(pasta / "portais.csv", portais)), \
                 mock.patch.object(estados, "NOTAS_ESTADOS", gravar(pasta / "notas.csv", notas)):
                return {(l[0], l[3]): l for l in indice_site.estados()}

    def test_nota_barreira_e_sem_robo(self):
        nota = dict(uf="CE", orgao="governo", tema="folha-servidores", mes_coleta="2026-11", disponibilidade="100",
                    meses_com_valor="12", meses_lidos="12", atualidade="75", atraso_meses="2", formato="aberto",
                    nota_formato="100", completude="67", itens_conferidos="3", faltam="partes")
        ls = self.linhas([
            {**PORTAL, "uf": "CE", "robo": "supersalarios-estados", "portal": "https://ce.invalido", "barreira": "anti-robo"},
            {**PORTAL, "uf": "MT", "barreira": "captcha"},
            {**PORTAL, "uf": "SP"},
            {**PORTAL, "uf": "AC", "orgao": "assembleia", "tema": "verba", "marca": "nao-achamos"},
        ], [nota])
        ce = ls[("CE", "g")]
        self.assertEqual(ce[5:8], [86, "b", "Bloqueia programas"])
        self.assertEqual(ce[8], [[100, 75, 100, 67, 86, "", [12, "2026-09", "aberto", "partes", 3, 12]]])
        self.assertEqual(ce[9:], ["B−", "anti-robo"])
        # sem robô: sem letra; a barreira vista no teste à mão aparece
        self.assertEqual(ls[("MT", "g")][5:], [None, "b", "Pede captcha", [None], "", "captcha"])
        self.assertEqual(ls[("SP", "g")][6:8], ["m", "Ainda não medimos"])
        self.assertEqual(ls[("AC", "a")][6:8], ["m", "Ainda não achamos a verba"])


if __name__ == "__main__":
    unittest.main()
