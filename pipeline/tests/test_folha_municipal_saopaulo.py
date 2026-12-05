"""Robô dos portais próprios de São Paulo, sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import saopaulo as sp

ORGAO = {"uf": "SP", "municipio": "São Paulo", "orgao": "prefeitura", "ibge": "3550308"}
BASE = "https://dados.prefeitura.sp.gov.br/dataset/x/resource/{}/download/{}"
PACOTE = {"resources": [
    {"url": BASE.format("a", "mes_ano_folha_202610_criacao_20261023-1.csv"), "created": "2026-11-19T15:02"},
    {"url": BASE.format("b", "mes_ano_folha_202610_criacao_20261023.xlsx"), "created": "2026-11-19T15:00"},
    {"url": BASE.format("c", "mes_ano_folha_202609_criacao_20260924.csv"), "created": "2026-10-01T10:00"},
    {"url": BASE.format("d", "mes_ano_folha_202609_liminar_20261002.csv"), "created": "2026-10-03T10:00"},
    {"url": BASE.format("e", "mes_ano_folha_202506_criacao_24062025-1.xlsx"), "created": "2025-07-01T10:00"},
    {"url": BASE.format("f", "dicionario-de-dados-remuneracao.csv"), "created": "2025-01-01T10:00"},
]}
CAB = "Exceção;Nome completo;Cargo Base;Cargo em Comissão;Remuneração do Mês;Demais Elementos da Remuneração;" \
      "Remuneração Bruta;Unidade"
LINHAS = [CAB,
          ";FULANO ASSESSOR; ;ASSESSOR V;10.361,89;1.001,02;11.362,91;GABINETE DO PREFEITO",
          ";BELTRANO VICE;VICE PREFEITO;;36.741,69;              ;36.741,69;GABINETE DO PREFEITO",
          ";CICLANO PREFEITO;PREFEITO;;40.824,10;              ;40.824,10;GABINETE DO PREFEITO",
          ";JOSE CHEFE; ;CHEFE DE GABINETE DO PREFEITO;24.496,88;625,6;25.122,48;GABINETE DO PREFEITO",
          ";MARIA SUB; ;SUBPREFEITO;30.621,10;625,6;31.246,70;SUBPREFEITURA PERUS"]


class TestArquivos(unittest.TestCase):
    def test_um_arquivo_por_mes_e_formato_o_mais_novo(self):
        pm = sp.arquivos_por_mes(PACOTE)
        self.assertEqual(sorted(pm), ["2025-06", "2026-09", "2026-10"])
        self.assertTrue(pm["2026-09"]["csv"].endswith("liminar_20261002.csv"))
        self.assertEqual(sorted(pm["2026-10"]), ["csv", "xlsx"])
        self.assertEqual(sorted(pm["2025-06"]), ["xlsx"])


class TestLerCsv(unittest.TestCase):
    def ler(self, cod):
        return sp.ler_csv(iter([(x + "\r\n").encode(cod) for x in LINHAS]))

    def test_so_prefeito_e_vice(self):
        for cod in ("cp1252", "cp850", "utf-8"):
            self.assertEqual(self.ler(cod), [("vice-prefeito", "BELTRANO VICE", "VICE PREFEITO", 36741.69),
                                             ("prefeito", "CICLANO PREFEITO", "PREFEITO", 40824.10)], cod)

    def test_colunas_mudaram(self):
        with self.assertRaises(SemConsulta):
            sp.ler_csv(iter([b"Nome;Valor\r\n", b"X;1\r\n"]))


class TestColetar(unittest.TestCase):
    def test_coleta_os_meses_mais_novos(self):
        baixados = []

        def baixar(urls):
            baixados.append(urls)
            return [("prefeito", "CICLANO PREFEITO", "PREFEITO", 40824.1),
                    ("prefeito", "CICLANO PREFEITO", "PREFEITO", 40824.1)]   # repetido no arquivo: uma linha só

        linhas, resumo = sp.coletar(ORGAO, 2, PACOTE, baixar)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "CICLANO PREFEITO", 40824.1, None),
                          ("2026-09", "prefeito", "CICLANO PREFEITO", 40824.1, None)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(len(baixados), 2)
        self.assertEqual({x.empresa for x in linhas}, {"saopaulo"})

    def test_sem_prefeito_em_nenhum_mes(self):
        with self.assertRaises(SemConsulta):
            sp.coletar(ORGAO, 12, PACOTE, lambda urls: [])

    def test_camara_pede_cpf(self):
        with self.assertRaises(SemConsulta) as e:
            sp.coletar({**ORGAO, "orgao": "camara"}, 12, PACOTE, lambda urls: [])
        self.assertIn("CPF", str(e.exception))


if __name__ == "__main__":
    unittest.main()
