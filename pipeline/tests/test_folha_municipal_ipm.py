"""Robô da IPM/Atende.Net sem rede: as funções puras (URL, meses e leitura da resposta do `processaDados`).

    uv run python -m unittest tests.test_folha_municipal_ipm
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.robos import ipm

ORGAO = {
    "uf": "MG", "municipio": "Bom Despacho", "orgao": "prefeitura", "ibge": "3107406", "empresa": "ipm",
    "link": "https://bomdespacho.atende.net/transparencia/item/relacao-funcionario-x-salario#conteudo",
}
DADOS = {
    "total": 4,
    "dados": [
        {"valor": {"cardescricao": "PREFEITO", "uninomerazao": "FULANO", "provento": "18.000,00",
                   "liquido": "13.000,50", "PeriodoFolha.odoMesAno": "202611"}},
        {"valor": {"cardescricao": "VEREADORA PRESIDENTE", "uninomerazao": "BELTRANA", "provento": "8.000,00",
                   "liquido": "6.000,00", "odomesano": "202611"}},
        {"valor": {"cardescricao": "ASSESSOR DE VEREADOR", "uninomerazao": "CAIO", "provento": "3.000,00"}},
        {"valor": {"cardescricao": "MOTORISTA DO VICE-PREFEITO", "uninomerazao": "DUDA", "provento": "2.000,00"}},
    ],
}


class Ipm(unittest.TestCase):
    def test_url_do_relatorio(self):
        self.assertEqual(ipm.url_do_relatorio(ORGAO["link"]),
                         "https://bomdespacho.atende.net/transparencia/item/relacao-funcionario-x-salario")
        self.assertEqual(ipm.url_do_relatorio(
            "https://campobelo.atende.net/transparencia/item/detalhamento-de-despesas-com-pessoal#conteudo"),
            "https://campobelo.atende.net/transparencia/item/relacao-funcionario-x-salario")

    def test_meses_mais_recentes(self):
        textos = ["11/2026", "10/2026", "09/2026", "01/2026", "lixo", ""]
        self.assertEqual(ipm.meses_mais_recentes(textos, 2), [("11/2026", "2026-11"), ("10/2026", "2026-10")])
        self.assertEqual(ipm.meses_mais_recentes(["12/2025", "01/2026"], 5),
                         [("01/2026", "2026-01"), ("12/2025", "2025-12")])

    def test_so_eleitos(self):
        linhas = ipm.linhas_da_resposta(ORGAO, DADOS, "2026-11", "https://fonte", hoje="2026-12-05")
        self.assertEqual([l.mandato for l in linhas], ["prefeito"])
        self.assertEqual([l.nome for l in linhas], ["FULANO"])
        camara = ipm.linhas_da_resposta(dict(ORGAO, orgao="camara"), DADOS, "2026-11", "https://fonte")
        self.assertEqual([(l.nome, l.mandato) for l in camara], [("BELTRANA", "vereador")])
        self.assertEqual(linhas[0].bruto, 18000.0)
        self.assertEqual(linhas[0].liquido, 13000.5)
        self.assertEqual(linhas[0].competencia, "2026-11")
        self.assertEqual(linhas[0].uf, "MG")
        self.assertEqual(linhas[0].ibge, 3107406)
        self.assertEqual(linhas[0].coletado_em, "2026-12-05")

    def test_num(self):
        self.assertEqual(ipm._num("1.234,56"), 1234.56)
        self.assertEqual(ipm._num("1234.56"), 1234.56)
        self.assertEqual(ipm._num(18000), 18000.0)
        self.assertIsNone(ipm._num(""))
        self.assertIsNone(ipm._num(None))

    def test_resposta_sem_dados_vira_vazio_na_leitura(self):
        self.assertEqual(ipm.linhas_da_resposta(ORGAO, {"retorno": {"msg": "erro"}}, "2026-11", "x"), [])

    def test_salario_bruto_sem_liquido(self):
        # "Salário Bruto" (ex.: Alvorada/RS) só traz `salariobruto`, sem líquido.
        dados = {"dados": [{"valor": {"cardescricao": "PREFEITO", "uninomerazao": "FULANO",
                                      "salariobruto": "28.408,27", "odomesano": "202611"}}]}
        (linha,) = ipm.linhas_da_resposta(ORGAO, dados, "2026-11", "https://fonte")
        self.assertEqual(linha.bruto, 28408.27)
        self.assertIsNone(linha.liquido)

    def test_colunas_de_outros_relatorios(self):
        # "Relação Funcionário x Pagamentos" (Parobé/RS) usa brutototal/liquidototal;
        # "Relação Funcionário x Salário Líquido" (Araquari/SC) usa total_proventos/total_liquido.
        for bruto, liquido in (("brutototal", "liquidototal"), ("total_proventos", "total_liquido")):
            dados = {"dados": [{"valor": {"cardescricao": "VEREADOR", "uninomerazao": "BELTRANA",
                                          bruto: "6.833,20", liquido: "5.381,95"}}]}
            (linha,) = ipm.linhas_da_resposta(dict(ORGAO, orgao="camara"), dados, "2026-11", "https://fonte")
            self.assertEqual(linha.bruto, 6833.2)
            self.assertEqual(linha.liquido, 5381.95)


class FrameFalso:
    def __init__(self, tem_formulario=False):
        self.tem_formulario = tem_formulario

    def query_selector(self, seletor):
        return object() if self.tem_formulario else None


class PageFalsa:
    def __init__(self, corpo="", frames=()):
        self.corpo = corpo
        self.frames = list(frames)

    def evaluate(self, script, *args):
        return self.corpo

    def wait_for_timeout(self, ms):
        pass


class AcharFrame(unittest.TestCase):
    def test_formulario_no_frame(self):
        page = PageFalsa(frames=[FrameFalso(False), FrameFalso(True)])
        self.assertIs(ipm._achar_frame(page, limite=1), page.frames[1])

    def test_pagina_nao_encontrada_nao_espera_60s(self):
        page = PageFalsa("A página não foi encontrada! Desculpe, a página que você procura não existe.")
        with self.assertRaises(ipm._PaginaNaoExiste):
            ipm._achar_frame(page, limite=60)

    def test_sem_formulario_nem_erro_e_transitorio(self):
        page = PageFalsa("carregando...")
        with self.assertRaises(ipm._Transitorio):
            ipm._achar_frame(page, limite=1)


if __name__ == "__main__":
    unittest.main()
