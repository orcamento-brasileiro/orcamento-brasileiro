"""Robô de Juiz de Fora (portais da Prefeitura e da Câmara), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import juizdefora as jf

PREF = {"uf": "MG", "municipio": "Juiz de Fora", "orgao": "prefeitura", "ibge": "3136702", "link": ""}
CAM = {**PREF, "orgao": "camara"}
HOJE = date(2026, 12, 5)
PESQUISA = ("<select name='competencia_pesq'><option value='102026'>10/2026</option>"
            "<option value='092026'>09/2026</option><option value='132025'>13/2025</option></select>")
CAB = "Matrícula;Nome;Cargo;Função;Vínculo;Total Bruto(R$);Total Descontos(R$);Remuneração Líquida(R$)\n"
CSV = {"102026": CAB + "123;MARIA MARGARIDA MARTINS SALOMAO;PREFEITO;;AGENTE POLITICO;30.053,89;8.072,44;21.981,45\n"
                       "124;MARCELO DETONI;VICE-PREFEITO;;AGENTE POLITICO;24.039,93;6.418,60;17.621,33\n",
       "092026": CAB}


class SessaoPJF:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        if url.endswith("pesquisar.php?orgao_pesq=PJF"):
            return PESQUISA
        assert url.endswith("resultado.php")
        self.forms.append(form)
        return f'<a href="exportar/exportarn1.php?op=csv&amp;dv=X{form["competencia_pesq"]}">CSV</a>'

    def pedir(self, url, form=None, **kw):
        comp = url.split("dv=X")[1]
        return 200, "text/csv", ("﻿" + CSV[comp]).encode("utf-8")


class SessaoCamara:
    def pedir(self, url, form=None, **kw):
        assert "lista_servidor.php" in url
        if "mesref=11/2026" not in url:
            return 200, "application/json", b"[]"
        regs = [{"mesref": "11/2026", "nome": "JO&Atilde;O DA SILVA", "cargo": "VEREADOR", "rembruta": "21.029,94",
                 "valorl": "*15.788,89"},
                {"mesref": "11/2026", "nome": "ANA SOUZA", "cargo": "Vereador", "rembruta": "21.029,94",
                 "valorl": "15.788,89"},
                {"mesref": "11/2026", "nome": "PEDRO ASSESSOR", "cargo": "ASSESSOR PARLAMENTAR", "rembruta": "9.000,00",
                 "valorl": "7.000,00"}]
        return 200, "application/json", json.dumps(regs).encode()


class TestJuizDeFora(unittest.TestCase):
    def test_competencias_sem_13(self):
        self.assertEqual(jf.competencias(PESQUISA), {(2026, 10), (2026, 9)})

    def test_prefeitura_pelo_csv(self):
        s = SessaoPJF()
        linhas, resumo = jf.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "MARIA MARGARIDA MARTINS SALOMAO", 30053.89, 21981.45),
                          ("2026-10", "vice-prefeito", "MARCELO DETONI", 24039.93, 17621.33)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual({f["cargo_pesq"] for f in s.forms}, {"PREFEIT"})

    def test_camara_so_vereadores(self):
        linhas, resumo = jf.coletar(CAM, 12, SessaoCamara(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "JOÃO DA SILVA", 21029.94, 15788.89),
                          ("2026-11", "vereador", "ANA SOUZA", 21029.94, 15788.89)])
        self.assertEqual(resumo["meses_publicados"], 1)


if __name__ == "__main__":
    unittest.main()
