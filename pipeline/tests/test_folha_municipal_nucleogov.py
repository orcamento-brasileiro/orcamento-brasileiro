"""Testes do robô da Núcleo Gov, sem rede: respostas falsas da API do portal (Megasoft, servidores_cnt, Fiorilli).

    uv run -q python -m unittest tests.test_folha_municipal_nucleogov
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import megasoft as ms
from orcamento_pipeline.folha_municipal.robos import nucleogov as ng

ORGAO = {"ibge": "5200506", "uf": "GO", "municipio": "Aloândia", "orgao": "prefeitura",
         "link": "https://acessoainformacao.aloandia.go.gov.br/cidadao/transparencia/mgservidores?_ga=1"}


class HttpFalso:
    """Faz o papel de comum.Http: responde a POST /api com {"multi_request": true, "params": "<json>"}."""

    def __init__(self, responder, status=200):
        self.responder, self.status, self.pedidos, self.cabecalhos = responder, status, [], []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert url == "https://acessoainformacao.aloandia.go.gov.br/api", url
        assert corpo["multi_request"] is True
        self.cabecalhos.append(cabecalhos)
        pedidos = json.loads(corpo["params"])
        self.pedidos.append(pedidos)
        if self.status != 200:
            return self.status, b"<html>403 Forbidden</html>"
        return 200, json.dumps({k: self.responder(p) for k, p in pedidos.items()}).encode()


def megasoft(p):
    acao = p["acao"]
    if acao == "megasoft/cargos":
        return [{"label": "AGENTE POLITICO (PREFEITO)", "value": "1"},
                {"label": "AGENTE POLITICO I (VICE-PREFEITO)", "value": "252212"},
                {"label": "SECRETARIO DO PREFEITO", "value": "7"}, {"label": "PROFESSOR IV", "value": "9"}]
    if acao == "megasoft/servidores":
        if "ano" not in p:
            return {"total": 250, "registros": [{"nome": "X"}], "ano": "2026", "mes": "11"}
        regs = {"1": [{"nome": "RENATO", "cargo": "AGENTE POLITICO (PREFEITO)", "proventos": 20017.92,
                       "totalLiquido": 14705.37, "situacao": "Ativo", "situacaoPagamento": "PAGO",
                       "cpf": "xxx.111.222-xx", "matricula": 767}],
                "252212": [{"nome": "JOSE", "cargo": "AGENTE POLITICO I (VICE-PREFEITO)", "situacao": "Ativo",
                            "situacaoPagamento": "NÃO PAGO", "matricula": 8}]}[p["codigoDoCargo"]]
        return {"total": len(regs), "registros": regs, "ano": p["ano"], "mes": p["mes"]}
    return 0  # módulos que o portal não usa


def cnt(p):
    acao = p["acao"]
    if acao == "megasoft/cargos" or acao.startswith("sgservidores/"):
        return 0
    if acao == "servidores_frl/listar":
        return {"dados": [], "total": 0, "ultimoMes": {"ano": "2026", "mes": "11"}}
    if acao == "servidores_cnt/listar":
        if "cargo" not in p:
            return {"dados": [{"nome": "Y"}], "total": 40, "ultimoMes": {"ano": 2026, "mes": 11}}
        linhas = [
            {"matricula": "1", "nome": "CÉSAR", "cargo": "VEREADOR", "tipo_folha": "MENSAL", "situacao": "ATIVO",
             "total_proventos": "6.857,40", "total_liquido": "5.100,00", "cpf": "***"},
            {"matricula": "1", "nome": "CÉSAR", "cargo": "VEREADOR", "tipo_folha": "AUXILIO ALIMENTAÇÃO",
             "situacao": "ATIVO", "total_proventos": "1.250,00", "total_liquido": "1.250,00"},
            {"matricula": "2", "nome": "MARIA", "cargo": "VEREADOR PRESIDENTE", "tipo_folha": "MENSAL",
             "situacao": "ATIVO", "total_proventos": "9.000,00", "total_liquido": "7.000,00"},
            {"matricula": "3", "nome": "JOAO", "cargo": "ASSESSOR DE VEREADOR", "tipo_folha": "MENSAL",
             "situacao": "ATIVO", "total_proventos": "3.000,00", "total_liquido": "2.800,00"},
        ]
        achou = [x for x in linhas if p["cargo"] in x["cargo"]]
        ini, tam = (int(v) for v in p["limit"].split(","))
        return {"dados": achou[ini:ini + tam], "total": len(achou), "ultimoMes": {"ano": int(p["ano"]), "mes": int(p["mes"])}}
    raise AssertionError(acao)


def frl(p):
    acao = p["acao"]
    if acao == "megasoft/cargos" or acao.startswith("sgservidores/"):
        return 0
    if acao == "servidores_cnt/listar":
        return {"dados": [], "total": 0, "ultimoMes": {"ano": 2026, "mes": 11}}
    if acao == "servidores_frl/listarCargos":
        return [{"id": "PREFEITO MUNICIPAL", "valor": "PREFEITO MUNICIPAL"}, {"id": "MOTORISTA", "valor": "MOTORISTA"}]
    if acao == "servidores_frl/listar":
        if "cargo" not in p:
            return {"dados": [{}], "total": 300, "ultimoMes": {"ano": "2026", "mes": "01"}}
        dados = [{"nome": "EDSON", "cargo": "PREFEITO MUNICIPAL", "tipo_folha": "Folha Mensal",
                  "total_proventos": "31.681,47", "total_liquido": "23.271,44", "vinculo": "05 - SUBSIDIO PREFEITO"}]
        if p["mes"] == "12":
            dados.append({**dados[0], "tipo_folha": "13º Salário", "total_proventos": "31.681,47"})
        return {"dados": dados, "total": len(dados), "ultimoMes": {"ano": p["ano"], "mes": p["mes"]}}
    raise AssertionError(acao)


def sg(p):
    """O módulo sgservidores (Anápolis): cargos com id exato; valores em proventos/liquido, a folha em tipo."""
    acao = p["acao"]
    if acao in ("megasoft/cargos", "servidores_cnt/listar", "servidores_frl/listar"):
        return 0 if acao == "megasoft/cargos" else {"dados": [], "total": 0}
    if acao == "sgservidores/cargos":
        return [{"id": "Prefeito", "valor": "Prefeito"}, {"id": "Vice-Prefeito", "valor": "Vice-Prefeito"},
                {"id": "Chefe de Gabinete do Prefeito", "valor": "Chefe de Gabinete do Prefeito"},
                {"id": "43 - PREFEITO MUNICIPAL", "valor": "43 - PREFEITO MUNICIPAL"}]
    if acao == "sgservidores/listar":
        if "cargo" not in p:
            return {"total": 7991, "ultimoMes": {"ano": 2026, "mes": 11}}
        dados = {"Prefeito": [{"matricula": "1", "nome": "MARCIO", "cargo": "Prefeito", "tipo": "Folha Normal",
                               "proventos": "33006.39", "liquido": "24122.01", "cpf": "***"},
                              {"matricula": "1", "nome": "MARCIO", "cargo": "Prefeito", "tipo": "13º Salário",
                               "proventos": "33006.39", "liquido": "30000.00"}],
                 "Vice-Prefeito": [{"matricula": "2", "nome": "WALTER", "cargo": "Vice-Prefeito",
                                    "tipo": "Folha Normal", "proventos": "24754.79", "liquido": "13257.86"}]}
        d = dados.get(p["cargo"], [])
        return {"dados": d, "total": str(len(d)), "ultimoMes": {"ano": 2026, "mes": 11}}
    raise AssertionError(acao)


class SemRede:
    def chamar(self, url, corpo=None, cabecalhos=None):
        raise AssertionError(f"o teste tentou sair para a rede: {url}")


class MegaFalso:
    """O portal da Megasoft: só aloandia.megasofttransparencia.com.br existe (é a prefeitura), o resto dá 404."""

    def __init__(self, token="t1"):
        self.token, self.urls, self.cabecalhos = token, [], []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert corpo is None
        self.urls.append(url)
        self.cabecalhos.append(cabecalhos)
        u = urlsplit(url)
        if u.netloc != "aloandia.megasofttransparencia.com.br":
            return 404, b"nao encontrado"
        if u.path == "/api/configuracao/carregamento-inicial":
            return 200, json.dumps({"cidade": "Aloândia", "uf": "GO", "tituloDoTopo": "Prefeitura de",
                                    "tokenPortal": self.token}).encode()
        if (cabecalhos or {}).get("Authorization") != "Bearer t1":
            return 500, b'{"message": "Obrigatorio o uso de token de autenticacao"}'
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/combo/":
            return 200, json.dumps({"cargo": megasoft({"acao": "megasoft/cargos"})}).encode()
        if u.path == "/api/orgaos-e-servidores/servidor/paginado":
            assert "ano" in q and "mes" in q
            if (q["ano"], q["mes"]) == ("2026", "12"):  # o mês corrente ainda não foi pago
                return 200, json.dumps({"total": 1, "registros": [{"situacaoPagamento": "NÃO PAGO"}]}).encode()
            if "codigoDoCargo" not in q:
                return 200, json.dumps({"total": 9, "registros": [{"situacaoPagamento": "PAGO"}]}).encode()
            return 200, json.dumps(megasoft({"acao": "megasoft/servidores", **q})).encode()
        return 404, b""


def roda(responder, meses=2, status=200, mega=None, orgao=ORGAO):
    http = HttpFalso(responder, status)
    return ng.coletar(orgao, meses, ng.NucleoGov(ng.base_do_link(ORGAO["link"]), http), mega or SemRede()), http


class Eleito(unittest.TestCase):
    def test_agente_politico(self):
        self.assertEqual(ng.eleito("AGENTE POLITICO (PREFEITO)"), "prefeito")
        self.assertEqual(ng.eleito("AGENTE POLITICO I (VICE-PREFEITO)"), "vice-prefeito")
        self.assertEqual(ng.eleito("VEREADOR PRESIDENTE"), "vereador")
        self.assertIsNone(ng.eleito("ASSESSOR (A) ESPECIAL DA PRESIDENCIA"))
        self.assertIsNone(ng.eleito("AGENTE POLITICO"))


class Megasoft(unittest.TestCase):
    def test_coleta(self):
        (linhas, resumo), http = roda(megasoft)
        self.assertEqual(resumo["consulta"], "megasoft")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual({x.competencia for x in linhas}, {"2026-11", "2026-10"})
        self.assertEqual({x.mandato for x in linhas}, {"prefeito"})  # o vice "NÃO PAGO" fica de fora
        p = linhas[0]
        self.assertEqual((p.nome, p.bruto, p.liquido, p.empresa), ("RENATO", 20017.92, 14705.37, "nucleogov"))
        self.assertEqual(p.fonte, "https://acessoainformacao.aloandia.go.gov.br/cidadao/transparencia/mgservidores")
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_so_pede_cargos_de_mandato(self):
        _, http = roda(megasoft, meses=1)
        cargos = {p["codigoDoCargo"] for ps in http.pedidos for p in ps.values() if "codigoDoCargo" in p}
        self.assertEqual(cargos, {"1", "252212"})


class ServidoresCnt(unittest.TestCase):
    def test_folha_mensal_e_sem_assessor(self):
        (linhas, resumo), _ = roda(cnt, meses=1, orgao={**ORGAO, "orgao": "camara"})  # folha de vereadores
        self.assertEqual(resumo["consulta"], "servidores_cnt")
        self.assertEqual(sorted((x.nome, x.bruto) for x in linhas), [("CÉSAR", 6857.4), ("MARIA", 9000.0)])
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertTrue(linhas[0].fonte.endswith("/servidores_cnt"))

    def test_fiorilli_parado_nao_atrapalha(self):
        # Tangará da Serra/MT (14/12/2026): o servidores_frl/listar fica parado até o tempo esgotar.
        def parado(p):
            if p["acao"] == "servidores_frl/listar":
                raise ConnectionError("The read operation timed out")
            return cnt(p)
        (linhas, resumo), http = roda(parado, meses=1, orgao={**ORGAO, "orgao": "camara"})
        self.assertEqual(resumo["consulta"], "servidores_cnt")
        self.assertEqual(len(linhas), 2)

    def test_paginacao(self):
        velho = ng.PAGINA
        ng.PAGINA = 1
        try:
            (linhas, _), _ = roda(cnt, meses=1, orgao={**ORGAO, "orgao": "camara"})
        finally:
            ng.PAGINA = velho
        self.assertEqual(len(linhas), 2)


class Fiorilli(unittest.TestCase):
    def test_dezembro_so_folha_mensal(self):
        (linhas, resumo), http = roda(frl, meses=2)
        self.assertEqual(resumo["ultimo_mes"], "2026-01")
        self.assertEqual([(x.competencia, x.bruto) for x in linhas], [("2026-01", 31681.47), ("2025-12", 31681.47)])
        termos = {p.get("cargo") for ps in http.pedidos for p in ps.values() if p["acao"] == "servidores_frl/listar"}
        self.assertEqual(termos, {None, "PREFEITO MUNICIPAL", *ng.BUSCA_CARGOS})

    def test_cargo_com_espaco_no_fim_acha_o_prefeito(self):
        """Senador Canedo: a lista traz "PREFEITO " e "Vice Prefeito "; a folha diz "Prefeito" (busca por trecho)."""
        folha = [{"matricula": "1", "nome": "FERNANDO", "cargo": "Prefeito", "tipo_folha": "Folha Mensal",
                  "total_proventos": "29.192,80", "total_liquido": "14.623,37", "vinculo": "29 - SENAPREV"},
                 {"matricula": "2", "nome": "VICE", "cargo": "Vice Prefeito ", "tipo_folha": "Folha Mensal",
                  "total_proventos": "20.852,00", "total_liquido": "15.000,00"},
                 {"matricula": "3", "nome": "CHEFE", "cargo": "Chefe de Gabinete do Prefeito",
                  "tipo_folha": "Folha Mensal", "total_proventos": "9.000,00", "total_liquido": "7.000,00"}]

        def canedo(p):
            acao = p["acao"]
            if acao == "servidores_frl/listarCargos":
                return [{"id": "PREFEITO ", "valor": "PREFEITO "}, {"id": "Vice Prefeito ", "valor": "Vice Prefeito "},
                        {"id": "PREFEITO MUNICIPAL", "valor": "PREFEITO MUNICIPAL"},
                        {"id": "VICE-PREFEITO", "valor": "VICE-PREFEITO"}]
            if acao == "servidores_frl/listar" and "cargo" in p:
                d = [x for x in folha if p["cargo"].lower() in x["cargo"].lower()]
                return {"dados": d, "total": len(d), "ultimoMes": {"ano": p["ano"], "mes": p["mes"]}}
            if acao == "servidores_frl/listar":
                return {"dados": [{}], "total": 300, "ultimoMes": {"ano": "2026", "mes": "11"}}
            return frl(p)

        (linhas, _), http = roda(canedo, meses=1)
        self.assertEqual(sorted((x.mandato, x.nome, x.bruto) for x in linhas),
                         [("prefeito", "FERNANDO", 29192.8), ("vice-prefeito", "VICE", 20852.0)])
        termos = {p.get("cargo") for ps in http.pedidos for p in ps.values() if p["acao"] == "servidores_frl/listar"}
        self.assertEqual(termos, {None, "PREFEITO", "Vice Prefeito", "PREFEITO MUNICIPAL", "VICE-PREFEITO", *ng.BUSCA_CARGOS})


    def test_lista_de_cargos_sem_vereador(self):
        """Câmara de Santa Helena de Goiás: listarCargos não traz VEREADOR, mas a folha traz."""
        def shego(p):
            acao = p["acao"]
            if acao == "servidores_frl/listarCargos":
                return [{"id": "ASSESSOR PARLAMENTAR", "valor": "ASSESSOR PARLAMENTAR"}]
            if acao == "servidores_frl/listar" and "cargo" in p:
                folha = [{"matricula": "9", "nome": "ANA", "cargo": "VEREADOR", "tipo_folha": "Folha Mensal",
                          "total_proventos": "8.000,00", "total_liquido": "6.500,00"},
                         {"matricula": "8", "nome": "BIA", "cargo": "ASSESSOR PARLAMENTAR",
                          "tipo_folha": "Folha Mensal", "total_proventos": "3.000,00", "total_liquido": "2.500,00"}]
                d = [x for x in folha if p["cargo"].lower() in x["cargo"].lower()]
                return {"dados": d, "total": len(d), "ultimoMes": {"ano": p["ano"], "mes": p["mes"]}}
            return frl(p)

        (linhas, _), _ = roda(shego, meses=1, orgao={**ORGAO, "orgao": "camara"})
        self.assertEqual([(x.mandato, x.nome, x.bruto) for x in linhas], [("vereador", "ANA", 8000.0)])


class SgServidores(unittest.TestCase):
    def test_prefeito_e_vice_so_folha_normal(self):
        (linhas, resumo), http = roda(sg, meses=1)
        self.assertEqual(resumo["consulta"], "sgservidores")
        self.assertEqual(sorted((x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("prefeito", "MARCIO", 33006.39, 24122.01), ("vice-prefeito", "WALTER", 24754.79, 13257.86)])
        termos = {p.get("cargo") for ps in http.pedidos for p in ps.values() if p["acao"] == "sgservidores/listar"}
        self.assertEqual(termos, {None, "Prefeito", "Vice-Prefeito", "43 - PREFEITO MUNICIPAL"})
        self.assertTrue(all(x.fonte.endswith("/cidadao/transparencia/sgservidores") for x in linhas))


class MegasoftDireto(unittest.TestCase):
    def setUp(self):
        self.hoje = ms.date
        ms.date = type("D", (date,), {"today": staticmethod(lambda: date(2026, 12, 4))})

    def tearDown(self):
        ms.date = self.hoje

    def test_recusa_da_nucleogov_vai_para_a_megasoft(self):
        mega = MegaFalso()
        (linhas, resumo), _ = roda(megasoft, meses=2, status=403, mega=mega)
        self.assertEqual(resumo["consulta"], "megasoft-direto")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")  # dezembro ainda "NÃO PAGO"
        self.assertEqual([(x.competencia, x.nome, x.bruto) for x in linhas],
                         [("2026-11", "RENATO", 20017.92), ("2026-10", "RENATO", 20017.92)])
        self.assertEqual(linhas[0].fonte, "https://aloandia.megasofttransparencia.com.br/orgaos-e-servidores/servidor")
        self.assertTrue(all(c is None or "User-Agent" not in c for c in mega.cabecalhos))
        cargos = {parse_qs(urlsplit(u).query).get("codigoDoCargo", [None])[0] for u in mega.urls} - {None}
        self.assertEqual(cargos, {"1", "252212"})

    def test_confere_o_orgao_pela_configuracao(self):
        outro = {**ORGAO, "uf": "TO"}  # mesma cidade em outra UF: não é este portal
        self.assertIsNone(ng.achar_megasoft(outro, MegaFalso()))

    def test_cidade_com_uf_e_portal_sem_api(self):
        class Varios(MegaFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                host = urlsplit(url).netloc.split(".")[0]
                if host == "adelandia":
                    return 200, json.dumps({"cidade": "ADELÂNDIA - GO", "uf": "GO",
                                            "tituloDoTopo": "Prefeitura de Adelandia", "tokenPortal": "t1"}).encode()
                if host == "camaraadelandia":
                    return 200, b"<html>pagina inicial</html>"  # redirecionou para a home
                return 404, b""
        self.assertEqual(ng.achar_megasoft({**ORGAO, "municipio": "Adelândia"}, Varios()).base,
                         "https://adelandia.megasofttransparencia.com.br")
        self.assertIsNone(ng.achar_megasoft({**ORGAO, "municipio": "Adelândia", "orgao": "camara"}, Varios()))

    def test_token_vencido_pega_outro(self):
        mega = MegaFalso(token="velho")
        m = ng.MegasoftDireto("aloandia", mega)
        m.config()
        mega.token = "t1"
        self.assertEqual(len(m.um("megasoft/cargos")), 4)


class Falhas(unittest.TestCase):
    def test_sem_folha_na_api(self):
        vazio = lambda p: 0 if p["acao"] == "megasoft/cargos" else {"dados": [], "total": 0, "ultimoMes": {}}
        with self.assertRaises(SemConsulta):
            roda(vazio)

    def test_bloqueio_sem_megasoft_vira_sem_consulta(self):
        camara = {**ORGAO, "orgao": "camara"}  # no MegaFalso só existe a prefeitura
        with self.assertRaisesRegex(SemConsulta, "403 por user-agent"):
            ng.coletar(camara, 1, ng.NucleoGov(ng.base_do_link(ORGAO["link"]), HttpFalso(megasoft, 403)), MegaFalso())

    def test_link_do_site_e_nao_do_portal(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            roda(megasoft, status=404)

    def test_usa_o_ua_do_comum(self):
        _, http = roda(megasoft, meses=1)
        self.assertTrue(all(c is None or "User-Agent" not in c for c in http.cabecalhos))

    def test_link_sem_endereco(self):
        with self.assertRaises(SemConsulta):
            ng.base_do_link("")


if __name__ == "__main__":
    unittest.main()
