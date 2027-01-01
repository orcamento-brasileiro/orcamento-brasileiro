"""Robô do Portal TDA (leideacesso.etransparencia.com.br), sem rede: respostas falsas do portal.

    uv run -q python -m unittest tests.test_folha_municipal_etransparencia
"""

from __future__ import annotations

import html
import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import etransparencia

LINK = "https://leideacesso.etransparencia.com.br/cajuru.camara.sp/TDAPortalClient.aspx?417#"
ORGAO = {"uf": "SP", "municipio": "Cajuru", "orgao": "camara", "ibge": "3509403",
         "empresa": "outra:etransparencia.com.br", "link": LINK}

PAGINA = ('<input type="hidden" name="GXState" value=\'{"vSDT_USUARIOLOGADO":{"Usuario_Codigo":"guestuser",'
          '"Usuario_SubSite":496,"Usuario_Site":2},"SITCCOD":"2","DSHCCOD":"114"}\'>')

CARGOS = [("", "- Não Cadastrado"), ("1", "Vereador"), ("35", "Presidente da Camara"),
          ("7", "Assessor de Vereador"), ("9", "Diretor Geral")]
# (ano, mês) -> linhas da grade: (matrícula, nome, cargo código, tipo de folha, bruto, líquido)
FOLHA = {
    (2026, 11): [],   # novembro listado, mas a folha ainda não saiu
    (2026, 10): [("187", "Ivanete Xavier", "1", "Pagamento Mensal", "11.552,24", "4.103,29"),
                 ("216", "Artur Henrique", "35", "Pagamento Mensal", "13.202,56", "7.223,86"),
                 ("216", "Artur Henrique", "35", "Férias", "4.400,85", "4.400,85"),
                 ("300", "Assessora", "7", "Pagamento Mensal", "5.000,00", "4.000,00")],
    (2026, 9): [("187", "Ivanete Xavier", "1", "Pagamento Mensal", "11.552,24", "4.103,29"),
                ("187", "IVANETE XAVIER", "1", "Pagamento Mensal", "100,00", "90,00")],
    (2025, 12): [("187", "Ivanete Xavier", "1", "Pagamento Mensal", "11.000,00", "4.000,00")],
}
MESES = {2026: list(range(1, 12)), 2025: list(range(1, 13))}


def _hoje(ano, mes, dia):
    class Hoje(date):
        @classmethod
        def today(cls):
            return cls(ano, mes, dia)
    return mock.patch.object(etransparencia, "date", Hoje)


def _parm(info, alias):
    return next(p for p in info["Parms"] if p["aliasFilter"] == alias)["values"]


def _filtro_html(ano):
    def sel(alias, ops, multi=False):
        kind = "MULTI" if multi else "COMBO"
        o = "".join(f'<option value="{v}">{t}</option>' for v, t in ops)
        return f'<select id="FILTER{kind}_F1_{alias}">{o}</select>'
    return (sel("exe", [("2025", "2025"), ("2026", "2026")]) + sel("mes", [(str(m), str(m)) for m in MESES.get(ano, [])])
            + sel("car", CARGOS, True) + '<select id="FILTERMULTI_F1_car_to"><option value="ALL">Todos</option></select>'
            + sel("tpr", [("ALL", "(Todos)"), ("A", "Ativo"), ("I", "Inativo")]))


def _grade_html(linhas):
    cab = ["Matrícula", "Nome", "Secretaria", "Cargo", "Tipo Folha", "Condição", "Salário Bruto", "Salário Líquido"]
    nomes = dict(CARGOS)
    h = '<table class="Grid_table"><tbody><tr class="Grid_title">' + "".join(f"<td>{c}</td>" for c in cab) + "</tr>"
    h += '<tr class="Grid_line"><td><span> </span></td><td><span> </span></td><td></td><td></td>' \
         '<td><span> Pagamento Mensal</span></td><td></td><td>1,00</td><td>1,00</td></tr>'   # total
    for mat, nome, car, tipo, bruto, liq in linhas:
        cel = [mat, nome, "Camara Municipal", nomes[car], tipo, "Trabalhando", bruto, liq]
        h += '<tr class="Grid_line_even">' + "".join(f"<td><span> {c}</span></td>" for c in cel) + "</tr>"
    return h + "</tbody></table>"


