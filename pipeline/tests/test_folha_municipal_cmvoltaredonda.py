"""Testes do robô da Câmara de Volta Redonda, sem rede: páginas e tabelas como as do site da Câmara.

    uv run -q python -m unittest tests.test_folha_municipal_cmvoltaredonda
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import cmvoltaredonda as c

I = c.INDICE
INDICE = f"""<a href="{I}/subsidio-vereadores-exercicio-de-2026">Subsídio Vereadores exercício de 2026</a>
<a href="{I}/subsidio-vereadores-exercicio-de-2025">Subsídio Vereadores exercício de 2025.</a>
<a href="{I}/subsidios-vereadores-fevereiro-de-2018">Subsídios Vereadores Fevereiro de 2018.</a>
<a href="{I}/RSS">RSS</a>"""
ANO = "\n".join(f'<a href="{I}/subsidio-vereadores-exercicio-de-2026/{m}">{m.title()}</a>'
                for m in ("janeiro", "marco", "agosto")) + f'<a href="{I}/subsidio-vereadores-exercicio-de-2026/RSS">x</a>'
MES = (f'<a href="{I}/subsidio-vereadores-exercicio-de-2026/agosto/Vereadores.pdf/view">Vereadores.pdf</a>'
       f'<a href="https://sapl.voltaredonda.rj.leg.br/x/regimento.pdf">Regimento</a>')

# Agosto/2026: a tabela partida em três páginas lado a lado
TABELAS_PARTIDAS = [
    [["FOLHA", "MÊS/ANO", "MATRÍCULA", "NOME FUNCIONÁRIO", "NOME CARGO", "NOME LOCAL",
      "VENC/GRAT.REP/G.SOCIAL/AB.PERM/F"],
     ["1", "08/2026", "100332 - 01", "CARLA PASSOS DUARTE", "VEREADOR", "VEREADORES", "R$ 12.650,00"],
     ["1", "08/2026", "100317 - 01", "JOSE HUMBERTO ALBERTASSI\nJUNIOR", "VEREADOR", "VEREADORES", "R$ 12.650,00"]],
    [["ATS", "DIÁRIA PAGA", "VALOR BRUTO", "PREVIDÊNCIA", "IRRF"],
     ["R$ 0,00", "R$ 0,00", "R$ 12.650,00", "R$ 988,07", "R$ 2.298,30"],
     ["R$ 0,00", "R$ 11.500,00", "R$ 12.650,00", "R$ 988,07", "R$ 2.246,16"]],
    [["ABATE TETO", "SÁLARIO LÍQUIDO"], ["R$ 0,00", "R$ 9.363,63"], ["R$ 0,00", "R$ 17.275,25"]],
]

# Janeiro/2026: tudo numa página, com uma linha vazia no fim
TABELA_UNICA = [[
    ["MATRÍCULA", "NOME FUNCIONÁRIO", "NOME CARGO", "NOME LOCAL", "VALOR BRUTO", "PREVIDÊNCIA", "IRRF",
     "ABATE TETO", "SÁLARIO LÍQUIDO"],
    ["100281", "EDSON CARLOS QUINTO", "VEREADOR", "VEREADORES", "R$ 12.650,00", "R$ 988,07", "R$ 2.298,30", "R$ 0,00",
     "R$ 9.341,85"],
    ["", None, None, None, None, None, None, None, None],
]]

# Maio/2026: sem grade (o pdfplumber não acha tabela); a diária vem sem "R$"
TEXTO = """FOLHA MÊS/ANO MATRÍCULA NOME FUNCIONÁRIO NOME CARGO NOME LOCAL VENC/GRAT.REP/G.SOCIAL/AB.PERM/F ATS AD. INSALUBRIDADE GNS/GNT RETIDE GSE I II III V. C BÁSICA DIÁRIA PAGA AJ.FINANCEIRA VALOR BRUTO PREVIDÊNCIA IRRF ABATE TETO SÁLARIO LÍQUIDO
1 05/2026 100332 - 01 CARLA PASSOS DUARTE VEREADOR VEREADORES R$ 12.650,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 12.650,00 R$ 988,07 R$ 2.298,30 R$ 0,00 R$ 9.363,63
1 05/2026 100331 - 01 GEMILSON EDUARDO VEREADOR VEREADORES R$ 12.650,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 R$ 0,00 10.576,00 R$ 0,00 R$ 12.650,00 R$ 988,07 R$ 2.298,30 R$ 0,00 R$ 6.901,78
115.800,57"""


class TestCmVoltaRedonda(unittest.TestCase):
    def test_pastas(self):
        anos = c.pastas_dos_anos(INDICE)
        self.assertEqual(anos[2026], I + "/subsidio-vereadores-exercicio-de-2026")
        self.assertEqual(sorted(anos), [2018, 2025, 2026])
        meses = c.pastas_dos_meses(ANO, anos[2026])
        self.assertEqual(sorted(meses), [1, 3, 8])
        self.assertEqual(c.pdfs_do_mes(MES, meses[8]), [meses[8] + "/Vereadores.pdf"])

    def test_tabela_partida_em_paginas(self):
        r = c.ler_tabelas(TABELAS_PARTIDAS)
        self.assertEqual([x["nome"] for x in r], ["CARLA PASSOS DUARTE", "JOSE HUMBERTO ALBERTASSI JUNIOR"])
        self.assertEqual((r[0]["bruto"], r[0]["liquido"], r[0]["situacao"]), (12650.0, 9363.63, ""))
        self.assertEqual((r[1]["liquido"], r[1]["situacao"]), (17275.25, "diária paga no mês: R$ 11.500,00"))
        self.assertEqual(r[0]["mes_ano"], "08/2026")

    def test_tabela_unica(self):
        r = c.ler_tabelas(TABELA_UNICA)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["nome"], r[0]["cargo"], r[0]["bruto"], r[0]["liquido"]),
                         ("EDSON CARLOS QUINTO", "VEREADOR", 12650.0, 9341.85))

    def test_texto_sem_grade(self):
        r = c.ler_texto(TEXTO)
        self.assertEqual([(x["nome"], x["bruto"], x["liquido"]) for x in r],
                         [("CARLA PASSOS DUARTE", 12650.0, 9363.63), ("GEMILSON EDUARDO", 12650.0, 6901.78)])
        self.assertEqual(r[1]["situacao"], "diária paga no mês: R$ 10.576,00")
        self.assertEqual(r[0]["mes_ano"], "05/2026")

    def test_coletar(self):
        class Falsa:
            def texto(self, url, form=None, **kw):
                return {I: INDICE, I + "/subsidio-vereadores-exercicio-de-2026": ANO,
                        I + "/subsidio-vereadores-exercicio-de-2026/agosto": MES}.get(url, "")

            def pedir(self, url, form=None, **kw):
                return 200, "application/pdf", b"%PDF-1.4"

        orig = c.ler_pdf
        c.ler_pdf = lambda corpo: c.ler_tabelas(TABELAS_PARTIDAS)
        try:
            linhas, resumo = c.coletar({"ibge": "3306305", "uf": "RJ", "municipio": "Volta Redonda",
                                        "orgao": "camara", "link": I}, 12, Falsa(), hoje=date(2026, 12, 6))
        finally:
            c.ler_pdf = orig
        self.assertEqual(resumo["ultimo_mes"], "2026-08")
        self.assertEqual({x.competencia for x in linhas}, {"2026-08"})
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertEqual(len(linhas), 2)


if __name__ == "__main__":
    unittest.main()
