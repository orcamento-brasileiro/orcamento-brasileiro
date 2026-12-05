"""Robô da CittaWeb, sem rede: respostas falsas no formato da API pública do portal.

    uv run python -m unittest tests.test_folha_municipal_cittaweb
"""

from __future__ import annotations

import json
import unittest
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cittaweb

CPF_MASCARADO = "410******00"
UNIDADES = [{"chave": 1, "codigo": None, "descricao": "MUNICÍPIO DE CAMARGO"},
            {"chave": 2, "codigo": None, "descricao": "CAMARA MUNICIPAL DE VEREADORES DE CAMARG"},
            {"chave": 3, "codigo": None, "descricao": "FUNPREV - FUNDO DE PREVIDÊNCIA SOCIAL DO"}]


def _det(periodo, bruto, tipo="PAGAMENTO MENSAL     "):
    return {"matricula": "1.1", "servidor": "X", "cnpj": CPF_MASCARADO, "tipo": tipo, "periodo": periodo,
            "base": bruto, "remuneracao": bruto, "desconto": 100.0, "liquido": bruto - 100}


class CittaFalso(cittaweb.Citta):
    """Prefeitura (unidade 1): out e set/2026 publicados, nov ainda não. A vice muda de pessoa em outubro."""

    def __init__(self, unidades=UNIDADES, publicados=((2026, 10), (2026, 9), (2026, 8)), pago_ate="2026-12"):
        super().__init__("camargo.cittaweb.com.br")
        self.unid, self.publicados, self.pedidos = unidades, set(publicados), []
        self.pago_ate = pago_ate   # a lista de cargos sai antes do pagamento; o detalhamento só tem o que foi pago

    def api(self, caminho, **params):
        self.pedidos.append((caminho, params))
        if caminho == "pessoal/unidades":
            return self.unid
        if caminho == "pessoal/folha/funcoes":
            if (params["exercicio"], params["mes"]) not in self.publicados:
                return []
            return [{"codigo": 42, "descricao": "PREFEITO", "quantidade": 1},
                    {"codigo": 43, "descricao": "VICE PREFEITO", "quantidade": 1},
                    {"codigo": 9, "descricao": "SECRETARIO DO PREFEITO", "quantidade": 1},
                    {"codigo": 7, "descricao": "MOTORISTA", "quantidade": 3}]
        if caminho == "pessoal/folha/funcao/servidores":
            if params["codigo"] == 42:
                return [{"codigo": 100, "servidor": "ANA PREFEITA ", "cnpj": CPF_MASCARADO, "regime": "ELETIVOS",
                         "valor": 20000.0}]
            if params["codigo"] == 43:
                cod, nome = (200, "BIA") if params["mes"] == 10 else (201, "CAIO")
                return [{"codigo": cod, "servidor": nome, "cnpj": CPF_MASCARADO, "regime": "ELETIVOS",
                         "valor": 10000.0}]
            raise AssertionError(f"pediu cargo que não é de mandato: {params}")
        if caminho == "pessoal/folha/detalhamento":
            cod, ano, mes = params["codigo"], params["exercicio"], params["mes"]
            if cod == 100:   # os 12 meses até o mês pedido; em dezembro, também o 13º
                out = []
                for a, m in cittaweb._meses_para_tras(date(ano, mes, 1), 12):
                    if m == 12:
                        out.append(_det(f"{a}-12", 19000.0, "GRATIFICAÇÃO NATALINA"))
                    if f"{a}-{m:02d}" <= self.pago_ate:
                        out.append(_det(f"{a}-{m:02d}", 20000.0 + m if a == 2026 else 19000.0))
                return out
            if cod == 200:
                return [_det("2026-10", 10000.0)]
            if cod == 201:   # em setembro só recebeu férias
                return [_det("2026-09", 3000.0, "FÉRIAS")]
        raise AssertionError(f"chamada inesperada: {caminho} {params}")


ORGAO = {"ibge": "4303558", "uf": "RS", "municipio": "Camargo", "orgao": "prefeitura",
         "link": "https://camargo.cittaweb.com.br/citta/#/transparencia/pessoal/folhaFuncao/folhaDetalhamento"}
HOJE = date(2026, 12, 5)


