"""Testes do robô da Megasoft, sem rede: portais falsos (configuração, cargos e folha) e sites de cidade que os citam.

    uv run -q python -m unittest tests.test_folha_municipal_megasoft
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import megasoft as ms

PORTAIS = {  # sub -> configuração
    "camarafeijo": {"cidade": "Feijó", "uf": "AC", "tituloDoTopo": "Câmara de"},
    "camaraalmas": {"cidade": "ALMAS - TO", "uf": "TO", "tituloDoTopo": "Câmara Municipal de Almas"},
    "ivolandia": {"cidade": "Ivolândia", "uf": "GO", "tituloDoTopo": "Prefeitura de"},
}
CARGOS = [{"label": "VEREADOR", "value": "3"}, {"label": "VEREADOR PRESIDENTE", "value": "2"},
          {"label": "ASSESSOR (A) ESPECIAL DA PRESIDENCIA", "value": "4"}, {"label": "PREFEITO MUNICIPAL", "value": "30"}]
FOLHA = {
    "3": [{"nome": "ANA", "cargo": "VEREADOR", "proventos": 9731.31, "totalLiquido": 7247.58, "situacao": "Ativo",
           "situacaoPagamento": "PAGO", "matricula": 1, "cpf": "xxx.111.222-xx"},
          {"nome": "BIA", "cargo": "VEREADOR", "situacao": "Ativo", "situacaoPagamento": "NÃO PAGO", "matricula": 2}],
    "2": [{"nome": "CAIO", "cargo": "VEREADOR PRESIDENTE", "proventos": 9731.31, "totalLiquido": 4049.73,
           "situacao": "Ativo", "situacaoPagamento": "PAGO", "matricula": 3}],
}


class HttpFalso:
    def __init__(self, paginas=None):
        self.paginas, self.urls, self.cabecalhos = paginas or {}, [], []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        self.cabecalhos.append(cabecalhos)
        u = urlsplit(url)
        if url in self.paginas:  # o site da cidade
            return 200, self.paginas[url].encode()
        sub = u.netloc.removesuffix("." + ms.DOMINIO)
        if not u.netloc.endswith(ms.DOMINIO) or sub not in PORTAIS:
            return 404, b"nao encontrado"
        if u.path == "/api/configuracao/carregamento-inicial":
            return 200, json.dumps({**PORTAIS[sub], "tokenPortal": "tk"}).encode()
        if (cabecalhos or {}).get("Authorization") != "Bearer tk":
            return 500, b'{"message": "Obrigatorio o uso de token de autenticacao"}'
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/combo/":
            return 200, json.dumps({"cargo": CARGOS}).encode()
        if u.path == "/api/orgaos-e-servidores/servidor/paginado":
            if (q["ano"], q["mes"]) == ("2026", "12"):
                return 200, json.dumps({"total": 1, "registros": [{"situacaoPagamento": "NÃO PAGO"}]}).encode()
            if "codigoDoCargo" not in q:
                return 200, json.dumps({"total": 9, "registros": [{"situacaoPagamento": "PAGO"}]}).encode()
            regs = FOLHA.get(q["codigoDoCargo"], [])
            return 200, json.dumps({"total": len(regs), "registros": regs}).encode()
        return 404, b""


def orgao(municipio, uf, tipo, link):
    return {"ibge": "1", "uf": uf, "municipio": municipio, "orgao": tipo, "link": link}


class Megasoft(unittest.TestCase):
    def setUp(self):
        self.hoje = ms.date
        ms.date = type("D", (date,), {"today": staticmethod(lambda: date(2026, 12, 4))})

    def tearDown(self):
        ms.date = self.hoje

    def test_link_direto(self):
        http = HttpFalso()
        o = orgao("Feijó", "AC", "camara", "https://camarafeijo.megasofttransparencia.com.br/orgaos-e-servidores/x?ano=1")
        linhas, resumo = ms.coletar(o, 2, http)
        self.assertEqual(resumo["consulta"], "camarafeijo")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")  # dezembro ainda "NÃO PAGO"
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto) for x in linhas),
                         [("2026-10", "ANA", 9731.31), ("2026-10", "CAIO", 9731.31),
                          ("2026-11", "ANA", 9731.31), ("2026-11", "CAIO", 9731.31)])
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertEqual(linhas[0].empresa, "megasoft")
        self.assertEqual(linhas[0].fonte, "https://camarafeijo.megasofttransparencia.com.br/orgaos-e-servidores/servidor")
        pedidos = {parse_qs(urlsplit(u).query).get("codigoDoCargo", [None])[0] for u in http.urls} - {None}
        self.assertEqual(pedidos, {"3", "2", "30"})  # nunca o assessor
        self.assertTrue(all(c is None or "User-Agent" not in c for c in http.cabecalhos))  # o UA do comum

    def test_ultimo_pago_ha_meses_e_no_meio_da_lista(self):
        # Câmara de Águas Lindas de Goiás: de 08 a 12/2026 tudo "NÃO PAGO"; em 07/2026 o "PAGO" vem no 7º registro
        class Http(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
                if "codigoDoCargo" not in q and "ano" in q:
                    self.urls.append(url)
                    regs = [{"situacaoPagamento": "NÃO PAGO"}] * 6
                    if (q["ano"], q["mes"]) == ("2026", "07"):
                        regs.append({"situacaoPagamento": "PAGO"})
                    return 200, json.dumps({"total": 40, "registros": regs[:int(q["tamanhoDaPagina"])]}).encode()
                return super().chamar(url, corpo, cabecalhos)

        m = ms.Megasoft("camarafeijo", Http())
        self.assertEqual(m.ultimo_megasoft(), (2026, 7))

    def test_site_da_cidade_cita_o_portal(self):
        site = "https://almas.to.leg.br/transparencia/recursos-humanos/relacao"
        http = HttpFalso({site: '<a href="https://camaraalmas.megasofttransparencia.com.br/orgaos-e-servidores/'
                                'servidor?ano=2024">folha</a>'})
        linhas, resumo = ms.coletar(orgao("Almas", "TO", "camara", site), 1, http)
        self.assertEqual(resumo["consulta"], "camaraalmas")
        self.assertEqual(len(linhas), 2)

    def test_link_de_outro_orgao(self):
        o = orgao("Ivolândia", "GO", "camara", "https://ivolandia.megasofttransparencia.com.br/")
        with self.assertRaisesRegex(SemConsulta, "outro órgão"):
            ms.coletar(o, 1, HttpFalso())

    def test_sem_portal(self):
        with self.assertRaisesRegex(SemConsulta, "nenhum portal"):
            ms.coletar(orgao("Peixe", "TO", "camara", "https://www.peixe.to.leg.br/transparencia"), 1, HttpFalso())

    def test_confere_cidade_com_estado_e_titulo_vago(self):
        cam = orgao("Natividade", "TO", "camara", "")
        self.assertTrue(ms.confere({"cidade": "NATIVIDADE DO TOCANTINS", "uf": "TO", "tituloDoTopo": "PODER LEGISLATIVO"}, cam))
        self.assertTrue(ms.confere({"cidade": "DARCINÓPOLIS/TO", "uf": "TO", "tituloDoTopo": "CÂMARA MUNICIPAL"},
                                   orgao("Darcinópolis", "TO", "camara", "")))
        self.assertTrue(ms.confere({"cidade": "Combinado Tocantins", "uf": "TO", "tituloDoTopo": "Câmara Municipal de"},
                                   orgao("Combinado", "TO", "camara", "")))
        abadia = {"cidade": "Abadia De Goiás", "uf": "GO", "tituloDoTopo": "Municipal"}
        self.assertTrue(ms.confere(abadia, orgao("Abadia de Goiás", "GO", "camara", ""), "camaraabadiadegoias"))
        self.assertFalse(ms.confere(abadia, orgao("Abadia de Goiás", "GO", "camara", ""), "abadiadegoias"))
        self.assertFalse(ms.confere({"cidade": "MUNICIPIO DE IVOLÂNDIA", "uf": "GO", "tituloDoTopo": "MUNICIPIO DE"},
                                    orgao("Ivolândia", "GO", "camara", ""), "ivolandia"))
        self.assertFalse(ms.confere({"cidade": "Implantacao", "uf": "TO", "tituloDoTopo": "Prefeitura de"},
                                    orgao("Adelândia", "GO", "camara", ""), "camaraadelandia"))

    def test_confere_portal_do_municipio_inteiro(self):
        # Marianópolis do Tocantins: um portal "Município de", com a cidade sem o "do Tocantins"; a Câmara entra
        # pelo filtro codigoDoOrgao do link, que o portal do Tocantins (/atividades/28) aponta
        cfg = {"cidade": "Marianópolis", "uf": "TO", "tituloDoTopo": "Município de"}
        link = "https://marianopolisdotocantins.megasofttransparencia.com.br/orgaos-e-servidores/servidor"
        self.assertTrue(ms.confere(cfg, orgao("Marianópolis do Tocantins", "TO", "prefeitura", link)))
        self.assertTrue(ms.confere(cfg, orgao("Marianópolis do Tocantins", "TO", "camara", link + "?codigoDoOrgao=1")))
        self.assertFalse(ms.confere(cfg, orgao("Marianópolis do Tocantins", "TO", "camara", link)))
        self.assertFalse(ms.confere(cfg, orgao("Marianópolis", "GO", "prefeitura", link)))

    def test_portal_com_configuracao_de_modelo_vale_o_endereco(self):
        cfg = {"cidade": "Implantacao", "uf": "TO", "tituloDoTopo": "Prefeitura de"}
        camara = orgao("São Sebastião do Tocantins", "TO", "camara", "")
        self.assertTrue(ms.confere(cfg, camara, "camarasaosebastiaodotocantins"))
        self.assertFalse(ms.confere(cfg, camara, "saosebastiaodotocantins"))      # endereço da prefeitura
        self.assertFalse(ms.confere(cfg, camara, "camaraesperantina"))            # outra cidade
        self.assertFalse(ms.confere(cfg, orgao("São Sebastião do Tocantins", "GO", "camara", ""),
                                    "camarasaosebastiaodotocantins"))            # outra UF
        self.assertTrue(ms.confere(cfg, orgao("Nazário", "TO", "prefeitura", ""), "nazario"))
        self.assertFalse(ms.confere(cfg, camara, ""))

    def test_cidade_escrita_de_outro_jeito_no_portal(self):
        # São Valério com o nome antigo ("da Natividade") e Muricilândia com erro de grafia ("de Murilândia")
        cfg = {"cidade": "São Valério Da Natividade", "uf": "TO", "tituloDoTopo": "Câmara de"}
        self.assertTrue(ms.confere(cfg, orgao("São Valério", "TO", "camara", "")))
        self.assertFalse(ms.confere(cfg, orgao("São Valério", "TO", "prefeitura", "")))
        cfg = {"cidade": "de Murilândia", "uf": "TO", "tituloDoTopo": "Prefeitura Municipal"}
        self.assertTrue(ms.confere(cfg, orgao("Muricilândia", "TO", "prefeitura", "")))
        self.assertFalse(ms.confere(cfg, orgao("Muricilândia", "GO", "prefeitura", "")))
        self.assertFalse(ms.confere(cfg, orgao("Murilândia", "TO", "prefeitura", "")))

    def test_camara_nao_leva_prefeito(self):
        regs = [{"nome": "PREF", "cargo": "PREFEITO MUNICIPAL", "bruto": 20000, "liquido": 15000, "situacao": "Ativo",
                 "pago": "PAGO", "folha": "", "id": 1},
                {"nome": "VER", "cargo": "VEREADOR", "bruto": 9000, "liquido": 7000, "situacao": "Ativo",
                 "pago": "PAGO", "folha": "", "id": 2}]
        cam, _ = ms.montar(orgao("Itaguari", "GO", "camara", ""), "nucleogov", "megasoft", (2026, 11), {(2026, 11): regs}, "f")
        pref, _ = ms.montar(orgao("Itaguari", "GO", "prefeitura", ""), "nucleogov", "megasoft", (2026, 11), {(2026, 11): regs}, "f")
        self.assertEqual([x.nome for x in cam], ["VER"])
        self.assertEqual([x.nome for x in pref], ["PREF"])

    def test_eleito_agente_politico(self):
        self.assertEqual(ms.eleito("AGENTE POLITICO (PREFEITO)"), "prefeito")
        self.assertEqual(ms.eleito("AGENTE POLITICO I (VICE-PREFEITO)"), "vice-prefeito")
        self.assertIsNone(ms.eleito("ASSESSOR (A) ESPECIAL DA PRESIDENCIA"))


if __name__ == "__main__":
    unittest.main()
