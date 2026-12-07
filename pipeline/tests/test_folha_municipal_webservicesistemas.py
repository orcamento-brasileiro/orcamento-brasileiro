"""Testes do robô da Web Service Sistemas, sem rede: o menu da API do site, o portal Adianti e a volta ao SCPI.

    uv run -q python -m unittest tests.test_folha_municipal_webservicesistemas
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock
from urllib.parse import quote

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import webservicesistemas as w

CAMARA = {"ibge": "2112274", "uf": "MA", "municipio": "Tufilândia", "orgao": "camara",
          "empresa": "outra:webservicesistemas.com.br", "link": "https://cmtufilandia.ma.gov.br/transparencia",
          "site": "https://cmtufilandia.ma.gov.br/"}
PREFEITURA = {**CAMARA, "ibge": "2104677", "municipio": "Governador Nunes Freire", "orgao": "prefeitura",
              "link": "https://governadornunesfreire.ma.gov.br/transparencia"}
T = "https://transparencia.cmtufilandia.ma.gov.br"
FOLHA = T + "/index.php?class=folhaPagamentoList"
ENGINE = T + "/engine.php?class=folhaPagamentoList"
FORM = '<select name="meses"><option value="10">OUTUBRO</option></select><select name="anos">' \
       '<option value="2025">2025</option><option value="2026" selected="1">2026</option></select>'


def tr(i, nome, cargo, comp, bruto, liq):
    return (f'<tr id="row_{i}"><td class="tdatagrid_cell"><b> {nome} </b></td><td class="tdatagrid_cell"><div>'
            f'<b>Competência: </b> {comp}<br><b>Data Admissão: </b>01/01/2025<br><b>Carga Horária: </b>20 h<br>'
            f'<b>Cargo: </b>{cargo}<br><b>Local de Trabalho: </b>CAMARA MUNICIPAL</div></td>'
            f'<td align="right">R$ {bruto}</td><td align="right">R$ 1,00</td><td align="right">R$ {liq}</td></tr>')


def api(site, folha_url, outros=()):
    lt = "https://transparencia." + site
    itens = [{"description": "Folha De Pagamento", "url": folha_url}] + [{"description": "X", "url": u} for u in outros]
    return {f"https://{site}/api/prefeitura": json.dumps([{"nome": "Órgão", "link_transparencia": lt}]),
            f"https://{site}/api/transparencia?link_transparencia={quote(lt, safe='')}":
                json.dumps({"data": {"1": {"nome": "RECURSOS HUMANOS", "items": itens}}})}


class Sessao:
    def __init__(self, paginas: dict, post=None):
        self.paginas, self.post, self.pedidos = paginas, post, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        return 200, "", self.texto(url, form).encode()

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if form is not None:
            return self.post(url, form)
        v = self.paginas.get(url)
        if v is None:
            raise ConnectionError(f"{url}: 404")
        return v(url) if callable(v) else v


class TestLeitura(unittest.TestCase):
    def test_linhas_adianti(self):
        r = w.linhas_adianti(tr(1, "ANTONIO GILDAN", "VEREADOR", "10/2026", "5.000,00", "4.498,50"))
        self.assertEqual(r, [{"nome": "ANTONIO GILDAN", "cargo": "VEREADOR", "competencia": (2026, 10),
                              "bruto": "R$ 5.000,00", "liquido": "R$ 4.498,50"}])

    def test_uma_por_mes_fica_com_o_bruto_de_costume(self):
        def x(comp, bruto):
            return Linha(ibge=1, uf="MA", municipio="B", orgao="camara", empresa="w", mandato="vereador",
                         nome="ALEX", cargo="VEREADOR", competencia=comp, bruto=bruto, liquido=1.0, situacao="",
                         fonte="", coletado_em="")
        out = w.uma_por_mes([x("2026-10", 12800.0), x("2026-11", 12800.0), x("2026-11", 10666.67),
                             x("2026-09", 12800.0)])
        self.assertEqual(sorted((y.competencia, y.bruto) for y in out),
                         [("2026-09", 12800.0), ("2026-10", 12800.0), ("2026-11", 12800.0)])
        # sem outro mês para comparar: o maior bruto
        self.assertEqual([y.bruto for y in w.uma_por_mes([x("2026-11", 100.0), x("2026-11", 300.0)])], [300.0])

    def test_scpi(self):
        self.assertEqual(w.scpi("http://dc.cmsantaines.ma.gov.br:8080/transparencia/Default.aspx?A=1"),
                         "http://dc.cmsantaines.ma.gov.br:8080/transparencia/")
        self.assertIsNone(w.scpi("https://transparencia.x.ma.gov.br/index.php?class=folhaPagamentoList"))


class TestColetar(unittest.TestCase):
    def test_camara_mes_inteiro_paginado(self):
        pagina1 = "".join(tr(i, f"ASSESSOR {i}", "ASSESSOR", "10/2026", "1.621,00", "1.499,43") for i in range(9))
        pagina1 += tr(9, "ANTONIO GILDAN", "VEREADOR", "10/2026", "5.000,00", "4.498,50")
        pagina2 = tr(10, "TANIA AIRES", "VEREADOR (A)", "10/2026", "5.000,00", "2.748,50")
        paginas = api("cmtufilandia.ma.gov.br", FOLHA) | {
            ENGINE: FORM,
            ENGINE + "&method=onReload&offset=10&limit=10&direction=asc&page=2&first_page=1&order=nome": pagina2}

        def post(url, form):
            self.assertEqual(url, ENGINE + "&method=onSearch")
            return pagina1 if (form["meses"], form["anos"], form["nome"]) == ("10", "2026", "") else ""

        out, resumo = w.coletar(CAMARA, 1, Sessao(paginas, post), hoje=date(2026, 12, 6))
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido, x.empresa) for x in out],
                         [("2026-10", "ANTONIO GILDAN", "VEREADOR", 5000.0, 4498.5, "webservicesistemas"),
                          ("2026-10", "TANIA AIRES", "VEREADOR (A)", 5000.0, 2748.5, "webservicesistemas")])
        self.assertEqual(resumo["consulta"], FOLHA)

    def test_prefeitura_pelos_eleitos(self):
        paginas = api("governadornunesfreire.ma.gov.br",
                      "https://transparencia.governadornunesfreire.ma.gov.br/index.php?class=folhaPagamentoList")
        paginas["https://transparencia.governadornunesfreire.ma.gov.br/engine.php?class=folhaPagamentoList"] = FORM
        buscas = []

        def post(url, form):
            buscas.append(form["nome"])
            if (form["meses"], form["anos"]) != ("9", "2026"):
                return ""
            if form["nome"] == "":
                return tr(1, "FULANO", "VIGIA", "09/2026", "1.500,00", "1.400,00")
            if form["nome"] == "LUIS FERNANDO DE CASTRO BRAGA":
                return tr(2, "LUIS FERNANDO DE CASTRO BRAGA", "PREFEITO(A)", "09/2026", "15.000,00", "11.067,38")
            return tr(3, form["nome"], "SECRETÁRIO(A) MUNICIPAL", "09/2026", "8.000,00", "6.000,00")

        eleitos = [("PREFEITO", "LUIS FERNANDO DE CASTRO BRAGA"), ("VICE-PREFEITO", "HENRIQUE KAIAN"),
                   ("VEREADOR", "OUTRO")]
        with mock.patch.object(w, "eleitos_2024", return_value=eleitos):
            out, resumo = w.coletar_adianti(PREFEITURA, 1, Sessao(paginas, post),
                                            "https://transparencia.governadornunesfreire.ma.gov.br/index.php?"
                                            "class=folhaPagamentoList", hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in out],
                         [("LUIS FERNANDO DE CASTRO BRAGA", "prefeito", 15000.0, 11067.38)])
        self.assertNotIn("OUTRO", buscas)
        self.assertEqual(resumo["ultimo_mes"], "2026-09")

    def test_mes_publicado_sem_os_eleitos_conta_como_publicado(self):
        paginas = {T + "/engine.php?class=folhaPagamentoList": FORM}

        def post(url, form):
            if form["nome"] == "" and (form["meses"], form["anos"]) in (("10", "2026"), ("9", "2026")):
                return tr(1, "FULANO", "VIGIA", f"{form['meses']}/2026", "1,00", "1,00")
            return ""

        with mock.patch.object(w, "eleitos_2024", return_value=[("PREFEITO", "ZE")]):
            out, resumo = w.coletar_adianti(PREFEITURA, 2, Sessao(paginas, post), FOLHA, hoje=date(2026, 12, 6))
        self.assertEqual(out, [])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))

    def test_adianti_vazio_tenta_o_scpi_dos_outros_itens(self):
        paginas = api("cmtufilandia.ma.gov.br", FOLHA, ["http://dcscpi.adtrcloud.com.br:8038/Transparencia/x.aspx"])
        paginas[ENGINE] = FORM.replace("2025", "2023").replace("2026", "2024")
        chamado = {}

        def scpi(orgao, meses):
            chamado.update(orgao)
            return [], {"consulta": "scpi", "ultimo_mes": "2026-10", "meses_publicados": 1}

        out, resumo = w.coletar(CAMARA, 12, Sessao(paginas, lambda u, f: ""), {"scpi": scpi}, hoje=date(2026, 12, 6))
        self.assertEqual(chamado["link"],
                         "http://dcscpi.adtrcloud.com.br:8038/Transparencia/Default.aspx?AcessoIndividual=LnkServidores")
        self.assertTrue(resumo["consulta"].startswith("SCPI (Fiorilli)"))

    def test_item_de_folha_com_outro_nome(self):
        # Câmara de Vitorino Freire: o item se chama "Relação Nominal Dos Servidores"; vale pelo endereço
        paginas = api("cmtufilandia.ma.gov.br", FOLHA)
        chave = next(k for k in paginas if "/api/transparencia" in k)
        paginas[chave] = paginas[chave].replace("Folha De Pagamento", "Relação Nominal Dos Servidores")
        paginas[ENGINE] = FORM
        pagina = tr(1, "TANIA AIRES", "VEREADOR (A)", "10/2026", "5.000,00", "2.748,50")
        out, _ = w.coletar(CAMARA, 1, Sessao(paginas, lambda u, f: pagina if f["meses"] == "10" else ""),
                           hoje=date(2026, 12, 6))
        self.assertEqual([(x.competencia, x.nome) for x in out], [("2026-10", "TANIA AIRES")])

    def test_adianti_vazio_sem_scpi(self):
        paginas = api("cmtufilandia.ma.gov.br", FOLHA)
        paginas[ENGINE] = FORM.replace("2025", "2023").replace("2026", "2024")
        with self.assertRaisesRegex(SemConsulta, "o último ano do portal é 2024"):
            w.coletar(CAMARA, 12, Sessao(paginas, lambda u, f: ""), hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
