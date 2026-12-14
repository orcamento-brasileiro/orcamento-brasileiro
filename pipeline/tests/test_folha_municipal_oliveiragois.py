"""Testes do robô da Oliveira Góis (Câmara de Manacapuru/AM), sem rede.

O JSON de exemplo foi montado com os valores vistos na página em 14/12/2026 (novembro de 2026), sem CPF.

    uv run -q python -m unittest tests.test_folha_municipal_oliveiragois
"""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import oliveiragois as og

ORGAO = {"ibge": "1302504", "uf": "AM", "municipio": "Manacapuru", "orgao": "camara", "empresa": "oliveiragois",
         "link": "https://camaramanacapuru.am.gov.br/transparencia/recursos-humanos/remuneracao"}

BARREIRA = b'<html><meta charset="utf-8" /><title></title><div></div></html>\n<script> window.location.href ="/"; </script>\n'
OPCOES = {"anos": [{"rotulo": "2026", "valor": "2026"}, {"rotulo": "2025", "valor": "2025"}],
          "meses": [], "tiposFolha": [{"rotulo": "Normal", "valor": "M"}, {"rotulo": "Extra", "valor": "E"},
                                       {"rotulo": "Décimo terceiro", "valor": "D"}],
          "cargos": [{"rotulo": "ASSISTENTE LEGISLATIVO", "valor": "ASSISTENTE LEGISLATIVO"},
                     {"rotulo": "VEREADOR", "valor": "VEREADOR"}]}


def linha(nome, folha, vantagens, descontos, liquido, comp="Novembro/2026"):
    return {"id": 1, "competencia": comp, "folha": folha, "nome": nome, "matricula": "0000418", "cargo": "VEREADOR",
            "lotacao": "PLENARIO/GABINETE", "vinculo": "AGENTE POLITICO", "cpf": "***.***.***-**",
            "base": 17387.32, "vantagens": vantagens, "descontos": descontos, "liquido": liquido}


NOV = [linha("ADONAI MONTEIRO DE SOUZA", "Extra", 11000, 0, 11000),
       linha("ADONAI MONTEIRO DE SOUZA", "Normal", 17387.32, 8607.87, 8779.45),
       linha("AMIRALDO PEREIRA DA COSTA", "Extra", 11000, 0, 11000),
       linha("AMIRALDO PEREIRA DA COSTA", "Normal", 17387.32, 11438.85, 5948.47)]


def pagina_html():
    d = {"component": "publico/transparencia/recursos-humanos/remuneracao", "version": "abc123",
         "url": og.CAMINHO, "props": {"opcoes": OPCOES, "registros": {"data": NOV[:1], "last_page": 1}}}
    return f'<div id="app" data-page="{html.escape(json.dumps(d))}"></div>'.encode()


class SessaoFalsa:
    def __init__(self, barreira=1, desafio=False, por_pagina=3):
        self.barreira, self.desafio, self.por_pagina, self.pedidos = barreira, desafio, por_pagina, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        if self.desafio:
            return 403, "text/html", b"<html><title>Just a moment...</title><div class='cf-chl'></div></html>"
        if self.barreira:
            self.barreira -= 1
            return 403, "", BARREIRA
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if not (cabecalhos or {}).get("X-Inertia"):
            return 200, "text/html", pagina_html()
        assert cabecalhos["X-Inertia-Version"] == "abc123" and q["cargo"] == ["VEREADOR"]
        ano, mes, pag = int(q["ano"][0]), int(q["mes"][0]), int(q["page"][0])
        if (ano, mes) == (2026, 12):   # mês ainda sem folha: o portal devolve o último publicado
            dados = NOV
        elif (ano, mes) == (2026, 11):
            dados = NOV
        else:
            dados = [{**x, "competencia": f"{og.MESES[mes - 1].title()}/{ano}"} for x in NOV if x["folha"] == "Normal"]
        n = self.por_pagina
        ultima = max(1, -(-len(dados) // n))
        return 200, "application/json", json.dumps(
            {"component": "x", "version": "abc123",
             "props": {"registros": {"current_page": pag, "last_page": ultima, "per_page": n, "total": len(dados),
                                     "data": dados[(pag - 1) * n: pag * n]}}}).encode()


def roda(meses=2, **kw):
    s = SessaoFalsa(**kw)
    return og.coletar(ORGAO, meses, og.Portal(ORGAO["link"], s), hoje=date(2026, 12, 14)), s


class OliveiraGois(unittest.TestCase):
    def test_normal_e_bruto_e_extra_vai_na_situacao(self):
        (linhas, resumo), s = roda(meses=1)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted((x.nome, x.competencia, x.bruto, x.liquido, x.situacao) for x in linhas), [
            ("ADONAI MONTEIRO DE SOUZA", "2026-11", 17387.32, 8779.45, "folha Extra R$ 11.000,00 fora do bruto"),
            ("AMIRALDO PEREIRA DA COSTA", "2026-11", 17387.32, 5948.47, "folha Extra R$ 11.000,00 fora do bruto")])
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertNotIn("***", json.dumps([vars(x) for x in linhas]))

    def test_barreira_do_cookie_repete_uma_vez(self):
        (linhas, _), s = roda(meses=2)
        self.assertEqual({x.competencia for x in linhas}, {"2026-10", "2026-11"})
        self.assertEqual(len([u for u, h in s.pedidos if not (h or {}).get("X-Inertia")]), 2)  # 403 e a página

    def test_paginacao(self):
        (linhas, _), s = roda(meses=1, por_pagina=1)
        self.assertEqual(len(linhas), 2)
        self.assertTrue(any("page=4" in u for u, _ in s.pedidos))

    def test_barreira_que_insiste_vira_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "nem depois de repetir"):
            roda(barreira=5)

    def test_desafio_nao_e_resolvido(self):
        with self.assertRaisesRegex(SemConsulta, "desafio anti-robô"):
            roda(desafio=True)

    def test_so_camara(self):
        with self.assertRaises(SemConsulta):
            og.coletar({**ORGAO, "orgao": "prefeitura"}, 1, og.Portal(ORGAO["link"], SessaoFalsa()))


if __name__ == "__main__":
    unittest.main()
