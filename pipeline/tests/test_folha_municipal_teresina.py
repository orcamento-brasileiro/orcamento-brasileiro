"""Robô do portal da Prefeitura de Teresina, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import teresina as the

ORGAO = {"uf": "PI", "municipio": "Teresina", "orgao": "prefeitura", "ibge": "2211001",
         "link": "https://transparencia.teresina.pi.gov.br/servidores"}
HOJE = date(2026, 12, 5)


def reg(nome, lotacao, ano, mes, variavel, liquido, funcao=None):
    return {"Quadro": "CARGO DE MANDATO ELETIVO", "ano": ano, "mes": mes, "cargo": None, "cpf": "000.000.000-00",
            "nome": nome, "orgaoLotacao": lotacao, "valorfixo": None, "valorvariavel": variavel,
            "valorfuncao": funcao, "valoreventual": None, "valorindenizacao": None, "valordiversos": None,
            "valorirpf": "1.00", "valorprevidencia": "2.00", "valorliquido": liquido}


DADOS = {(2026, 10): [reg("SILVIO MENDES DE OLIVEIRA FILHO", "GABINETE - GABINETE DO PREFEITO", 2026, 10,
                          "26080.98", "19101.08"),
                      reg("JEOVA BARBOSA DE CARVALHO ALENCAR", "VICE PREFEITO - GABINETE DO VICE - PREFEITO", 2026, 10,
                          "20864.78", "15319.34")],
         (2026, 9): [reg("SILVIO MENDES DE OLIVEIRA FILHO", "SECRETARIA X", 2026, 9, "26080.98", "19101.08"),
                     reg("OUTRA PESSOA", "SECRETARIA X", 2026, 8, "1.00", "1.00")],      # mês errado: fica de fora
         (2026, 8): [reg("JEOVA BARBOSA DE CARVALHO ALENCAR", "VICE PREFEITO - GABINETE", 2026, 8, "20864.78",
                          "30691.54", funcao="20864.78")]}


class SessaoFalsa:
    def __init__(self, ignora_filtro_uma_vez=False):
        self.pedidos, self.ignora = [], ignora_filtro_uma_vez

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, json_corpo))
        if self.ignora:
            self.ignora = False
            return 200, "application/json", json.dumps({"total": 5001205, "data": [], "last_page": False}).encode()
        chave = (json_corpo["ano"]["value"], json_corpo["mes"]["value"])
        d = DADOS.get(chave, [])
        return 200, "application/json", json.dumps({"total": len(d), "data": d, "last_page": True,
                                                    "number_of_pages": 1}).encode()


class TestTeresina(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(the, "eleitos_2024", return_value=[("PREFEITO", "SILVIO MENDES DE OLIVEIRA FILHO"),
                                                                 ("VICE-PREFEITO", "JEOVA BARBOSA DE CARVALHO ALENCAR")])
        p.start()
        self.addCleanup(p.stop)
        z = mock.patch.object(the.time, "sleep")
        z.start()
        self.addCleanup(z.stop)

    def test_coleta_prefeito_e_vice(self):
        s = SessaoFalsa(ignora_filtro_uma_vez=True)
        linhas, resumo = the.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "SILVIO MENDES DE OLIVEIRA FILHO", 26080.98, 19101.08),
                          ("2026-10", "vice-prefeito", "JEOVA BARBOSA DE CARVALHO ALENCAR", 20864.78, 15319.34),
                          ("2026-09", "prefeito", "SILVIO MENDES DE OLIVEIRA FILHO", 26080.98, 19101.08),
                          ("2026-08", "vice-prefeito", "JEOVA BARBOSA DE CARVALHO ALENCAR", 41729.56, 30691.54)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 3))
        # o filtro pede sempre o quadro de mandato eletivo
        self.assertTrue(all(c["quadro"]["value"] == "MANDATO" for _, c in s.pedidos))
        self.assertFalse(any("cpf" in vars(x) for x in linhas))

    def test_api_que_sempre_ignora_o_filtro_e_erro(self):
        class Teimosa(SessaoFalsa):
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                return 200, "application/json", json.dumps({"total": 5001205, "data": []}).encode()
        with self.assertRaises(ConnectionError):
            the.coletar(ORGAO, 12, Teimosa(), hoje=HOJE)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            the.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
