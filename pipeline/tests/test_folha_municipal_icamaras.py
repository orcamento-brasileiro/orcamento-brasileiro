"""Testes do robô da iCâmaras, sem rede: para onde o site manda (CittaWeb ou System) e o formulário JSF da System.

    uv run -q python -m unittest tests.test_folha_municipal_icamaras
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import icamaras

DOUTOR = {"ibge": "4306551", "uf": "RS", "municipio": "Doutor Ricardo", "orgao": "camara",
          "link": "https://www.doutorricardo.rs.leg.br/", "site": "https://www.doutorricardo.rs.leg.br/"}
VALE = {"ibge": "4322533", "uf": "RS", "municipio": "Vale Verde", "orgao": "camara",
        "link": "https://www.valeverde.rs.leg.br/", "site": ""}
CITTA = "https://doutorricardo.cittaweb.com.br/citta/#/transparencia"
SYS = "https://sistema.valeverde.rs.gov.br:8185/sys523/publico/index.xhtml"

FORM = """<form id="form1" name="form1" method="post" action="/sys523/publico/remuneracao.xhtml">
<input type="hidden" name="form1" value="form1" />
<select name="form1:j_idt100_input"><option value="1">PREFEITURA MUNICIPAL</option>
<option value="2">CAMARA DE VEREADORES</option></select>
<select name="form1:j_idt101_input"><option value="1" selected="selected">JANEIRO</option>
<option value="2">FEVEREIRO</option></select>
<select name="form1:j_idt102_input"><option value="2026">2026</option><option value="2025">2025</option></select>
<select name="form1:j_idt103_input"><option value="1">ADIANTAMENTO</option><option value="3">FOLHA DE PAGAMENTO</option>
</select>
<select name="form1:j_idt104_input"><option value="">TODOS</option><option value="P">AGENTES POLITICOS</option></select>
<input type="text" name="form1:nome" value="" />
</form><input type="hidden" name="javax.faces.ViewState" value="vs1" />"""


def tabela(linhas, total):
    cab = ("<thead><tr><th></th><th>Nome do Servidor</th><th>Função</th><th>Lotação</th><th>Regime Jurídico</th>"
           "<th>Admissão</th><th>Rescisão</th><th>Total de Proventos</th></tr></thead>")
    trs = cab + "".join(f'<tr data-ri="{i}"><td></td><td>{n}</td><td>Vereador(a)</td><td>CAMARA</td><td>AGENTE POLITICO</td>'
                  f'<td>01/01/2025</td><td></td><td>{v}</td></tr>' for i, (n, v) in enumerate(linhas))
    return f"<partial-response><table>{trs}</table><span>Registros: 1 - {len(linhas)} / {total}</span>"


def linha(nome, mandato="vereador"):
    return Linha(ibge=1, uf="RS", municipio="Doutor Ricardo", orgao="camara", empresa="cittaweb", mandato=mandato,
                 nome=nome, cargo=mandato.upper(), competencia="2026-10", bruto=1.0, liquido=None, situacao="",
                 fonte=CITTA, coletado_em="2026-12-06")


class Sessao:
    def __init__(self, paginas, respostas=()):
        self.paginas, self.respostas, self.forms = paginas, list(respostas), []

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(url)
        return self.paginas[url]

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.forms.append(form)
        return 200, "text/xml", self.respostas.pop(0).encode()


class TesteIcamaras(unittest.TestCase):
    def test_destino(self):
        p = f"<a onclick=\"abrePopTelaInteira('{CITTA}', 'Portal da Transparência')\">Portal</a>"
        self.assertEqual(icamaras.destino([("https://x/", p)]), CITTA)
        p = f"<a onclick=\"abrePopTelaInteira('{SYS}', 'Portal')\">Portal</a>"
        self.assertEqual(icamaras.destino([("https://x/", p)]), SYS)
        self.assertIsNone(icamaras.destino([("https://x/", "<a href='/noticias'>x</a>")]))

    def test_repassa_cittaweb(self):
        p = f"<a onclick=\"abrePopTelaInteira('{CITTA}', 'Portal da Transparência')\">Portal</a>"
        s = Sessao({DOUTOR["link"]: p})
        robos = {"cittaweb": lambda o, m: ([linha("ANA"), linha("PREF", "prefeito")], {"consulta": o["link"]})}
        linhas, resumo = icamaras.coletar(DOUTOR, 12, s, robos)
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("ANA", "icamaras")])
        self.assertIn("1 linhas de mandato do outro órgão", resumo["consulta"])

    def test_ler_formulario(self):
        acao, campos, papeis = icamaras.ler_formulario(FORM)
        self.assertEqual(acao, "/sys523/publico/remuneracao.xhtml")
        self.assertEqual({k: papeis[k] for k in ("entidade", "mes", "ano", "tipo", "vinculo")},
                         {"entidade": "form1:j_idt100_input", "mes": "form1:j_idt101_input",
                          "ano": "form1:j_idt102_input", "tipo": "form1:j_idt103_input",
                          "vinculo": "form1:j_idt104_input"})
        self.assertEqual(campos["javax.faces.ViewState"], "vs1")

    def test_ler_tabela(self):
        linhas, total = icamaras.ler_tabela(tabela([("ANA", "R$ 5.483,94")], 1))
        self.assertEqual((linhas[0]["nome"], linhas[0]["cargo"], linhas[0]["bruto"], total),
                         ("ANA", "Vereador(a)", "R$ 5.483,94", 1))

    def test_system_pagina(self):
        pagina = "https://sistema.valeverde.rs.gov.br:8185/sys523/publico/remuneracao.xhtml"
        s = Sessao({pagina: FORM}, [tabela([("ANA", "R$ 5.483,94")], 2), tabela([("BETO", "R$ 8.225,91")], 2)])
        sy = icamaras.System(SYS, s)
        linhas, resumo = icamaras.coletar_system(VALE, 1, SYS, sy, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.competencia) for x in linhas],
                         [("ANA", "vereador", 5483.94, "2026-12"), ("BETO", "vereador", 8225.91, "2026-12")])
        f = s.forms[0]
        self.assertEqual((f["form1:j_idt100_input"], f["form1:j_idt103_input"], f["form1:j_idt104_input"],
                          f["form1:j_idt101_input"], f["form1:j_idt102_input"]), ("2", "3", "P", "12", "2026"))
        self.assertEqual(s.forms[1]["form1:tbl_first"], "1")
        self.assertIn("CAMARA DE VEREADORES", resumo["consulta"])

    def test_site_sem_portal(self):
        with self.assertRaises(SemConsulta):
            icamaras.coletar(VALE, 12, Sessao({VALE["link"]: "<html>site</html>"}))


if __name__ == "__main__":
    unittest.main()
