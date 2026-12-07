"""Testes do robô do portal com `framework/TabelasAjax.php` (Prefeitura de Itápolis), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_tabelasajax
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tabelasajax as ta

HOJE = date.today()
LINK = "https://portaldatransparencia.itapolis.sp.gov.br:90/transparencia/?cod=43"
PREF = {"ibge": "3522703", "uf": "SP", "municipio": "Itápolis", "orgao": "prefeitura", "empresa": "tabelasajax",
        "link": LINK}


class SessaoFalsa:
    def __init__(self, linhas, pagina='<input id="nomeTabela" type="hidden" value="Temp_RHV10200" />'):
        self.linhas, self.pagina, self.filtros = linhas, pagina, []

    def pedir(self, url, form=None, **kw):
        if url.endswith("Conteudo.php"):
            assert form["conteudoAtual"] == "43"
            return 200, "text/html", self.pagina.encode()
        assert form["nomeTabela"] == "Temp_RHV10200"
        f = json.loads(form["filtroJson"])["filtro"][0]
        self.filtros.append(f)
        dados = [r for r in self.linhas if r[0] == int(f["Num_Ano"]) and f["Fil_Cargo"] in r[4]]
        return 200, "application/json", ("﻿" + json.dumps({"recordsFiltered": len(dados), "data": dados})).encode()


class TestTabelasAjax(unittest.TestCase):
    def test_base_e_cod(self):
        self.assertEqual(ta.base_e_cod(LINK), ("https://portaldatransparencia.itapolis.sp.gov.br:90/transparencia/", "43"))
        self.assertEqual(ta.base_e_cod("https://x.gov.br/transparencia/")[1], "43")

    def test_coletar(self):
        a, m = HOJE.year, HOJE.month
        linhas = [[a, m, 80017, "VLADIMIR", "PREFEITO", "R$ 0,00", "R$ 19.586,50", "R$ 19.586,50", "R$ 10.389,00"],
                  [a, m, 80016, "RODOLFO", "VICE-PREFEITO", "R$ 0,00", "R$ 8.440,37", "R$ 8.440,37", "R$ 3.731,02"]]
        s = SessaoFalsa(linhas)
        out, resumo = ta.coletar(PREF, 1, s)
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in out),
                         [("RODOLFO", "vice-prefeito", 8440.37, 3731.02), ("VLADIMIR", "prefeito", 19586.5, 10389.0)])
        self.assertEqual(s.filtros, [{"Num_Ano": str(a), "Fil_Cargo": "PREFEIT"}])
        self.assertEqual(resumo["ultimo_mes"], f"{a}-{m:02d}")

    def test_sem_tabela(self):
        with self.assertRaises(SemConsulta):
            ta.coletar(PREF, 1, SessaoFalsa([], pagina="<html></html>"))


if __name__ == "__main__":
    unittest.main()
