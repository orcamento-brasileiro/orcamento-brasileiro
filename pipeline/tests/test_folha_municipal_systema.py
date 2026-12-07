"""Testes do robô do SGRH da Systema Informática, sem rede: uma API falsa que responde como a de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_systema
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import systema

LINK = "https://sgrh2.systemainformatica.com.br/ui/#/relatorio/public/remuneracoes/pmlimoeiro"
ORGAO = {"ibge": "2608909", "uf": "PE", "municipio": "Limoeiro", "orgao": "prefeitura",
         "empresa": "outra:systemainformatica.com.br", "link": LINK}
CPF_FALSO = "12345678901"


def _item(mat, nome, cargo, vinculo="Eletivo", folha="Mensal", bruto=1000.0, liquido=900.0):
    return {"funcionario": {"matricula": mat,
                            "pessoa": {"cpf": CPF_FALSO, "pessoaFisicaDados": {"nome": nome}},
                            "funcionarioDados": {"salarioBase": bruto, "cargo": {"cargoDados": {"nome": cargo}},
                                                 "estruturaOrganizacional": {"nome": "GABINETE DO PREFEITO"}},
                            "situacaoFuncional": {"nome": vinculo}},
            "totalProventos": bruto, "totalDescontos": bruto - liquido, "descontoIrrf": 0.0,
            "descontoPrevidencia": 0.0, "valorLiquido": liquido, "publicCpf": "***.456.789-**",
            "tipoFolha": {"nome": folha}}


FOLHAS = {
    (2026, 11): [_item(1, "ANA", "PREFEITO", bruto=30000.0, liquido=22513.09),
                 _item(2, "BIA", "VICE-PREFEITO", bruto=18000.0, liquido=8795.61),
                 _item(3, "CAIO", "CHEFE DE EXECUÇÃO DE ASSUNTOS POLITICOS", "Comissionado"),
                 _item(4, "DUDA", "SECRETÁRIO DO PREFEITO", "Comissionado"),
                 _item(1, "ANA", "PREFEITO", folha="13º Salário", bruto=30000.0)],
    (2026, 10): [_item(1, "ANA", "PREFEITO", bruto=30000.0, liquido=22500.0)],
    # setembro sem folha
    (2026, 8): [_item(2, "BIA", "VICE PREFEITO(A)", bruto=18000.0, liquido=8700.0)]
    + [_item(100 + i, f"VEREADOR {i}", "VEREADOR", bruto=9000.0) for i in range(5)],
}
NADA = {"data": None, "error": True, "messages": [
    {"severity": "ERROR", "code": 3000, "description": "Nenhum resultado encontrado para esses parâmetros!"},
    {"severity": "INFO", "code": 1000, "description": "Consulta realizada com sucesso!"}]}


class HttpFalso:
    def __init__(self, folhas, ultima=(2026, 11), por_pagina=None):
        self.folhas, self.ultima, self.urls = folhas, ultima, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        assert u.path.startswith("/public/v1/pmlimoeiro/ficha-financeira"), u.path
        if u.path.endswith("/ultima-folha-publicada"):
            d = {"data": {"mes": self.ultima[1], "exercicio": self.ultima[0]} if self.ultima else None,
                 "error": False, "messages": []}
            return 200, json.dumps(d).encode()
        q = dict(urllib.parse.parse_qsl(u.query))
        termo = json.loads(q["filter"])[systema.CAMPO_CARGO]["$ilike"]
        lista = [i for i in self.folhas.get((int(q["exercicio"]), int(q["mes"])), [])
                 if termo.upper() in i["funcionario"]["funcionarioDados"]["cargo"]["cargoDados"]["nome"].upper()]
        ini, lim = int(q["offset"]), int(q["limit"])
        if not lista:
            return 200, json.dumps(NADA).encode()
        d = {"data": {"count": len(lista) * 5, "list": lista[ini:ini + lim]}, "error": False, "messages": []}
        return 200, json.dumps(d).encode()


class TestSystema(unittest.TestCase):
    def test_tenant(self):
        self.assertEqual(systema.ler_tenant(LINK), "pmlimoeiro")
        # o Portal do Servidor do mesmo órgão (link do PNTP de três órgãos de PE)
        self.assertEqual(systema.ler_tenant("https://sgrh2.systemainformatica.com.br/ui/#/portal-servidor/camaratimbauba"),
                         "camaratimbauba")
        with self.assertRaises(SemConsulta):
            systema.ler_tenant("https://sgrh2.systemainformatica.com.br/ui/")
        with self.assertRaises(SemConsulta):
            systema.ler_tenant("https://outro.com.br/x")

    def test_coleta(self):
        http = HttpFalso(FOLHAS)
        linhas, resumo = systema.coletar(ORGAO, 3, api=systema.Api("pmlimoeiro", http), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        nov = [x for x in linhas if x.competencia == "2026-11"]
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in nov),
                         [("ANA", "prefeito", 30000.0, 22513.09), ("BIA", "vice-prefeito", 18000.0, 8795.61)])
        self.assertTrue(all(x.situacao == "Eletivo" for x in nov))
        ago = [x for x in linhas if x.competencia == "2026-08"]
        self.assertEqual(len(ago), 6)
        self.assertEqual({x.mandato for x in ago}, {"vice-prefeito", "vereador"})
        self.assertNotIn("2026-09", {x.competencia for x in linhas})
        self.assertIn("PREFEITO", resumo["cargos"])
        self.assertNotIn("SECRETÁRIO", resumo["cargos"])
        self.assertTrue(linhas[0].fonte.endswith("/remuneracoes/pmlimoeiro"))
        # Nada do CPF sai do robô.
        self.assertFalse(any(CPF_FALSO in str(v) or "456.789" in str(v) for x in linhas for v in vars(x).values()))

    def test_paginacao(self):
        folhas = {(2026, 11): [_item(i, f"V{i:03d}", "VEREADOR") for i in range(230)]}
        http = HttpFalso(folhas)
        linhas, _ = systema.coletar(ORGAO, 1, api=systema.Api("pmlimoeiro", http))
        self.assertEqual(len(linhas), 230)
        self.assertEqual(len({x.nome for x in linhas}), 230)

    def test_comeca_na_ultima_folha_e_desiste(self):
        http = HttpFalso({(2025, 7): [_item(1, "ANA", "PREFEITO")]}, ultima=(2025, 7))
        linhas, resumo = systema.coletar(ORGAO, 12, api=systema.Api("pmlimoeiro", http))
        self.assertEqual(resumo["ultimo_mes"], "2025-07")
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertEqual(len(linhas), 1)
        meses_pedidos = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)).get("mes") for u in http.urls}
        self.assertNotIn("8", meses_pedidos)   # nada depois da última folha publicada

    def test_erro_da_api(self):
        class Quebrado(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                if "ultima" in url:
                    return super().chamar(url)
                return 200, json.dumps({"error": True, "messages": [{"code": 3999,
                                        "description": "Error trying to execute onTenant"}]}).encode()
        with self.assertRaises(ConnectionError):
            systema.coletar(ORGAO, 1, api=systema.Api("pmlimoeiro", Quebrado({})))


if __name__ == "__main__":
    unittest.main()
