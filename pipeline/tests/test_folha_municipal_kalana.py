"""Testes do robô da Kalana (AL), sem rede: as duas versões do JSON do mês, o endereço do portal e o CPF fora.

    uv run -q python -m unittest tests.test_folha_municipal_kalana
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import kalana as kl

PREF = {"ibge": "2700805", "uf": "AL", "municipio": "Belém", "orgao": "prefeitura",
        "link": "https://transparencia.belem.al.gov.br/convenios/#visul_convenio"}
CAMARA = {"ibge": "2702405", "uf": "AL", "municipio": "Delmiro Gouveia", "orgao": "camara",
          "link": "https://delmirogouveia.al.leg.br/"}

ANTIGO = {"Servidores": [
    {"orgao": "4 - CARGO ELETIVO", "matricula": "1", "nome": "FULANO DE TAL", "cargo": "PREFEITO",
     "salario_base": "15.000,00", "descontos": "3.932,62", "liquido": "11.067,38", "mes": "11", "ano": "2026"},
    {"orgao": "2 - GAB", "matricula": "2", "nome": "BELTRANO", "cargo": "SECRETARIO(A) MUNICIPAL",
     "salario_base": "5.000,00", "descontos": "500,00", "liquido": "4.500,00", "mes": "11", "ano": "2026"},
    {"orgao": "CAMARA", "nome": "CICLANA", "cpf": "###.369.2##-##", "cargo": "VEREADOR", "regime": "ELETIVO",
     "bruto": "10.000,00", "descontos": "2.557,62", "liquido": "7.442,38", "mes": "11", "ano": "2026"}]}
NOVO = {"relatorio": "Relação nominal de servidores", "servidores": [
    {"nome": "FULANA", "cpf": "***.111.222-**", "cargo": "VICE-PREFEITO", "vinculo": "AGENTES POLITICOS",
     "situacao_funcional": "Ativo", "remuneracao": {"salario_base": 16666.6, "total_proventos": 16666.6,
                                                    "total_descontos": 4390.94, "liquido": 12275.66},
     "competencia": {"mes": 10, "ano": 2026}}]}


class Sessao:
    """Responde por endereço; `meses` diz quais (ano, mês) têm folha."""

    def __init__(self, caminho, dados, meses):
        self.caminho, self.dados, self.meses, self.urls = caminho, dados, meses, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        if self.caminho not in url:
            return 404, "text/html", b"<html>404</html>"
        q = dict(p.split("=") for p in url.split("?", 1)[1].split("&"))
        if (int(q["ano"]), int(q["mes"])) not in self.meses:
            return 200, "application/json", b"null"
        return 200, "application/json", json.dumps(self.dados).encode()


class TesteKalana(unittest.TestCase):
    def test_raiz(self):
        self.assertEqual(kl.raiz(PREF), "https://transparencia.belem.al.gov.br")
        self.assertEqual(kl.raiz(CAMARA), "https://transparencia.delmirogouveia.al.leg.br")
        with self.assertRaises(SemConsulta):
            kl.raiz({"link": "", "site": ""})

    def test_linhas_antigo_sem_cpf(self):
        ls = kl.linhas(ANTIGO)
        self.assertEqual(ls[0], {"nome": "FULANO DE TAL", "cargo": "PREFEITO", "bruto": 15000.0,
                                 "liquido": 11067.38, "situacao": ""})
        self.assertEqual((ls[2]["bruto"], ls[2]["situacao"]), (10000.0, "ELETIVO"))
        self.assertFalse(any("#" in str(v) or "*" in str(v) for x in ls for v in x.values()))
        self.assertEqual(kl.linhas(None), [])

    def test_linhas_novo(self):
        self.assertEqual(kl.linhas(NOVO), [{"nome": "FULANA", "cargo": "VICE-PREFEITO", "bruto": 16666.6,
                                            "liquido": 12275.66, "situacao": "AGENTES POLITICOS; Ativo"}])

    def test_coletar_antigo(self):
        s = Sessao("/servidores/servidoresjson.php", ANTIGO, {(2026, 11), (2026, 10)})
        linhas, resumo = kl.coletar(PREF, 2, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.competencia) for x in linhas],
                         [("FULANO DE TAL", "prefeito", "2026-11"), ("FULANO DE TAL", "prefeito", "2026-10")])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertIn("/servidores/servidoresjson.php", resumo["consulta"])

    def test_coletar_novo(self):
        s = Sessao("/servidores/exportar/servidoresjson.php", NOVO, {(2026, 10)})
        linhas, resumo = kl.coletar(PREF, 1, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("FULANA", "vice-prefeito", 16666.6, 12275.66)])
        self.assertIn("/exportar/", resumo["consulta"])

    def test_sem_json(self):
        s = Sessao("/nada/", {}, set())
        with self.assertRaises(SemConsulta):
            kl.coletar(PREF, 1, s, hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
