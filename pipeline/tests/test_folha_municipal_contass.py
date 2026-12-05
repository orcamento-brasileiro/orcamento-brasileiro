"""Testes do robô da Contass Consultoria (folha_municipal/robos/contass.py), sem rede: um portal falso que responde
como o Laravel da Contass (mês atual, lista de cargos com código, busca por cargo e página de detalhe com data-page).

    uv run -q python -m unittest tests.test_folha_municipal_contass
"""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import contass as ct

BASE = "https://transparencia.pmexemplo.contassconsultoria.com.br"
ORGAO = {"uf": "MG", "municipio": "Exemplo", "orgao": "prefeitura", "ibge": "3100000",
         "link": BASE + "/folhadepagamentos?name=Folha%20de%20Pagamento"}


def _pagina(props: dict) -> bytes:
    dados = html.escape(json.dumps({"component": "DetalhesFolhadepagamentos", "props": props, "url": "/x",
                                    "version": "1"}), quote=True)
    return f'<!DOCTYPE html><html><body><div id="app" data-page="{dados}"></div></body></html>'.encode()


def _linha(id_, nome, cargo, ano, mes, origem="gerfsal", matricula=None):
    return {"id_coluna": id_, "ano": ano, "mes": mes, "matricula": matricula or id_, "nome": nome, "cargo": cargo,
            "recisao": "ATIVO", "tipocontrato": "AGENTE POLITICO", "valor": "988.07", "rubrica": "R901", "pd": 2,
            "descricao_rubrica": "%INSS S/ SALÁRIO", "origem": origem}


class PortalFalso:
    """Faz o papel do comum.Http: guarda os pedidos e responde pelo caminho."""

    def __init__(self, atual=None, cargos=None, folha=None, vazia=False):
        self.pedidos = []
        self.atual = atual or {"ano": "2026", "mes": 12}
        self.cargos = cargos if cargos is not None else [
            "561 - ADMINISTRADOR", "174 - PREFEITO", "212 - VICE PREFEITO", "383 - CHEFE GABINETE VICE PREFEITO",
            "25 - VEREADOR", "25 - VEREADOR"]
        # dezembro ainda sem folha; novembro e outubro com folha; o 13º de novembro fica de fora
        self.folha = folha if folha is not None else {
            (2026, 11): [_linha(1, "FULANO DE TAL", "PREFEITO", 2026, 11),
                         _linha(1, "FULANO DE TAL", "PREFEITO", 2026, 11, origem="gerfs13"),
                         _linha(2, "BELTRANA", "VICE PREFEITO", 2026, 11)],
            (2026, 10): [_linha(3, "FULANO DE TAL", "PREFEITO", 2026, 10, matricula=1)],
        }
        self.vazia = vazia

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        assert u.scheme + "://" + u.netloc == BASE, url
        if u.path == "/folhadepagamentos/getcompetenciaatual":
            return 200, json.dumps(self.atual).encode()
        if u.path == "/folhadepagamentos/getautocomplete":
            assert q["filtro"] == "cargo"
            return 200, json.dumps([{"cargo": c} for c in self.cargos]).encode()
        if u.path == "/folhadepagamentos/getsearchfolhadepagamentos":
            if self.vazia:
                return 200, b"[]"
            pedidos = json.loads(q["selectedCargos"])
            linhas = self.folha.get((int(q["ano"]), int(q["mes"])), [])
            if pedidos:
                linhas = [r for r in linhas if any(ct.sem_codigo(p) == r["cargo"] for p in pedidos)]
            return 200, json.dumps(linhas).encode()
        if u.path.startswith("/folhadepagamentos/moredetails/"):
            id_ = int(u.path.rsplit("/", 1)[1])
            bruto = {1: 28150.2, 2: 19809.4, 3: 28000.0}[id_]
            if q["origem"] != "gerfsal":
                raise AssertionError("só a folha de salário deve ser aberta")
            detalhes = [{"cdevento": "0098", "dsevento": "SUBSIDIO", "dmtipoevento": "Provento", "nuvalor": str(bruto)},
                        {"cdevento": "DESC", "dsevento": "DESCONTOS OBRIGATÓRIOS", "dmtipoevento": "Desconto",
                         "nuvalor": "13509.15"}]
            props = {"servidor": {"id_coluna": id_, "cpf": "028.***.***-**", "nome": "X"}, "detalhes": detalhes,
                     "totalizadores": {"totalProventos": bruto, "totalDesconto": 0, "totalDescontoObrigatorios": 0,
                                       "totalLiquido": bruto}}
            return 200, _pagina(props)
        return 404, b"nao achei"


