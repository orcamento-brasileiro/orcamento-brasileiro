"""Testes do robô da Barco Digital, sem rede: site, menu da API da Barco e os sistemas de folha por trás dele.

    uv run -q python -m unittest tests.test_folha_municipal_barcodigital
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import barcodigital as b
from orcamento_pipeline.folha_municipal.robos import megasoft as ms

API = "https://api-teste.barcodigital.com.br/api"
HTML = '<html><script>window.__ENV__={"VITE_API":"https:\\/\\/api-teste.barcodigital.com.br\\/api\\/"}</script></html>'


def item(slug, nome, componente=None, sistema=None, base_url=None, externo=None, link="/x", base_url_adm=None):
    sg = {"nome": sistema, "base_url": base_url, "base_url_adm": base_url_adm} if sistema else None
    return {"slug": slug, "nome": nome, "link_externo": externo, "tipo": "api",
            "link": {"componente": componente, "link": link, "sistema_gestao": sg} if componente or sg else None}


TABELA = item("tabela-remuneratoria-de-cargos", "Tabela", "EstruturaDeRemuneracao", "Megasoft",
              "https://camaraalmas.megasofttransparencia.com.br")


class HttpFalso:
    """O site, o menu da Barco, um portal Megasoft, a ponte da Prodata e um portalremuneracao."""

    def __init__(self, itens: list[dict], slugs=("servidores",)):
        self.itens, self.slugs, self.urls, self.corpos = itens, slugs, [], []
        self.erros_prodata = 1  # a ponte erra na primeira vez

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        self.corpos.append(corpo)
        u = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.netloc == "www.almas.to.leg.br" and u.path == "/transparencia":
            return 200, HTML.encode()
        if url.startswith(API + b.INFO):
            if url.rsplit("/", 1)[1] in self.slugs:
                return 200, json.dumps({"id": 1, "submenu": self.itens}).encode()
            return 200, b'{"message": "Nenhum resultado encontrado para os valores especificados."}'
        if url == API + b.PRODATA:
            return self.prodata(corpo)
        if u.netloc == "cmalmas.portalremuneracao.com.br":
            if u.path == "/":
                return 200, b'<select><option value="07/2026" selected>07/2026</option>' \
                            b'<option value="06/2026">06/2026</option></select>'
            if u.path == "/data":
                regs = [{"nome": "ANA", "cpf": "111.222.333-44", "cargo_funcao": "VEREADOR", "vinculo": "ELETIVOS",
                         "tipo_folha": "Folha Mensal", "valor": "5.100,00", "liquido": "2.512,03"},
                        {"nome": "CAIO", "cargo_funcao": "PREDIDENTE DA CAMARA", "vinculo": "ELETIVOS",
                         "tipo_folha": "Folha Mensal", "valor": "6.900,00", "liquido": "1.201,09"},
                        {"nome": "ANA", "cargo_funcao": "VEREADOR", "vinculo": "ELETIVOS",
                         "tipo_folha": "13º Salário", "valor": "5.100,00", "liquido": "5.100,00"},
                        {"nome": "BIA", "cargo_funcao": "VIGILANTE", "vinculo": "EFETIVOS",
                         "tipo_folha": "Folha Mensal", "valor": "2.000,00", "liquido": "1.900,00"}]
                return 200, json.dumps({"data": regs if q["referencia"] == "07/2026" else []}).encode()
        if u.netloc == "camaraalmas." + ms.DOMINIO:
            return self.megasoft(u.path, q)
        return 404, b""

    def megasoft(self, caminho, q):
        if caminho == "/api/configuracao/carregamento-inicial":
            return 200, json.dumps({"cidade": "ALMAS - TO", "uf": "TO", "tituloDoTopo": "Câmara Municipal de Almas",
                                    "tokenPortal": "tk"}).encode()
        if caminho == "/api/combo/":
            return 200, json.dumps({"cargo": [{"label": "VEREADOR", "value": "3"},
                                              {"label": "ASSESSOR", "value": "4"}]}).encode()
        if caminho == "/api/orgaos-e-servidores/servidor/paginado":
            if (q["ano"], q["mes"]) == ("2026", "12"):
                return 200, json.dumps({"total": 1, "registros": [{"situacaoPagamento": "NÃO PAGO"}]}).encode()
            if "codigoDoCargo" not in q:
                return 200, json.dumps({"total": 9, "registros": [{"situacaoPagamento": "PAGO"}]}).encode()
            regs = [{"nome": "ANA", "cargo": "VEREADOR", "proventos": 4164.4, "totalLiquido": 2576.09,
                     "situacao": "Ativo", "situacaoPagamento": "PAGO", "matricula": 1}] if q["codigoDoCargo"] == "3" else []
            return 200, json.dumps({"total": len(regs), "registros": regs}).encode()
        return 404, b""

    def prodata(self, corpo):
        if self.erros_prodata:
            self.erros_prodata -= 1
            return 500, b'{"ok": false, "message": "Ocorreu um erro no servidor."}'
        if corpo["base_url"] != "https://almas.prodataweb.inf.br/sig":
            return 500, b'{"ok": false}'
        f = corpo["filtros"]
        if corpo["caminho"] == "/rest/cargoController/autoComplete":
            termo = f["tabela"]["descricao"]
            cargos = {"PREFEIT": [{"id_cargo": 1, "descricao": "PREFEITO MUNICIPAL"},
                                  {"id_cargo": 9, "descricao": "ASSES.ESP.DA PREFEITA"}],
                      "VICE": [{"id_cargo": 2, "descricao": "VICE PREFEITO"}]}
            return 200, json.dumps(cargos.get(termo, [])).encode()
        if corpo["caminho"] == "/rest/folhaContratoController/getDadosDoPortal":
            ano, mes = f["anoProventos"], int(f["mesProventos"])
            regs = []
            if (ano, mes) in ((2026, 11), (2026, 10)) and f["situacao"] == "A":
                base = {"ano": ano, "mes": mes, "data_deslig": None, "proventos_13": "0.00", "proventos_ferias": "0.00",
                        "proventos_rescisao": "0.00"}
                if f["cargo"] == 1:
                    regs = [{**base, "matricula": 7, "nome_servidor": "WAGNER", "cargo": "PREFEITO MUNICIPAL",
                             "proventos": "27781.04", "liquido": "20542.18"}]
                    if mes == 11:
                        regs[0]["proventos_13"] = "13890.52"
                if f["cargo"] == 2:
                    regs = [{**base, "matricula": 8, "nome_servidor": "ISRAEL", "cargo": "VICE PREFEITO",
                             "proventos": "18520.68", "liquido": "8394.87"}]
            return 200, json.dumps({"registros": regs, "total": len(regs), "pagina": corpo["pagina"],
                                    "total_paginas": 1 if regs else 0}).encode()
        return 500, b'{"ok": false}'


def orgao(link="https://www.almas.to.leg.br/transparencia/servidores/35?chave=eyJ9", tipo="camara"):
    return {"ibge": "1700301", "uf": "TO", "municipio": "Almas", "orgao": tipo, "empresa": "barco-digital",
            "link": link}


class Datas(unittest.TestCase):
    def setUp(self):
        self.antes = (ms.date, b.date, b.time.sleep)
        falsa = type("D", (date,), {"today": staticmethod(lambda: date(2026, 12, 5))})
        ms.date = b.date = falsa
        b.time.sleep = lambda s: None  # a espera entre tentativas da ponte da Prodata

    def tearDown(self):
        ms.date, b.date, b.time.sleep = self.antes


class LerMenu(Datas):
    def test_item_do_link(self):
        self.assertEqual(b.item_do_link("https://x.to.leg.br/transparencia/servidores/35?chave=abc"), "servidores")
        self.assertEqual(b.item_do_link("https://x.to.leg.br/transparencia/servidores-1"), "servidores-1")
        self.assertEqual(b.item_do_link("https://x.to.leg.br/transparencia"), "")

    def test_item_desconhecido_cai_em_servidores(self):
        http = HttpFalso([TABELA, item("servidores", "Servidores", "Servidor", "Megasoft",
                                       "https://camaraalmas.megasofttransparencia.com.br/")])
        linhas, resumo = b.coletar(orgao("https://www.almas.to.leg.br/transparencia/tabela-rermuneratoria"), 2, http)
        self.assertTrue(any(u.endswith(b.INFO + "tabela-rermuneratoria") for u in http.urls))
        self.assertEqual(resumo["consulta"], "megasoft:camaraalmas")
        self.assertEqual(len(linhas), 2)

    def test_sem_folha_no_menu(self):
        with self.assertRaises(SemConsulta):
            b.coletar(orgao(), 2, HttpFalso([TABELA]))


class Megasoft(Datas):
    def test_megasoft(self):
        http = HttpFalso([TABELA, item("servidores", "Servidores", "Servidor", "Megasoft",
                                       "https://camaraalmas.megasofttransparencia.com.br/")])
        linhas, resumo = b.coletar(orgao(), 2, http)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.bruto, x.empresa) for x in linhas],
                         [("2026-11", "ANA", "vereador", 4164.4, "barco-digital"),
                          ("2026-10", "ANA", "vereador", 4164.4, "barco-digital")])
        self.assertEqual(linhas[0].fonte, "https://www.almas.to.leg.br/transparencia/servidores")
        self.assertFalse(any("codigoDoCargo=4" in u for u in http.urls))  # o assessor nem é pedido

    def test_megasoft_de_outro_orgao(self):
        http = HttpFalso([item("servidores", "Servidores", "Servidor", "Megasoft",
                               "https://camaraalmas.megasofttransparencia.com.br")])
        with self.assertRaises(SemConsulta):  # o portal é da Câmara; o órgão pedido é a prefeitura
            b.coletar(orgao("https://www.almas.to.leg.br/transparencia/servidores", "prefeitura"), 2, http)


class ConfereMegasoft(unittest.TestCase):
    def test_casos(self):
        cam = {"uf": "TO", "municipio": "Rio Sono", "orgao": "camara"}
        rio = {"cidade": "RIO SONO - TOCONTINS", "uf": "TO", "tituloDoTopo": "CAMARA MUNICIPAL DE RIO SONO"}
        implantacao = {"cidade": "Implantacao", "uf": "TO", "tituloDoTopo": "Prefeitura de"}
        self.assertEqual(b.confere_megasoft(rio, cam, "camarariosono"), "")
        self.assertIn("implantação", b.confere_megasoft(implantacao, cam, "camarariosono"))
        self.assertIsNone(b.confere_megasoft(implantacao, cam, "camaraoutra"))
        self.assertIsNone(b.confere_megasoft(rio, {**cam, "orgao": "prefeitura"}, "riosono"))
        self.assertIsNone(b.confere_megasoft({**rio, "uf": "GO"}, cam, "camarariosono"))


class Prodata(Datas):
    def test_prodata_pela_ponte_da_barco(self):
        http = HttpFalso([item("servidores", "Servidores", "Folha", "PRODATA",
                               "https://almas.prodataweb.inf.br/sigintegracaorest",
                               link="/rest/folhaContratoController/getDadosDoPortal",
                               base_url_adm="https://almas.prodataweb.inf.br/sig")])
        linhas, resumo = b.coletar(orgao(tipo="prefeitura"), 2, http)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE PREFEITO")
        self.assertEqual(sorted((x.competencia, x.nome, x.mandato, x.bruto, x.liquido) for x in linhas), [
            ("2026-10", "ISRAEL", "vice-prefeito", 18520.68, 8394.87),
            ("2026-10", "WAGNER", "prefeito", 27781.04, 20542.18),
            ("2026-11", "ISRAEL", "vice-prefeito", 18520.68, 8394.87),
            ("2026-11", "WAGNER", "prefeito", 27781.04, None),  # com 13º, o líquido não é só do mês
        ])
        pedidos_cargo = {c["filtros"]["cargo"] for c in http.corpos if c and "cargo" in c.get("filtros", {})}
        self.assertEqual(pedidos_cargo, {1, 2})  # o assessor do prefeito não é pedido


class Externos(Datas):
    def test_portalremuneracao(self):
        http = HttpFalso([item("servidores", "Servidores", externo="https://cmalmas.portalremuneracao.com.br/")])
        linhas, resumo = b.coletar(orgao(), 12, http)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 1))
        self.assertEqual([(x.nome, x.cargo, x.mandato, x.bruto, x.liquido) for x in linhas], [
            ("ANA", "VEREADOR", "vereador", 5100.0, 2512.03),
            ("CAIO", "PREDIDENTE DA CAMARA", "vereador", 6900.0, 1201.09)])
        self.assertNotIn("111", "".join(str(v) for x in linhas for v in vars(x).values()))  # nada de CPF

    def test_7focus_sem_consulta(self):
        externo = "https://cmalmas.7focus.inf.br/cmalmas/#/portal-folha-pagamento"
        http = HttpFalso([TABELA, item("servidores", "Servidores", "SemInformacao", "Barco", externo=externo)])
        with self.assertRaisesRegex(SemConsulta, "7focus"):
            b.coletar(orgao(), 2, http)

    def test_centi_delega_ao_robo_da_centi(self):
        from orcamento_pipeline.folha_municipal.robos import centi
        externo = "https://camaraalmas.centi.com.br/servidor/remuneracao"
        linha = Linha(1, "TO", "Almas", "camara", "outra:centi.com.br", "vereador", "ANA", "VEREADOR",
                      "2026-11", 5200.0, None, "", externo, "2026-12-12")
        chamado = {}

        def falso(o, meses):
            chamado["link"] = o["link"]
            return [linha], {"consulta": externo, "ultimo_mes": "2026-11", "meses_publicados": 1,
                             "cargos": "VEREADOR"}

        original = centi.coletar
        centi.coletar = falso
        try:
            http = HttpFalso([TABELA, item("servidores", "Servidores", "SemInformacao", "Barco", externo=externo)])
            linhas, resumo = b.coletar(orgao(), 2, http)
        finally:
            centi.coletar = original
        self.assertEqual(chamado["link"], externo)
        self.assertEqual([(x.nome, x.empresa, x.mandato) for x in linhas],
                         [("ANA", "barco-digital", "vereador")])
        self.assertTrue(resumo["consulta"].startswith("centi:"))


class Fiorilli(Datas):
    def test_fiorilli_vira_barco_digital(self):
        chamado = {}

        def coletar_falso(o, meses, f):
            chamado["base"] = f.base
            return [Linha(1, "TO", "Almas", "camara", "fiorilli", "vereador", "ANA", "VEREADOR", "2026-11",
                          10000.0, 9011.93, "Folha Mensal", f.url, "2026-12-05")], {"consulta": f.url}

        antes = b.fio.coletar
        b.fio.coletar = coletar_falso
        try:
            http = HttpFalso([item("servidores", "Servidores", "Servidor", "Fiorilli",
                                   "http://amalmas.dcfiorilli.com.br:8079/transparenciacamara")])
            linhas, resumo = b.coletar(orgao(), 2, http)
        finally:
            b.fio.coletar = antes
        self.assertEqual(chamado["base"], "http://amalmas.dcfiorilli.com.br:8079/transparenciacamara/")
        self.assertEqual((linhas[0].empresa, linhas[0].fonte),
                         ("barco-digital", "https://www.almas.to.leg.br/transparencia/servidores"))
        self.assertTrue(resumo["consulta"].startswith("fiorilli:"))


if __name__ == "__main__":
    unittest.main()
