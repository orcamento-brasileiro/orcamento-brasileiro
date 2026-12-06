"""Robô da Datafull (Rondônia), sem rede: os dois sabores do portal, com o HTML em base64 como o site manda.

    uv run -q python -m unittest tests.test_folha_municipal_datafull
"""

from __future__ import annotations

import base64
import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import datafull as df

HOJE = date(2026, 12, 6)


def embrulha(html: str) -> bytes:
    """Como o site entrega: o HTML em escape de URL e base64, numa variável que o navegador decodifica."""
    b = base64.b64encode(urllib.parse.quote(html, encoding="latin-1").encode()).decode()
    return f'<html><script>var motherboard = "{b}";</script></html>'.encode("latin-1")


PORTAL = """<form name="portal" action="" method="POST"><select name="orgao"><option value="002">CÂMARA MUNICIPAL DE
ALTO PARAISO</option></select><select name="n_mesano"><option value="202611">Novembro / 2026</option>
<option value="202610">Outubro / 2026</option></select></form>"""
TABELA = """<table><tr><th>Detalhes</th><th>Matrícula</th><th>Nome</th><th>Cargo</th><th>Lotação</th>
<th>Local de Trabalho</th><th>Data Admissão</th><th>Jornada Semanal</th><th>Jornada Mensal</th><th>Proventos</th></tr>
<tr><td>[ Ver ]</td><td>000342</td><td>VALMIR DOS SANTOS</td><td>VEREADOR-PRESIDENTE</td><td>FOLHA DE PGTO DOS VEREADORES</td>
<td>FOLHA</td><td>01/01/2025</td><td>30h</td><td>180h</td><td>10.300,00</td></tr>
<tr><td>[ Ver ]</td><td>000479</td><td>CLAUDEMIR ARAUJO</td><td>TESOUREIRO</td><td>SERVIDORES</td>
<td>SECRETARIA</td><td>17/03/2025</td><td>30h</td><td>180h</td><td>3.231,51</td></tr></table>"""

FORMULARIO = """<form name="formulario" method="POST"><select name="tipo"><option value="ativos">Ativos</option></select>
<select name="orgao"><option value="">Selecione</option><option value="prefeitura">PREFEITURA DE MONTE NEGRO</option>
<option value="saude">FUNDO MUNICIPAL DE SAÚDE</option></select>
<select name="n_mesano"><option value="">Selecione</option><option value="30382f32303236">Agosto / 2026</option></select></form>"""


class SessaoPortal:
    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        if not url.endswith("/servidores/todos/"):
            return 404, "", b""
        if form is None:
            return 200, "text/html", embrulha(PORTAL + "<p>Error ao carregar o sistema!</p>")
        self.forms.append(form)
        return 200, "text/html", embrulha(PORTAL + (TABELA if form["n_mesano"] == "202611" else ""))


class SessaoFormulario:
    RES = "https://servicos.x.ro.gov.br/servidores/resultado/866B97/"

    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        if url.endswith("/servidores/todos/"):
            # este sabor também tem um /servidores/todos/, com outro formulário (o "ano")
            return 200, "text/html", embrulha('<form name="ano"><select name="orgao"><option value="prefeitura">P'
                                              '</option></select><select name="n_mesano"><option value="1">x</option>'
                                              '</select></form>')
        if url.endswith("/servidores/tipo/ativos/"):
            if form is None:
                return 200, "text/html", embrulha(FORMULARIO)
            self.forms.append(form)
            return 200, "text/html", embrulha(f'<script>var datafull = "{self.RES}";</script>')
        if url == self.RES:
            linha = ["<a href='/servidores/matricula/AB/'>3239</a>", "IVAIR JOSE FERNANDES", "01/01/2025", "PREFEITO",
                     "PREFEITURA MUNICIPAL", "GABINETE DO PREFEITO", "40 h Semanais", "1", "25.000,00"]
            outra = ["<a>2388</a>", "ELIANE RONCONI", "06/01/2021", "CHEFE DE GABINETE", "PREFEITURA MUNICIPAL",
                     "GABINETE DO PREFEITO", "40 h Semanais", "1", "9.750,00"]
            return 200, "application/json", json.dumps({"data": [linha, outra]}).encode("latin-1")
        return 404, "", b""


class Datafull(unittest.TestCase):
    def test_pagina_decodifica_motherboard(self):
        self.assertIn("CÂMARA MUNICIPAL", df.pagina(embrulha(PORTAL)))
        self.assertEqual(df.pagina(b"<p>sem embrulho</p>"), "<p>sem embrulho</p>")

    def test_meses_dos_dois_sabores(self):
        self.assertEqual(df.meses_publicados([("202611", "Novembro / 2026"), ("30382f32303236", "Agosto / 2026"),
                                              ("x", "lixo")]),
                         {(2026, 11): "202611", (2026, 8): "30382f32303236"})

    def test_sabor_portal(self):
        s = SessaoPortal()
        org = {"uf": "RO", "municipio": "Alto Paraíso", "orgao": "camara", "ibge": "1100403",
               "link": "https://servicosweb.camaradealtoparaiso.ro.gov.br/servidores/listar/202604/000484/002/"}
        linhas, resumo = df.coletar(org, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "VALMIR DOS SANTOS", 10300.0, None)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertTrue(all(f["orgao"] == "002" and f["acao"] == "todos" for f in s.forms))

    def test_sabor_formulario(self):
        s = SessaoFormulario()
        org = {"uf": "RO", "municipio": "Monte Negro", "orgao": "prefeitura", "ibge": "1101401",
               "link": "https://servicos.x.ro.gov.br/servidores/tipo/ativos/"}
        linhas, resumo = df.coletar(org, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto) for x in linhas],
                         [("2026-08", "prefeito", "IVAIR JOSE FERNANDES", "PREFEITO", 25000.0)])
        self.assertEqual(s.forms[0]["orgao"], "prefeitura")
        self.assertEqual(bytes.fromhex(s.forms[0]["n_mesano"]).decode(), "08/2026")

    def test_camara_sem_entidade(self):
        with self.assertRaisesRegex(SemConsulta, "não tem a Câmara"):
            df.escolher_entidade([("prefeitura", "PREFEITURA DE MONTE NEGRO")], "camara")


if __name__ == "__main__":
    unittest.main()
