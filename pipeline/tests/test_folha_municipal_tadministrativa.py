"""Robô da transparenciadministrativa.com.br (InforFolha, Workcenter), sem rede: páginas falsas no formato do portal.

    uv run python -m unittest tests.test_folha_municipal_tadministrativa
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from dataclasses import asdict

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tadministrativa as ta

F = ta.FORM
CPF_MASCARADO = "***.828.223.**-**"
NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
             "Novembro", "Dezembro"]
PERIODOS = [(2026, 11, "u-nov"), (2026, 10, "u-out"), (2026, 9, "u-set")]


def _pessoa(nome, cargo, bruto, folha="ADMINISTRAÇÃO FOLHA NORMAL"):
    return (nome, cargo, folha, bruto)


def _tabelas(ano, mes, pessoas):
    lanc = "".join(
        f'<tr data-ri="{i}" role="row"><td>1</td><td>{CPF_MASCARADO}</td><td>{n}</td><td>01/01/2025</td><td></td>'
        f'<td>{c}</td><td>{c}</td><td></td><td>GABINETE</td><td>ELETIVO</td><td>40</td><td>{f}</td>'
        f'<td>{ano}</td><td>{NOMES_MES[mes - 1]}</td><td>1,00</td><td>0,00</td><td>1,00</td></tr>'
        for i, (n, c, f, b) in enumerate(pessoas[:10]))
    nominal = "".join(
        f'<tr data-ri="{i}" role="row"><td>1</td><td>{CPF_MASCARADO}</td><td>{n}</td><td>01/01/2025</td>'
        f'<td>{c}</td><td>{c}</td><td>GABINETE DO PREFEITO</td><td>ELETIVO</td><td>{f}</td><td>40</td>'
        f'<td>{b:,.2f}</td><td>100,00</td><td>{b - 100:,.2f}</td></tr>'.replace(",", "X").replace(".", ",").replace("X", ".")
        for i, (n, c, f, b) in enumerate(pessoas))
    return (f'<tbody id="{F}:j_idt28:dataTableFuncionarioLotacaoLancamento_data" class="ui-datatable-data">{lanc}</tbody>'
            f'<tbody id="{F}:j_idt28:dataTableFuncionarioLotacaoLancamentoRelacaoNominal_data">{nominal}</tbody>')


def _pagina(pessoas, periodos=PERIODOS):
    opcoes = '<option value="">Selecione o Período</option>' + "".join(
        f'<option value="{u}">{NOMES_MES[m - 1].upper()} - {a}</option>' for a, m, u in periodos)
    ano, mes = (periodos[0][0], periodos[0][1]) if periodos else (2026, 1)
    return (f'<form id="{F}" name="{F}" method="post" action="/inforfolha/contracheque/remuneracao.xhtml;'
            f'jsessionid=ABC" enctype="application/x-www-form-urlencoded">'
            f'<label id="{F}:j_idt23" class="ui-outputlabel ui-widget">Câmara Municipal de Teste</label>'
            f'<select id="{F}:periodo_input" name="{F}:periodo_input" tabindex="-1">{opcoes}</select>'
            f'<script>PrimeFaces.cw("SelectOneMenu","w",{{behaviors:{{itemSelect:function(ext,event) {{'
            f'PrimeFaces.ab({{s:"{F}:periodo",e:"itemSelect",p:"{F}:periodo",u:"{F}:tabelas"}},ext);}}}}}});</script>'
            + (_tabelas(ano, mes, pessoas) if periodos else "") +
            '<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="VS-1" /></form>')


def _parcial(ano, mes, pessoas, vs="VS-2"):
    return ("<?xml version='1.0' encoding='UTF-8'?><partial-response id=\"j_id1\"><changes>"
            f'<update id="{F}:tabelas"><![CDATA[{_tabelas(ano, mes, pessoas)}]]></update>'
            f'<update id="j_id1:javax.faces.ViewState:0"><![CDATA[{vs}]]></update></changes></partial-response>')


class PortalFalso(ta.Portal):
    """GET: status por host; POST: devolve o mês pedido."""

    def __init__(self, get, post=None):
        self.get_, self.post_, self.gets, self.posts = get, post, [], []

    def get(self, url):
        self.gets.append(url)
        return self.get_(url)

    def post(self, url, campos):
        self.posts.append((url, campos))
        return self.post_(campos)


class SiteFalso(ta.Site):
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def pagina(self, url):
        self.pedidos.append(url)
        return self.paginas.get(url, "")


ORGAO = {"ibge": "2111672", "uf": "MA", "municipio": "Teste", "orgao": "prefeitura", "site": "https://www.teste.ma.gov.br/",
         "link": "http://www.transparenciadministrativa.com.br/inforfolha/contracheque/remuneracao.xhtml?token=d0ee6b0c-8da6"}


class LerPagina(unittest.TestCase):
    def test_meses_tabela_e_sem_cpf(self):
        p = ta.ler_pagina(_pagina([_pessoa("ANA", "PREFEITO(A) MUNICIPAL", 14000)]))
        self.assertEqual([x[0] for x in p["periodos"]], [(2026, 11), (2026, 10), (2026, 9)])
        self.assertEqual(p["periodos"][1][1], "u-out")
        self.assertEqual(p["mostrado"], (2026, 11))
        self.assertEqual(p["viewstate"], "VS-1")
        self.assertEqual(p["acao"], "/inforfolha/contracheque/remuneracao.xhtml;jsessionid=ABC")
        self.assertEqual(p["render"], f"{F}:tabelas")
        self.assertEqual(p["pessoas"], [{"nome": "ANA", "cargo": "PREFEITO(A) MUNICIPAL",
                                         "funcao": "PREFEITO(A) MUNICIPAL", "folha": "ADMINISTRAÇÃO FOLHA NORMAL",
                                         "bruto": 14000.0, "liquido": 13900.0}])
        self.assertNotIn("828.223", json.dumps(p))

    def test_resposta_parcial(self):
        p = ta.ler_pagina(_parcial(2026, 10, [_pessoa("ANA", "VEREADOR", 5000)]))
        self.assertEqual((p["mostrado"], p["viewstate"], len(p["pessoas"])), ((2026, 10), "VS-2", 1))

    def test_link_novo_no_site_do_orgao(self):
        html = '<a href="https://administracaopublica.com.br/v2/folhadomaranhao/relacao-nominal?token=ab12">folha</a>'
        site = SiteFalso({"https://teste.ma.gov.br/transparencia": html})
        self.assertEqual(ta.link_novo(ORGAO, site),
                         "https://administracaopublica.com.br/v2/folhadomaranhao?token=ab12")
        self.assertIn("https://www.teste.ma.gov.br/transparencia", site.pedidos)   # tentou o www antes
        self.assertIsNone(ta.link_novo(ORGAO, SiteFalso({})))


class Coletar(unittest.TestCase):
    def _portal(self, primeiro_host_fora=True):
        pessoas = {
            (2026, 11): [_pessoa("ANA", "PREFEITO(A) MUNICIPAL", 14000), _pessoa("BIA", "VICE PREFEITO(A)", 7000),
                         _pessoa("CAIO", "SECRETARIO", 5000), _pessoa("ANA", "PREFEITO(A) MUNICIPAL", 14000, "Férias")],
            (2026, 10): [_pessoa("ANA", "PREFEITO(A) MUNICIPAL", 13000), _pessoa("ANA", "PREFEITO(A) MUNICIPAL", 1000),
                         _pessoa("BIA", "VICE PREFEITO(A)", 7000)],
        }

        def get(url):
            if primeiro_host_fora and "transparenciadministrativa" in url:
                return 503, "<h1>Service Unavailable</h1>"
            return 200, _pagina(pessoas[(2026, 11)])

        def post(campos):
            mes = {"u-out": (2026, 10), "u-set": (2026, 9)}[campos[f"{F}:periodo_input"]]
            return _parcial(*mes, pessoas.get(mes, []))

        return PortalFalso(get, post)

    def test_inforfolha_com_host_antigo_fora(self):
        portal = self._portal()
        linhas, resumo = ta.coletar(ORGAO, 3, site=SiteFalso({}), portal=portal)
        self.assertEqual(len(portal.gets), 2)
        self.assertIn("www.inforfolha.com.br", portal.gets[1])
        # o mês do GET não é pedido de novo; os outros vão por POST no action com jsessionid e o ViewState
        self.assertEqual([c[f"{F}:periodo_input"] for _, c in portal.posts], ["u-out", "u-set"])
        self.assertTrue(portal.posts[0][0].endswith(";jsessionid=ABC"))
        self.assertEqual(portal.posts[0][1]["javax.faces.ViewState"], "VS-1")
        self.assertEqual(portal.posts[1][1]["javax.faces.ViewState"], "VS-2")
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto) for x in linhas), [
            ("2026-10", "prefeito", "ANA", 14000.0), ("2026-10", "vice-prefeito", "BIA", 7000.0),
            ("2026-11", "prefeito", "ANA", 14000.0), ("2026-11", "vice-prefeito", "BIA", 7000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertIn("fora: Férias", resumo["consulta"])
        self.assertNotIn("828.223", json.dumps([asdict(x) for x in linhas]))

    def test_mes_trocado_vira_erro(self):
        portal = self._portal()
        portal.post_ = lambda campos: _parcial(2026, 11, [_pessoa("ANA", "VEREADOR", 5000)])
        with self.assertRaises(ConnectionError):
            ta.coletar(ORGAO, 2, site=SiteFalso({}), portal=portal)

    def test_sem_meses_e_fora_do_ar(self):
        vazio = PortalFalso(lambda url: (200, _pagina([], periodos=[])))
        with self.assertRaises(SemConsulta):
            ta.coletar(ORGAO, 2, site=SiteFalso({}), portal=vazio)
        fora = PortalFalso(lambda url: (503, "fora"))
        with self.assertRaises(ConnectionError):
            ta.coletar(ORGAO, 2, site=SiteFalso({}), portal=fora)

    def test_portal_novo_usa_o_robo_admpublica(self):
        from orcamento_pipeline.folha_municipal.robos import admpublica
        pedidos = []

        class NovoFalso(admpublica.Portal):
            def pagina(self, url):
                pedidos.append(url)
                q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                pessoa = {"nome": "ANA", "descricao": "VEREADOR", "valor_bruto": "5000.00", "valor_liquido": "4500.00",
                          "mes": 10, "ano": 2026, "tipo_folha": "Folha Mensal"}
                fluxo = "20:" + json.dumps(pessoa) + "\n1f:" + json.dumps(
                    ["$", "$L1e", None, {"lancamentos": "$20", "meta": {"page": 1, "totalPages": 1},
                                         "tipos": [{"tipo_folha": "Folha Mensal"}]}]) + "\n"
                assert q["token"] == ["ab12"]
                return ('<select name="PERIODO"><option value="10-2026">x</option></select>'
                        f"<script>self.__next_f.push([1,{json.dumps(fluxo)}])</script>")

        site = SiteFalso({"https://www.teste.ma.gov.br/transparencia":
                          '<a href="https://administracaopublica.com.br/v2/folhadomaranhao?token=ab12">'})
        portal = PortalFalso(lambda url: self.fail("não deveria ir ao InforFolha"))
        linhas, resumo = ta.coletar({**ORGAO, "orgao": "camara"}, 2, site=site, portal=portal,
                                    portal_novo=NovoFalso())
        self.assertEqual([(x.nome, x.competencia, x.bruto) for x in linhas], [("ANA", "2026-10", 5000.0)])
        self.assertTrue(resumo["consulta"].startswith("mudou para https://administracaopublica.com.br/v2/"))
        self.assertEqual(portal.gets, [])

    def test_portal_novo_vazio_cai_no_inforfolha(self):
        from orcamento_pipeline.folha_municipal.robos import admpublica

        class NovoVazio(admpublica.Portal):
            def pagina(self, url):
                return '<select name="PERIODO"></select>'

        site = SiteFalso({"https://www.teste.ma.gov.br/transparencia":
                          '<a href="https://administracaopublica.com.br/v2/folhadomaranhao?token=ab12">'})
        linhas, resumo = ta.coletar(ORGAO, 1, site=site, portal=self._portal(), portal_novo=NovoVazio())
        self.assertEqual(len(linhas), 2)
        self.assertIn("está sem meses", resumo["consulta"])
        vazio = PortalFalso(lambda url: (200, _pagina([], periodos=[])))
        with self.assertRaises(SemConsulta):
            ta.coletar(ORGAO, 1, site=site, portal=vazio, portal_novo=NovoVazio())


if __name__ == "__main__":
    unittest.main()