class SessaoFalsa:
    def __init__(self, pagina=PAGINA, titulo="Servidores - Detalhe"):
        self.pagina, self.titulo, self.pedidos = pagina, titulo, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("login.aspx"):
            return 200, self.pagina
        assert url == "https://leideacesso.etransparencia.com.br/cajuru.camara.sp/awsgetcontentareas.aspx", url
        q = json.loads(form["LayerInfo"])[0]
        info = json.loads(q["info"])
        assert _parm(info, "susccod") == ["496"] and _parm(info, "sitccod") == ["2"]
        ano, mes = int(_parm(info, "exe")[0]), int(_parm(info, "mes")[0])
        if info["AreaType"] == "filter":
            assert _parm(info, "dshccod") == ["296"]
            corpo, titulo = _filtro_html(ano), "LAI-Onde estão lotados os servidores públicos"
        else:
            assert _parm(info, "visccod") == ["2311"] and info["AreaOrigin"].endswith("_VIS2311")
            assert _parm(info, "tpr") == ["A"]
            cargos = set(_parm(info, "car"))
            assert cargos == {"1", "35"}, cargos   # só os cargos de mandato
            corpo = _grade_html([r for r in FOLHA.get((ano, mes), []) if r[2] in cargos])
            titulo = self.titulo
        return 200, json.dumps([{"id": q["id"], "info": html.escape(corpo), "title": titulo}])