class TestContass(unittest.TestCase):
    def test_coleta_salario_dos_eleitos(self):
        p = PortalFalso()
        linhas, resumo = ct.coletar(ORGAO, 12, ct.Contass(BASE, p))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO; VEREADOR; VICE PREFEITO")
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.bruto) for x in linhas],
                         [("2026-11", "FULANO DE TAL", "prefeito", 28150.2),
                          ("2026-11", "BELTRANA", "vice-prefeito", 19809.4),
                          ("2026-10", "FULANO DE TAL", "prefeito", 28000.0)])
        # a página não desconta os "descontos obrigatórios" que lista: o líquido fica vazio
        self.assertTrue(all(x.liquido is None for x in linhas))
        self.assertTrue(all(x.empresa == "contass" and x.ibge == 3100000 for x in linhas))
        self.assertFalse(any("cpf" in str(vars(x)).lower() or "***" in str(vars(x)) for x in linhas))
        # o chefe de gabinete não é pedido à busca
        busca = [u for u in p.pedidos if "getsearch" in u][0]
        pedidos = json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(busca).query)["selectedCargos"][0])
        self.assertEqual(pedidos, ["174 - PREFEITO", "212 - VICE PREFEITO", "25 - VEREADOR"])

    def test_meses_limitados(self):
        linhas, resumo = ct.coletar(ORGAO, 1, ct.Contass(BASE, PortalFalso()))
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})

    def test_liquido_quando_a_pagina_desconta(self):
        props = {"detalhes": [{"dmtipoevento": "Provento", "nuvalor": "100"},
                              {"dmtipoevento": "Desconto", "nuvalor": "20"}],
                 "totalizadores": {"totalProventos": 100, "totalDesconto": 20, "totalLiquido": 80}}
        self.assertEqual(ct.valores(props), (100.0, 80.0))
        self.assertEqual(ct.valores({"detalhes": [], "totalizadores": {"totalProventos": 5, "totalLiquido": 5}}),
                         (5.0, 5.0))

    def test_sem_cargo_de_mandato(self):
        p = PortalFalso(cargos=["7 - ADVOGADO", "6 - CONTADOR"],
                        folha={(2026, 12): [_linha(9, "ALGUEM", "ADVOGADO", 2026, 12)]})
        linhas, resumo = ct.coletar(ORGAO, 12, ct.Contass(BASE, p))
        self.assertEqual((linhas, resumo["cargos"]), ([], ""))

    def test_folha_vazia(self):
        p = PortalFalso(cargos=["7 - ADVOGADO"], vazia=True)
        with self.assertRaises(SemConsulta):
            ct.coletar(ORGAO, 12, ct.Contass(BASE, p))

    def test_base_com_porta(self):
        self.assertEqual(ct.base("https://transparencia.cmjuramento.contassconsultoria.com.br:8443/folhadepagamentos"),
                         "https://transparencia.cmjuramento.contassconsultoria.com.br:8443")
        with self.assertRaises(SemConsulta):
            ct.base("https://www.exemplo.mg.gov.br/folha")

    def test_sem_codigo(self):
        self.assertEqual(ct.sem_codigo("174 - PREFEITO"), "PREFEITO")
        self.assertEqual(ct.sem_codigo("VEREADOR"), "VEREADOR")


if __name__ == "__main__":
    unittest.main()
