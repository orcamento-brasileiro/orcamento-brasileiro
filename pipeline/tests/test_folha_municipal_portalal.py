"""Testes dos robôs do "Portal AL" e da Kalana (Alagoas), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_portalal
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import kalanacnpj, portalal, tecnos3

CANAPI = {"ibge": "2701605", "uf": "AL", "municipio": "Canapi", "orgao": "camara", "empresa": "portalal",
          "link": "https://www.canapi.al.leg.br/transparencia/servidores/folhas/servidores/"}
PAG = "https://www.canapi.al.leg.br/transparencia/servidores/folhas/servidores/"
HTML = """<select class="form-select" name="entidade" id="entidade"><option value="0">Todas</option>
<option value="1">Câmara de Canapi</option></select>
<select class="form-select" name="processamento" id="processamento">
<option value="2026-10-01.1">10/2026 - Mensal</option><option value="2026-10-01.2">10/2026 - 13º Salário</option>
<option value="2026-09-01.1">09/2026 - Mensal</option></select>"""


class SessaoFalsa:
    def __init__(self, get=None, post=None, status=None):
        self.get, self.post, self.status, self.pedidos = get or {}, post or {}, status or {}, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if form is not None:
            return json.dumps(self.post[(url, form["filtros[1][value]"], form["start"])])
        if url not in self.get:
            raise ConnectionError(f"{url}: 404")
        return self.get[url]

    def pedir(self, url, form=None, **kw):
        if url in self.status:
            return self.status[url], "", b"Manutencao"
        if url in self.get:
            return 200, "", self.get[url].encode()
        return 404, "", b""


class TestPortalAL(unittest.TestCase):
    def test_processamentos_so_mensal(self):
        self.assertEqual(portalal.processamentos(HTML), {(2026, 10): "2026-10-01.1", (2026, 9): "2026-09-01.1"})

    def test_tabela_paginada(self):
        ver = {"matricula": "1", "cpf": "000.000.000-00", "nome": "ALUISIO", "funcao": "004 - VEREADOR",
               "orgao": "CAMARA", "bruto": "10000.00", "desconto": "2557.62", "liquido": "7442.38"}
        outro = {**ver, "nome": "ALCIDES", "funcao": "080 - ASSESSOR PARLAMENTAR"}
        db = PAG + "db.datatables.php"
        post = {(db, "2026-10-01.1", "0"): {"iTotalDisplayRecords": 501, "data": [outro] * 500},
                (db, "2026-10-01.1", "500"): {"iTotalDisplayRecords": 501, "data": [ver]},
                (db, "2026-09-01.1", "0"): {"iTotalDisplayRecords": 1, "data": [ver]}}
        s = SessaoFalsa(get={PAG: HTML}, post=post)
        with mock.patch("orcamento_pipeline.folha_municipal.robos._mensal.date", **{"today.return_value": date(2026, 12, 6)}):
            linhas, resumo = portalal.coletar(CANAPI, 12, s)
        self.assertEqual([(x.competencia, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "004 - VEREADOR", 10000.0, 7442.38), ("2026-09", "004 - VEREADOR", 10000.0, 7442.38)])
        self.assertNotIn("000.000", repr(linhas))

    def test_iframe_do_municipio_online(self):
        script = "$frame.attr('src', 'https://www.municipioonline.com.br/al/camara/coqueiroseco/cidadao/servidor');"
        s = SessaoFalsa(get={PAG: "<iframe id=\"iframe-central\" src=\"\"></iframe>", PAG + "script.js": script})
        visto = {}

        def robo(orgao, meses):
            visto["link"] = orgao["link"]
            return [Linha(ibge=1, uf="AL", municipio="C", orgao="camara", empresa="x", mandato="vereador", nome="N",
                          cargo="VEREADOR", competencia="2026-11", bruto=1.0, liquido=1.0, situacao="", fonte="f",
                          coletado_em="d")], {"consulta": "mo"}

        with mock.patch.object(tecnos3, "coletar", robo):
            linhas, resumo = portalal.coletar(CANAPI, 12, s)
        self.assertIn("municipioonline.com.br/al/camara/coqueiroseco", visto["link"])
        self.assertEqual(linhas[0].empresa, "portalal")

    def test_so_pdf(self):
        s = SessaoFalsa(get={PAG: '<a href="/transparencia/servidores/folhas/servidores/prefeitura">P</a>'})
        with self.assertRaises(SemConsulta):
            portalal.coletar(CANAPI, 12, s)


class TestKalana(unittest.TestCase):
    def test_fora_do_ar_e_erro(self):
        link = "https://kalana.com.br/transparencia/12263869000108/0000/servidores?m=false"
        s = SessaoFalsa(status={link: 503})
        with self.assertRaises(ConnectionError) as e:
            kalanacnpj.coletar({"link": link}, 12, s)
        self.assertIn("fora do ar", str(e.exception))

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            kalanacnpj.cnpj("https://www.jundia.al.gov.br/transparencia")


if __name__ == "__main__":
    unittest.main()