class Unidade(unittest.TestCase):
    def test_escolhe_camara_e_prefeitura(self):
        self.assertEqual(cittaweb.escolher_unidade(UNIDADES, "camara")["chave"], 2)
        self.assertEqual(cittaweb.escolher_unidade(UNIDADES, "prefeitura")["chave"], 1)

    def test_portal_de_uma_unidade_so(self):
        u = [{"chave": 1, "descricao": "CÂMARA MUNICIPAL DE MONTENEGRO"}]
        self.assertEqual(cittaweb.escolher_unidade(u, "camara")["chave"], 1)
        u = [{"chave": 1, "descricao": "PREF. MUNIC. STO ANTONIO PALMA"}]
        self.assertEqual(cittaweb.escolher_unidade(u, "prefeitura")["chave"], 1)

    def test_camara_ausente(self):
        u = [{"chave": 1, "descricao": "PREFEITURA DE CASEIROS"}, {"chave": 3, "descricao": "FAPS-FUNDO APOSENT."}]
        with self.assertRaises(SemConsulta):
            cittaweb.escolher_unidade(u, "camara")

    def test_link(self):
        self.assertEqual(cittaweb.ler_link(ORGAO["link"]), "camargo.cittaweb.com.br")
        with self.assertRaises(SemConsulta):
            cittaweb.ler_link("https://www.camargo.rs.gov.br/")


class Coletar(unittest.TestCase):
    def test_coleta_meses_publicados(self):
        c = CittaFalso()
        linhas, resumo = cittaweb.coletar(ORGAO, 2, c, hoje=HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        self.assertIn("unidade 1", resumo["consulta"])
        self.assertEqual([(x.nome, x.mandato, x.competencia, x.bruto, x.liquido, x.situacao) for x in linhas], [
            ("ANA PREFEITA", "prefeito", "2026-10", 20010.0, 19910.0, "ELETIVOS"),
            ("BIA", "vice-prefeito", "2026-10", 10000.0, 9900.0, "ELETIVOS"),
            ("ANA PREFEITA", "prefeito", "2026-09", 20009.0, 19909.0, "ELETIVOS"),
            ("CAIO", "vice-prefeito", "2026-09", 3000.0, 2900.0, "ELETIVOS; FÉRIAS"),
        ])
        # a prefeita tem um só detalhamento: o pedido de outubro já traz setembro
        dets = [p for p in c.pedidos if p[0] == "pessoal/folha/detalhamento"]
        self.assertEqual([p[1]["codigo"] for p in dets], [100, 200, 201])
        # só pede a folha da unidade da prefeitura
        self.assertTrue(all(p[1].get("unidadeGestora", 1) == 1 for p in c.pedidos))
        self.assertNotIn(CPF_MASCARADO, json.dumps([asdict(x) for x in linhas]))
        self.assertEqual(linhas[0].fonte, "https://camargo.cittaweb.com.br/citta/#/transparencia/pessoal/folhaFuncao")

    def test_13_fica_de_fora(self):
        linhas, _ = cittaweb.coletar(ORGAO, 1, CittaFalso(publicados=[(2025, 12)]), hoje=HOJE)
        self.assertEqual([(x.nome, x.competencia, x.bruto) for x in linhas if x.mandato == "prefeito"],
                         [("ANA PREFEITA", "2025-12", 19000.0)])

    def test_detalhamento_que_nao_cobre_o_mes_pede_de_novo(self):
        c = CittaFalso(publicados=[(2026, 10), (2025, 12), (2025, 9)])
        linhas, _ = cittaweb.coletar(ORGAO, 3, c, hoje=HOJE)
        prefeita = [(x.competencia, x.bruto) for x in linhas if x.mandato == "prefeito"]
        self.assertEqual(prefeita, [("2026-10", 20010.0), ("2025-12", 19000.0), ("2025-09", 19000.0)])
        dets = [(p[1]["codigo"], p[1]["mes"]) for p in c.pedidos if p[0] == "pessoal/folha/detalhamento"]
        self.assertIn((100, 9), dets)          # set/2025 não vinha no pedido de out/2026
        self.assertNotIn((100, 12), dets)      # dez/2025 vinha

    def test_mes_listado_sem_pagamento_nao_conta(self):
        # dez/2026 só tem o 13º adiantado e nov/2026 nada: os dois ficam de fora
        c = CittaFalso(publicados=[(2026, 12), (2026, 11), (2026, 10), (2026, 9)], pago_ate="2026-10")
        linhas, resumo = cittaweb.coletar(ORGAO, 2, c, hoje=HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-09", "2026-10"])

    def test_mes_sem_eleitos_na_lista_nao_conta(self):
        class SoMotorista(CittaFalso):
            def api(self, caminho, **params):
                r = super().api(caminho, **params)
                if caminho == "pessoal/folha/funcoes" and params["mes"] == 12:
                    r = [f for f in r if f["descricao"] == "MOTORISTA"]
                return r

        _, resumo = cittaweb.coletar(ORGAO, 2, SoMotorista(publicados=[(2026, 12), (2026, 10), (2026, 9)]), hoje=HOJE)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))

    def test_sem_folha_publicada(self):
        with self.assertRaises(SemConsulta):
            cittaweb.coletar(ORGAO, 12, CittaFalso(publicados=[]), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
