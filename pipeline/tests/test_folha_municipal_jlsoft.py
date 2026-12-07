"""Testes do robô da JL Soft, sem rede: acha o GCASP citado na página do link e passa a ele.

    uv run -q python -m unittest tests.test_folha_municipal_jlsoft
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import jlsoft

CAJATI = {"ibge": "3509254", "uf": "SP", "municipio": "Cajati", "orgao": "camara",
          "link": "https://www.camaracajati.sp.gov.br/organograma"}
GCASP = ('<html>GCASP<input name="GXState" value=\'' +
         json.dumps({"ClienteNome": "CAMARA DE CAJATI", "ClienteFolhaFlag": True, "ClienteExibeSalarioFlag": False})
         + "'></html>")


class Sessao:
    def __init__(self, paginas):
        self.paginas = paginas

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(url)
        return self.paginas[url]


class TesteJlSoft(unittest.TestCase):
    def test_candidatos(self):
        p = '<a href="https://transparencia.camaracajati.sp.gov.br/home">Transparência em tempo real</a>'
        self.assertEqual(jlsoft.candidatos(CAJATI["link"], p),
                         [CAJATI["link"], "https://transparencia.camaracajati.sp.gov.br"])

    def test_passa_ao_gcaspp(self):
        s = Sessao({CAJATI["link"]: '<a href="https://transparencia.camaracajati.sp.gov.br/">Transparência</a>',
                    "https://www.camaracajati.sp.gov.br/home": "<html>site</html>",
                    "https://transparencia.camaracajati.sp.gov.br/home": GCASP})
        with self.assertRaisesRegex(SemConsulta, "JL Soft: a folha pública está no GCASP.*sem nenhum valor"):
            jlsoft.coletar(CAJATI, 12, s)

    def test_passa_ao_leitor_gcasp_quando_mostra_salario(self):
        com_salario = GCASP.replace('"ClienteExibeSalarioFlag": false', '"ClienteExibeSalarioFlag": true')
        s = Sessao({CAJATI["link"]: '<a href="https://transparencia.camaracajati.sp.gov.br/">Transparência</a>',
                    "https://transparencia.camaracajati.sp.gov.br/home": com_salario})
        visto = {}

        def gcasp(orgao, meses):
            visto["link"] = orgao["link"]
            ln = Linha(ibge=1, uf="SP", municipio="Cajati", orgao="camara", empresa="gcasp", mandato="vereador",
                       nome="ANA", cargo="VEREADOR", competencia="2026-10", bruto=1.0, liquido=None, situacao="",
                       fonte="x", coletado_em="2026-12-06")
            return [ln, Linha(**{**ln.__dict__, "mandato": "prefeito", "nome": "PREF"})], {"consulta": "csv"}
        linhas, resumo = jlsoft.coletar(CAJATI, 12, s, gcasp)
        self.assertEqual(visto["link"], "https://transparencia.camaracajati.sp.gov.br")
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("ANA", "jlsoft")])
        self.assertTrue(resumo["consulta"].startswith("GCASP ("))

    def test_sem_gcaspp(self):
        s = Sessao({CAJATI["link"]: "<html>nada</html>", "https://www.camaracajati.sp.gov.br/home": "<html/>"})
        with self.assertRaisesRegex(SemConsulta, "não leva a um portal"):
            jlsoft.coletar(CAJATI, 12, s)


if __name__ == "__main__":
    unittest.main()
