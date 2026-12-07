"""Robô da administracaopublica.com.br, sem rede: páginas falsas no formato do portal (Next.js).

    uv run python -m unittest tests.test_folha_municipal_admpublica
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from dataclasses import asdict

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import admpublica

CPF_FALSO = "12345678909"


def _pessoa(nome, cargo, bruto, mes, ano, folha="Folha Mensal"):
    return {"cpf": CPF_FALSO, "tipo_folha": folha, "mes": mes, "ano": ano, "valor_bruto": f"{bruto:.2f}",
            "valor_desconto": "100.00", "valor_liquido": f"{bruto - 100:.2f}", "matricula": "1", "nome": nome,
            "descricao": cargo, "lotacao": "GABINETE"}


def _html(periodos, pessoas, pagina=1, total_paginas=1, folhas=(("Folha Mensal", "9"), ("Folha de Décimo", "2"))):
    opcoes = "".join(f'<option value="{m}-{a}">x</option>' for a, m in periodos)
    linhas = [f"{20 + i:x}:{json.dumps(p, ensure_ascii=False)}" for i, p in enumerate(pessoas)]
    props = {"lancamentos": "$20", "meta": {"page": pagina, "limit": 50, "total": 99, "totalPages": total_paginas},
             "tipos": [{"id": 1, "tipo_folha": f, "total": t} for f, t in folhas]}
    fluxo = "\n".join(linhas) + "\n" + "1f:" + json.dumps(["$", "$L1e", None, props]) + "\n"
    # o portal parte o fluxo em vários push(); aqui em dois pedaços, cortando no meio de uma linha
    meio = len(fluxo) // 2
    push = "".join(f"<script>self.__next_f.push([1,{json.dumps(p)}])</script>" for p in (fluxo[:meio], fluxo[meio:]))
    return f'<select name="PERIODO" id="PERIODO">{opcoes}</select>{push}'


class PortalFalso(admpublica.Portal):
    def __init__(self, responder):
        self.responder, self.pedidos = responder, []

    def pagina(self, url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.pedidos.append(q)
        return self.responder({k: v[0] for k, v in q.items()})


ORGAO = {"ibge": "2203800", "uf": "PI", "municipio": "Flores do Piauí", "orgao": "camara",
         "link": "https://administracaopublica.com.br/v2/folhadopiaui/relacao-nominal?token=abc123&periodo=4-2026"}
PERIODOS = [(2026, 10), (2026, 9), (2026, 8)]


class LerPagina(unittest.TestCase):
    def test_le_meses_paginas_e_pessoas_sem_cpf(self):
        p = admpublica.ler_pagina(_html(PERIODOS, [_pessoa("ANA", "VEREADOR", 5600, 10, 2026)], total_paginas=3))
        self.assertEqual(p["periodos"], PERIODOS)
        self.assertEqual(p["total_paginas"], 3)
        self.assertEqual(p["pessoas"][0]["nome"], "ANA")
        self.assertNotIn("cpf", p["pessoas"][0])
        self.assertNotIn(CPF_FALSO, json.dumps(p))

    def test_link(self):
        self.assertEqual(admpublica.ler_link(ORGAO["link"]), ("folhadopiaui", "abc123"))
        with self.assertRaises(SemConsulta):
            admpublica.ler_link("https://administracaopublica.com.br/v2/folhadopiaui")

    def test_link_de_outra_pagina_do_portal_usa_a_folha_do_estado(self):
        # O PNTP às vezes liga a tabela remuneratória; o token do órgão serve para a folha do estado.
        outra = "https://administracaopublica.com.br/admpublica/tabela-remuneratoria-dos-cargos-e-funcoes?token=abc123"
        self.assertEqual(admpublica.ler_link(outra, "MA"), ("folhadomaranhao", "abc123"))
        self.assertEqual(admpublica.ler_link(outra, "PI"), ("folhadopiaui", "abc123"))
        with self.assertRaises(SemConsulta):   # estado sem página de folha conhecida
            admpublica.ler_link(outra, "CE")
        with self.assertRaises(SemConsulta):   # site próprio do órgão, sem token
            admpublica.ler_link("https://cmexemplo.ma.gov.br/", "MA")

    def test_token_tirado_do_site_proprio(self):
        site = ('<a href="https://administracaopublica.com.br/lgpd?token=ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12">LGPD</a>'
                '<a href="https://administracaopublica.com.br/admpublica/decreto?token={*}">Decretos</a>'
                '<a href="https://administracaopublica.com.br/e-sic?amp;token=ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12">')
        self.assertEqual(admpublica.token_do_site(site), "ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12")
        self.assertIsNone(admpublica.token_do_site('<a href="https://administracaopublica.com.br/x?token={*}">'))

        class SiteFalso(admpublica.Portal):
            def __init__(self, html):
                self.html, self.pedidos = html, []

            def pagina(self, url):
                self.pedidos.append(url)
                return self.html

        orgao = {**ORGAO, "uf": "MA", "link": "https://cmexemplo.ma.gov.br/"}
        self.assertEqual(admpublica.link_da_folha(orgao, SiteFalso(site)),
                         "https://administracaopublica.com.br/v2/folhadomaranhao?token=ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12")
        with self.assertRaises(SemConsulta):   # site sem link para o portal
            admpublica.link_da_folha(orgao, SiteFalso("<html>sem portal</html>"))
        # link que já é do portal: não abre o site
        p = SiteFalso(site)
        self.assertEqual(admpublica.link_da_folha(ORGAO, p), ORGAO["link"])
        self.assertEqual(p.pedidos, [])


class Coletar(unittest.TestCase):
    def test_camara_pequena_le_tudo_todo_mes(self):
        def responder(q):
            m, a = (int(x) for x in q.get("periodo", "10-2026").split("-"))
            pessoas = [_pessoa("ANA", "VEREADOR(A)", 5600, m, a), _pessoa("BIA", "ASSESSOR PARLAMENTAR", 2000, m, a),
                       _pessoa("ANA", "VEREADOR(A)", 5600, m, a, folha="Folha de Décimo")]
            if q.get("page") == "2":  # CAIO vem em duas linhas no mesmo mês: 6.000 + 600
                pessoas = [_pessoa("CAIO", "VEREADOR PRESIDENTE", 6000, m, a),
                           _pessoa("CAIO", "VEREADOR PRESIDENTE", 600, m, a)]
            return _html(PERIODOS, pessoas, total_paginas=2)

        portal = PortalFalso(responder)
        linhas, resumo = admpublica.coletar(ORGAO, 2, portal)
        self.assertEqual([(x.nome, x.competencia, x.bruto) for x in linhas],
                         [("ANA", "2026-10", 5600.0), ("CAIO", "2026-10", 6600.0),
                          ("ANA", "2026-09", 5600.0), ("CAIO", "2026-09", 6600.0)])
        self.assertEqual(linhas[0].liquido, 5500.0)
        self.assertEqual(linhas[0].empresa, "administracaopublica")
        self.assertEqual(linhas[1].mandato, "vereador")
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertIn("fora: Folha de Décimo", resumo["consulta"])
        self.assertEqual(resumo["cargos"], "VEREADOR PRESIDENTE; VEREADOR(A)")
        self.assertNotIn(CPF_FALSO, json.dumps([asdict(x) for x in linhas]) + json.dumps(resumo))
        self.assertTrue(all("q" not in p for p in portal.pedidos))

    def test_prefeitura_grande_busca_pelo_nome_depois_do_primeiro_mes(self):
        def responder(q):
            m, a = (int(x) for x in q.get("periodo", "10-2026").split("-"))
            if "q" in q:  # busca por nome: devolve quem tem o trecho no nome
                todos = [_pessoa("JOSÉ PREFEITO DA SILVA", "PREFEITO", 15000, m, a),
                         _pessoa("JOSÉ PREFEITO DA SILVA FILHO", "MOTORISTA", 2000, m, a),
                         _pessoa("MARIA VICE", "VICE- PREFEITO(A)", 7000, m, a)]
                return _html(PERIODOS, [p for p in todos if q["q"] in p["nome"]])
            pag = int(q.get("page", "1"))
            pessoas = {1: [_pessoa("ANTONIO", "PROFESSOR", 3000, m, a)],
                       7: [_pessoa("JOSÉ PREFEITO DA SILVA", "PREFEITO", 15000, m, a)],
                       9: [_pessoa("MARIA VICE", "VICE- PREFEITO(A)", 7000, m, a)]}.get(pag, [])
            return _html(PERIODOS, pessoas, pagina=pag, total_paginas=10)

        portal = PortalFalso(responder)
        linhas, _ = admpublica.coletar(ORGAO | {"orgao": "prefeitura"}, 3, portal)
        self.assertEqual(sorted((x.competencia, x.mandato, x.bruto) for x in linhas),
                         [("2026-08", "prefeito", 15000.0), ("2026-08", "vice-prefeito", 7000.0),
                          ("2026-09", "prefeito", 15000.0), ("2026-09", "vice-prefeito", 7000.0),
                          ("2026-10", "prefeito", 15000.0), ("2026-10", "vice-prefeito", 7000.0)])
        # 1 página inicial + 10 do mês mais recente + 2 buscas por nome em cada um dos outros 2 meses
        self.assertEqual(len(portal.pedidos), 1 + 10 + 4)

    def test_prefeitura_grande_sem_eleitos_para_cedo(self):
        portal = PortalFalso(lambda q: _html(PERIODOS * 4, [], total_paginas=6))
        linhas, _ = admpublica.coletar(ORGAO, 12, portal)
        self.assertEqual(linhas, [])
        self.assertEqual(len(portal.pedidos), 1 + 2 * 6)

    def test_sem_meses(self):
        with self.assertRaises(SemConsulta):
            admpublica.coletar(ORGAO, 12, PortalFalso(lambda q: _html([], [])))

    def test_nome_com_letra_quebrada(self):
        self.assertEqual(admpublica._busca("JUCIL�NDIA DE SOUSA FREITAS"), "NDIA DE SOUSA FREITAS")


if __name__ == "__main__":
    unittest.main()