class TestEtransparencia(unittest.TestCase):
    def setUp(self):
        p = _hoje(2026, 12, 5)
        p.start()
        self.addCleanup(p.stop)

    def test_base_do_link(self):
        self.assertEqual(etransparencia.base_do_link(LINK),
                         "https://leideacesso.etransparencia.com.br/cajuru.camara.sp/")
        self.assertEqual(etransparencia.base_do_link("https://leideacesso.etransparencia.com.br/embuguacu.camara.sp"),
                         "https://leideacesso.etransparencia.com.br/embuguacu.camara.sp/")
        with self.assertRaises(SemConsulta):
            etransparencia.base_do_link("https://s2.asp.srv.br/etransparencia.pm.x.sp/servlet/portal")
        # o mesmo TDA no domínio do órgão
        self.assertEqual(etransparencia.base_do_link("http://transparencia.x.sp.gov.br/tdaportalclient.aspx?417"),
                         "http://transparencia.x.sp.gov.br/")
        self.assertEqual(etransparencia.base_do_link("https://camarax.sp.gov.br/portal/TDAPortalClient.aspx"),
                         "https://camarax.sp.gov.br/portal/")

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = etransparencia.coletar(ORGAO, 3, etransparencia.Portal(LINK, s))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "Presidente da Camara; Vereador")
        por = {(l.competencia, l.nome): l for l in linhas}
        self.assertEqual(sorted(por), [("2025-12", "Ivanete Xavier"), ("2026-09", "Ivanete Xavier"),
                                       ("2026-10", "Artur Henrique"), ("2026-10", "Ivanete Xavier")])
        artur = por[("2026-10", "Artur Henrique")]   # as férias ficam de fora
        self.assertEqual((artur.mandato, artur.cargo, artur.bruto, artur.liquido),
                         ("vereador", "Presidente da Camara", 13202.56, 7223.86))
        dupla = por[("2026-09", "Ivanete Xavier")]   # duas matrículas no mês: soma, com aviso
        self.assertEqual((dupla.bruto, dupla.liquido), (11652.24, 4193.29))
        self.assertIn("soma de 2 matrículas", dupla.situacao)
        self.assertEqual(artur.fonte, LINK)
        self.assertEqual(artur.empresa, "outra:etransparencia.com.br")
        self.assertEqual(artur.ibge, 3509403)
        # nenhum pedido manda CPF nem guarda: a grade não tem a coluna
        self.assertNotIn("cpf", json.dumps([f for _, f in s.pedidos if f]).lower())

    def test_em_janeiro_o_ano_novo_ainda_nao_esta_na_lista(self):
        # a lista de anos não depende do ano pedido; os meses de 2027 vêm vazios e a coleta segue em 2026
        s = SessaoFalsa()
        with _hoje(2027, 1, 10):
            linhas, resumo = etransparencia.coletar(ORGAO, 3, etransparencia.Portal(LINK, s))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 3))
        self.assertEqual({l.competencia for l in linhas}, {"2026-10", "2026-09", "2025-12"})

    def test_sem_codigo_do_orgao(self):
        with self.assertRaises(SemConsulta):
            etransparencia.coletar(ORGAO, 3, etransparencia.Portal(LINK, SessaoFalsa(pagina="<html></html>")))

    def test_quadro_errado(self):
        with self.assertRaises(SemConsulta):
            etransparencia.coletar(ORGAO, 3, etransparencia.Portal(LINK, SessaoFalsa(titulo="")))

    def test_ler_grade_tira_total(self):
        g = etransparencia.ler_grade(_grade_html([("1", "A", "1", "Pagamento Mensal", "1.000,50", "900,00")]))
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["Salário Bruto"], "1.000,50")

    def test_link_dash_traz_os_codigos(self):
        # a página nova (Portal/Dash.html?<site>,<órgão>,<painel>,1) já traz o código do órgão: não abre a inicial
        link = "https://leideacesso.etransparencia.com.br/cajuru.camara.sp/Portal/Dash.html?2,496,296,1"
        s = SessaoFalsa(pagina="<html></html>")
        linhas, resumo = etransparencia.coletar(dict(ORGAO, link=link), 3, etransparencia.Portal(link, s))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertFalse(any(u.endswith("login.aspx") for u, _ in s.pedidos))
        self.assertEqual(linhas[0].fonte, link)

    def test_primeira_lista_de_filtros_nao_se_repete(self):
        s = SessaoFalsa()
        etransparencia.coletar(ORGAO, 1, etransparencia.Portal(LINK, s))
        filtros = [json.loads(json.loads(f["LayerInfo"])[0]["info"]) for _, f in s.pedidos if f]
        filtros = [_parm(i, "exe")[0] for i in filtros if i["AreaType"] == "filter"]
        self.assertEqual(len(filtros), len(set(filtros)))

    def test_tempo_limite(self):
        with self.assertRaises(TimeoutError):
            etransparencia.coletar(ORGAO, 3, etransparencia.Portal(LINK, SessaoFalsa(), limite=-1))

    def test_coluna_remuneracao(self):
        # Câmaras como a de Cajuru mostram só "Remuneração" (com ponto decimal): vira o bruto, sem líquido
        r = {"Nome": "X", "Cargo": "VEREADOR", "Tipo Folha": "Pagamento Mensal", "Remuneração": "6266.00"}
        self.assertEqual(etransparencia._num(etransparencia._coluna(r, etransparencia._BRUTO)), 6266.0)
        self.assertIsNone(etransparencia._coluna(r, etransparencia._LIQUIDO))

    def test_cargo_com_prefixo_cc(self):
        # Prefeitura de Itu: "CC-PREFEITO" e "CC-VICE-PREFEITO" são cargos de mandato
        self.assertEqual(etransparencia.mandato_cargo("CC-PREFEITO"), "prefeito")
        self.assertEqual(etransparencia.mandato_cargo("CC-VICE-PREFEITO"), "vice-prefeito")
        self.assertEqual(etransparencia.mandato_cargo("CC.ASS.DE POLITICAS PUBLICAS"), None)
        self.assertEqual(etransparencia.mandato_cargo("CHEFE DE GABINETE DO PREFEITO"), None)


if __name__ == "__main__":
    unittest.main()
