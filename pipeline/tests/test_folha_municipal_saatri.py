"""Testes do robô da Saatri, sem rede: o redirecionamento para a IM Publicações e o menu da folha sem destino.

    uv run -q python -m unittest tests.test_folha_municipal_saatri
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import saatri

ANAGE = {"ibge": "2901205", "uf": "BA", "municipio": "Anagé", "orgao": "prefeitura",
         "link": "https://anage.ba.gov.br/transparencia/pessoal", "site": "https://anage.ba.gov.br/home"}
MULUNGU = {"ibge": "2922052", "uf": "BA", "municipio": "Mulungu do Morro", "orgao": "prefeitura",
           "link": "https://transparencia.mulungudomorro.ba.gov.br", "site": ""}
IM = "https://impublicacoes.org/transparencia131/folhapag.php?id=ba_pm_anage"


def abrir(url):
    if url == ANAGE["link"]:
        return IM, "<html>Folha de pagamento</html>"      # 302 → 302 → IM Publicações
    if url == MULUNGU["link"]:
        return url, '<a href="#">Pessoal</a><a href="#">Folha de Pagamento</a><a href="/receitas">Receitas</a>'
    raise ConnectionError(url)


def linha(nome, mandato):
    return Linha(ibge=1, uf="BA", municipio="Anagé", orgao="prefeitura", empresa="impublicacoes", mandato=mandato,
                 nome=nome, cargo=mandato.upper(), competencia="2026-10", bruto=1.0, liquido=None, situacao="",
                 fonte=IM, coletado_em="2026-12-06")


class TesteSaatri(unittest.TestCase):
    def test_anage(self):
        visto = {}

        def im(o, m):
            visto["link"] = o["link"]
            return [linha("PREF", "prefeito"), linha("VER", "vereador")], {"consulta": "x"}
        linhas, _ = saatri.coletar(ANAGE, 12, abrir, {"impublicacoes": im})
        self.assertEqual(visto["link"], IM)
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("PREF", "saatri")])

    def test_mulungu(self):
        with self.assertRaisesRegex(SemConsulta, "não publica a folha nominal"):
            saatri.coletar(MULUNGU, 12, abrir, {})


if __name__ == "__main__":
    unittest.main()
