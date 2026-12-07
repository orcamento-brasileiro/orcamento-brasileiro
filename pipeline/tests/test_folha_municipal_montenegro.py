"""Testes do robô da tabela de remunerações de Montenegro (RS), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_montenegro
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import montenegro as mn

HOJE = date.today()
PREF = {"ibge": "4312401", "uf": "RS", "municipio": "Montenegro", "orgao": "prefeitura", "empresa": "montenegro",
        "link": mn.PASTA}
CSV = ("MUNICIPIO DE MONTENEGRO,Remuneração Servidores,11/2026,Pág.,  1\n"
       "-----------------------------\n"
       "CÓDIGO,COLABORADOR,vinculo,CARGO,Remuneração,1/3 Férias,Diárias,IRRF,FAP/FAS/INSS,Líquido,|\n"
       '094048,CRISTIANO,31,VICE-PREFEITO," 10.207,96","    0,00","5.479,29","1.626,74","  988,07","13.072,44","     0,00"\n'
       '094633,GUSTAVO,31,PREFEITO," 20.415,91","    0,00","    0,00","4.381,79","  988,07","15.046,05","     0,00"\n')


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith(f"_{mn.MESES[HOJE.month - 1]}_{HOJE.year}.csv"):   # o mês atual sem o "_de"
            return 200, "text/csv", CSV.encode("latin-1")
        return 404, "text/html", b""


class TestMontenegro(unittest.TestCase):
    def test_ler(self):
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in mn.ler(CSV.encode("latin-1"))],
                         [("CRISTIANO", "VICE-PREFEITO", 15687.25, 13072.44), ("GUSTAVO", "PREFEITO", 20415.91, 15046.05)])

    def test_coletar_tenta_os_dois_nomes(self):
        s = SessaoFalsa()
        linhas, resumo = mn.coletar(PREF, 1, s)
        self.assertEqual(sorted(x.mandato for x in linhas), ["prefeito", "vice-prefeito"])
        self.assertIn("_de_", s.urls[0])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
