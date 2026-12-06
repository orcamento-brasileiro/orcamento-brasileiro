"""Testes do robô da Duo Software, sem rede: o link da página de transparência, o SICONT e o PortalBS da JBS.

    uv run -q python -m unittest tests.test_folha_municipal_duosoftware
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import duosoftware as d

CAMARA = {"ibge": "2300101", "uf": "CE", "municipio": "Abaiara", "orgao": "camara",
          "empresa": "outra:duosoftware.com.br", "link": "https://camaraabaiara.ce.gov.br/portal-da-transparencia/",
          "site": "https://camaraabaiara.ce.gov.br/"}
PREFEITURA = {**CAMARA, "ibge": "2302503", "municipio": "Brejo Santo", "orgao": "prefeitura",
              "link": "https://www.brejosanto.ce.gov.br/transparencia/"}
PORTAL = "https://bssistemasweb.com.br/portal-c002"

ABAIARA = """<a href="https://bssistemasweb.com.br/portal-c002/sim/contra-cheque/login.xhtml">Conta-Cheques</a>
<a href="https://bssistemasweb.com.br/portal-c002/">Portal da Transparência – Atual</a>
<a href="https://www.governotransparente.com.br/11399588">Portal da Transparência – 2023</a>
<a href="https://bssistemasweb.com.br/PortalBS/acesso.bs?ug=c002&ano=2019">Portal da Transparência – Exercícios
anteriores</a>"""

SICONT = """<form id="formGastosPessoais" name="formGastosPessoais" method="post"
action="/portal-c002/execucao/gastos-pessoais/index.xhtml">
<label id="formGastosPessoais:j_idt112">Data Inicial: </label><input id="formGastosPessoais:j_idt114"
name="formGastosPessoais:j_idt114" type="text" value="01/11/2026" placeholder="__/__/____" />
<input id="formGastosPessoais:j_idt119" name="formGastosPessoais:j_idt119" type="text" value="30/11/2026"
placeholder="__/__/____" /><button id="formGastosPessoais:j_idt122" name="formGastosPessoais:j_idt122"
type="submit"><span class="ui-button-text">Buscar</span></button>
<div id="formGastosPessoais:dtGastosPessoais" class="ui-datatable"></div>
<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="-123:456" /></form>"""


def tr(i, nome, cargo, ref, bruto, liq):
    return (f'<tr data-ri="{i}" class="ui-widget-content" role="row"><td>{i}</td><td>{nome}</td><td>CAMARA</td>'
            f'<td>{cargo}</td><td>{ref}</td><td>{bruto}</td><td>1,00</td><td>{liq}</td><td>ATIVO</td></tr>')


class Sessao:
    """Responde por URL (GET) e, nos POSTs, por uma função do formulário."""

    def __init__(self, paginas: dict, post=None):
        self.paginas, self.post, self.forms = paginas, post, []

    def texto(self, url, form=None, **kw):
        if form is not None:
            self.forms.append(form)
            return self.post(url, form)
        if url not in self.paginas:
            raise ConnectionError(f"{url}: 404")
        return self.paginas[url]

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        t = self.texto(url, form)
        return 200, "text/html", t.encode("latin-1")


class TestDestino(unittest.TestCase):
    def test_sicont_atual_e_nao_os_anos_passados(self):
        self.assertEqual(d.destino(ABAIARA, CAMARA["link"]), ("sicont", PORTAL))

    def test_folha_do_governo_transparente_vem_primeiro(self):
        p = ('<a href="https://www.governotransparente.com.br/11559587">Portal Contábil Atual</a>'
             '<a href="https://folha.governotransparente.com.br/230080402">Folha de Pagamento</a>'
             '<a href="http://www.bssistemasweb.com.br/transparencia/home?ug=c011&ano=2022">Portal 2022</a>')
        self.assertEqual(d.destino(p, "https://x/"),
                         ("governo-transparente", "https://folha.governotransparente.com.br/230080402"))

    def test_portalbs_e_sstransparencia(self):
        p = '<a href="https://www.bssistemasweb.com.br/PortalBS/despesa-pessoal.bs?ug=C110&ano=2026">DESPESAS</a>'
        self.assertEqual(d.destino(p, "https://x/"), ("portalbs", "C110"))
        p = ('<a href="http://www.sstransparenciamunicipal.net:90/transparencia/transparenciaisapi.dll?entcod=283">'
             'Portal da Transparência – Atual</a>')
        self.assertEqual(d.destino(p, "https://x/")[0], "sstransparencia")
        self.assertIsNone(d.destino('<a href="/vereadores/">Vereadores</a>', "https://x/"))

    def test_competencia(self):
        self.assertEqual(d.competencia("OUTUBRO DE 2026"), (2026, 10))
        self.assertEqual(d.competencia("MARÇO DE 2025"), (2025, 3))
        self.assertEqual(d.competencia("202609"), (2026, 9))
        self.assertIsNone(d.competencia("N/A"))


class TestSicont(unittest.TestCase):
    def sessao(self, linhas, ini="01/07/2025"):
        def post(url, form):
            self.assertEqual(url, "https://bssistemasweb.com.br/portal-c002/execucao/gastos-pessoais/index.xhtml")
            self.assertEqual(form["javax.faces.ViewState"], "-123:456")
            self.assertEqual(form["formGastosPessoais:j_idt114"], ini)  # 12 meses + 6 de folga
            self.assertEqual(form["formGastosPessoais:j_idt119"], "31/12/2026")
            if form["javax.faces.source"] == "formGastosPessoais:j_idt122":
                return (f'<partial-response><update id="formGastosPessoais:dtGastosPessoais">{"".join(linhas[:7])}'
                        f"rowCount:{len(linhas)}</update></partial-response>")
            primeiro = int(form["formGastosPessoais:dtGastosPessoais_first"])
            n = int(form["formGastosPessoais:dtGastosPessoais_rows"])
            return ('<partial-response><update id="formGastosPessoais:dtGastosPessoais">'
                    + "".join(linhas[primeiro:primeiro + n]) + "</update></partial-response>")
        return Sessao({PORTAL + "/execucao/gastos-pessoais/": SICONT}, post)

    def test_camara_vice_prefeito_conta_como_vereador(self):
        linhas = [tr(0, "ANA", "111120 - VEREADOR", "NOVEMBRO DE 2026", "10.400,00", "7.000,00"),
                  tr(1, "BIA", "111255 - VICE-PREFEITO", "NOVEMBRO DE 2026", "10.400,00", "4.612,38"),
                  tr(2, "CAIO", "111301 - ASSESSOR", "NOVEMBRO DE 2026", "3.000,00", "2.000,00"),
                  tr(3, "ANA", "111120 - VEREADOR", "OUTUBRO DE 2026", "10.400,00", "7.000,00")]
        out, resumo = d.coletar_sicont(CAMARA, 12, self.sessao(linhas), PORTAL, hoje=date(2026, 12, 6))
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.bruto, x.liquido) for x in out],
                         [("2026-11", "ANA", "vereador", 10400.0, 7000.0),
                          ("2026-11", "BIA", "vereador", 10400.0, 4612.38),
                          ("2026-10", "ANA", "vereador", 10400.0, 7000.0)])
        self.assertEqual(out[1].cargo, "VEREADOR (no portal: 111255 - VICE-PREFEITO)")
        self.assertEqual(out[0].empresa, "duosoftware")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_pagina_a_pagina(self):
        linhas = [tr(i, f"PESSOA {i}", "111120 - VEREADOR", "NOVEMBRO DE 2026", "1,00", "1,00") for i in range(450)]
        s = self.sessao(linhas, ini="01/01/2025")
        regs = d.folha_sicont(s, PORTAL, date(2025, 1, 1), date(2026, 12, 31), "")
        self.assertEqual(len(regs), 450)
        self.assertEqual([f.get("formGastosPessoais:dtGastosPessoais_first") for f in s.forms],
                         [None, "0", "50", "100", "150", "200", "250", "300", "350", "400"])
        self.assertEqual(len({r["nome"] for r in regs}), 450)

    def test_redirect_ao_500_e_erro_e_nao_mes_vazio(self):
        def post(url, form):
            if form["javax.faces.source"] == "formGastosPessoais:j_idt122":
                return ('<partial-response><update id="formGastosPessoais:dtGastosPessoais">'
                        + "".join(tr(i, "X", "111120 - VEREADOR", "NOVEMBRO DE 2026", "1,00", "1,00") for i in range(7))
                        + "rowCount:80</update></partial-response>")
            return '<partial-response id="j_id1"><redirect url="/portal-c002/500.xhtml"></redirect></partial-response>'
        s = Sessao({PORTAL + "/execucao/gastos-pessoais/": SICONT}, post)
        with self.assertRaisesRegex(ConnectionError, "500.xhtml"):
            d.folha_sicont(s, PORTAL, date(2025, 7, 1), date(2026, 12, 31), "")

    def test_prefeitura_busca_prefeit(self):
        linhas = [tr(0, "MARIA", "111250 - PREFEITO", "OUTUBRO DE 2026", "16.000,00", "11.792,38")]
        s = self.sessao(linhas)
        out, _ = d.coletar_sicont(PREFEITURA, 12, s, PORTAL, hoje=date(2026, 12, 6))
        self.assertEqual(s.forms[0]["formGastosPessoais:search"], "PREFEIT")
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in out], [("MARIA", "prefeito", 16000.0)])

    def test_pagina_sem_os_campos_e_erro(self):
        with self.assertRaises(ConnectionError):
            d._campos_sicont("<html></html>")


PBS = """<form id="formEmpenhos" name="formEmpenhos" method="post" action="/PortalBS/despesa-pessoal.bs;jsessionid=AB">
<input type="hidden" name="javax.faces.ViewState" value="vs1" /></form>"""


def tr_pbs(nome, ref, vinculo, cargo, bruto, liq):
    return (f"<tr><td>1</td><td>{nome}</td><td>{ref}</td><td>{vinculo}</td><td>{cargo}</td><td>ATIVO</td>"
            f"<td>{bruto}</td><td>0,00</td><td>{liq}</td></tr>")


class TestPortalBS(unittest.TestCase):
    def test_mes_a_mes_e_presidente_eletivo(self):
        meses = {"OUTUBRO": [tr_pbs("ANTONIO ELTON", "202610", "CARGO ELETIVO", "PRESIDENTE", "10.430,00",
                                    "4.386,79"),
                             tr_pbs("CRISTIANE", "202610", "CARGO ELETIVO", "VEREADOR", "10.430,00", "7.754,13"),
                             tr_pbs("JOSE", "202610", "EFETIVO", "AUXILIAR", "1.500,00", "1.300,00")],
                 "SETEMBRO": [tr_pbs("CRISTIANE", "202609", "CARGO ELETIVO", "VEREADOR", "10.430,00", "7.754,13")],
                 "NOVEMBRO": ['<tr><td></td><td>N/A</td><td></td><td></td><td></td><td></td><td>0,00</td>'
                              '<td>0,00</td><td>0,00</td></tr>']}

        def post(url, form):
            self.assertEqual(url, "https://bssistemasweb.com.br/PortalBS/despesa-pessoal.bs;jsessionid=AB")
            self.assertEqual(form["javax.faces.ViewState"], "vs1")
            return "<partial-response>" + "".join(meses.get(form["competencia"], [])) + "</partial-response>"

        s = Sessao({"https://bssistemasweb.com.br/PortalBS/despesa-pessoal.bs?ug=C110&ano=2026": PBS,
                    "https://bssistemasweb.com.br/PortalBS/despesa-pessoal.bs?ug=C110&ano=2025": PBS}, post)
        out, resumo = d.coletar_portalbs({**CAMARA, "municipio": "Mucambo"}, 2, s, "C110", hoje=date(2026, 12, 6))
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido) for x in out],
                         [("2026-10", "ANTONIO ELTON", "VEREADOR (no portal: PRESIDENTE)", 10430.0, 4386.79),
                          ("2026-10", "CRISTIANE", "VEREADOR", 10430.0, 7754.13),
                          ("2026-09", "CRISTIANE", "VEREADOR", 10430.0, 7754.13)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")


class TestColetar(unittest.TestCase):
    def test_governo_transparente_pelo_robo_dele(self):
        p = '<a href="https://folha.governotransparente.com.br/230080402">Folha de Pagamento</a>'
        s = Sessao({CAMARA["link"]: p})
        chamado = {}

        def gt(orgao, meses):
            chamado.update(orgao)
            return [], {"consulta": "x", "ultimo_mes": "2026-10", "meses_publicados": 3}

        out, resumo = d.coletar(CAMARA, 12, s, {"governo-transparente": (gt, "Governo Transparente")})
        self.assertEqual(chamado["link"], "https://folha.governotransparente.com.br/230080402")
        self.assertTrue(resumo["consulta"].startswith("Governo Transparente"))

    def test_sem_link(self):
        s = Sessao({CAMARA["link"]: '<a href="/vereadores/">Vereadores</a>'})
        with self.assertRaisesRegex(SemConsulta, "não tem link para a folha"):
            d.coletar(CAMARA, 12, s, {})


if __name__ == "__main__":
    unittest.main()
