"""Testes do robô da Prefeitura de Macaé, sem rede: respostas como as do DataTables do portal.

    uv run -q python -m unittest tests.test_folha_municipal_macae
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import macae as m


def resposta(*regs, total=None):
    return json.dumps({"draw": 1, "recordsTotal": 9000, "recordsFiltered": len(regs) if total is None else total,
                       "data": list(regs)})


PREF = {"nmfuncionario": "FULANO DE TAL ", "dsfuncao": "PREFEITO`", "dsvinculo": "CARGO ELETIVO-PREF/VICE",
        "vlsalariobruto": "28434.72", "vlsalarioliquido": "21690.89", "nrcpf": "***.***.***-**"}
VICE = PREF | {"nmfuncionario": "BELTRANA", "dsfuncao": "VICE-PREFEITO", "vlsalariobruto": 18000,
               "vlsalarioliquido": 14000}


class Falsa:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        if url == m.PAGINA:
            return "<html></html>"
        self.forms.append(form)
        mes, vinc, nome = int(form["nrmes"]), form["dsvinculo"], form["nmfuncionario"]
        if mes == 11 and vinc == m.VINCULO:   # duas páginas de uma linha cada (POR_PAGINA = 1)
            return resposta(PREF if form["start"] == "0" else VICE, total=2)
        if mes == 10 and nome == "FULANO DE TAL":   # o vínculo veio vazio: busca pelo nome
            return resposta(PREF)
        return resposta()


class TestMacae(unittest.TestCase):
    def test_linhas(self):
        r = m.linhas(json.loads(resposta(PREF)))
        self.assertEqual(r, [{"nome": "FULANO DE TAL", "cargo": "PREFEITO", "bruto": "28434.72",
                              "liquido": "21690.89", "situacao": "CARGO ELETIVO-PREF/VICE"}])

    def test_formulario(self):
        f = m.formulario(2026, 3, vinculo=m.VINCULO, inicio=100)
        self.assertEqual((f["nrano"], f["nrmes"], f["dsvinculo"], f["start"], f["situacao"]),
                         ("2026", "3", m.VINCULO, "100", ""))

    def test_coletar(self):
        s = Falsa()
        eleitos = [("PREFEITO", "FULANO DE TAL"), ("VEREADOR", "OUTRO")]
        with mock.patch.object(m, "POR_PAGINA", 1), mock.patch.object(m, "eleitos_2024", lambda uf, mun: eleitos):
            linhas, resumo = m.coletar({"ibge": "3302403", "uf": "RJ", "municipio": "Macaé", "orgao": "prefeitura"},
                                       2, s, hoje=date(2026, 12, 6))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(sorted((x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("2026-10", "prefeito", 28434.72, 21690.89), ("2026-11", "prefeito", 28434.72, 21690.89),
                          ("2026-11", "vice-prefeito", 18000.0, 14000.0)])
        self.assertFalse(any(f["nmfuncionario"] == "OUTRO" for f in s.forms))


if __name__ == "__main__":
    unittest.main()
