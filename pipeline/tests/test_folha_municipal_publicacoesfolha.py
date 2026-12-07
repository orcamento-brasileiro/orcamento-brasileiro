"""Testes do robô da folha em PDF nas publicações do portal (Prefeitura de Seropédica), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_publicacoesfolha
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import publicacoesfolha as pf

HOJE = date.today()
B = "https://transparencia.seropedica.rj.gov.br/"
PREF = {"ibge": "3305554", "uf": "RJ", "municipio": "Seropédica", "orgao": "prefeitura", "empresa": "publicacoes-folha",
        "link": B + "publicacoes?cat=150&ta=3"}
NOMES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
LISTA = ("<a class='card-clean' href='publicacoes.php?id=1'><strong>FOLHA DE PAGAMENTO</strong></a>"
         f"<a class='card-clean' href='publicacoes.php?id=3953'><strong>FOLHA DE PAGAMENTO {HOJE.year}</strong><span>"
         f" 28/05/2026 · FOLHA DE PAGAMENTO - {NOMES[HOJE.month - 1]} DE {HOJE.year}</span></a>")
M = pf.MESES[HOJE.month - 1]
PDF = (f"LUCAS DUTRA DOS SANTOS 17740 ATIVO 01/01/2021 PREFEITO PREFEITO AGENTE POLÍTICOGABINETE DO PREFEITO R$ "
       f"20.000,00 R$ 11.190,04 R$ 8.809,96{M} {HOJE.year}Normal\n"
       f"ADAIL DE OLIVEIRA 3481 ATIVO 27/12/2004 EFE - AJUDANTE GERAL EFETIVO SECRETARIA DE FAZENDA R$ 2.613,62 R$ "
       f"1.581,60 R$ 1.032,02{M} {HOJE.year}Normal\n"
       f"VANDREA DOS SANTOS STEFFAN 17478 ATIVO 01/01/2021 VICE-PREFEITO VICE-PREFEITO AGENTE POLÍTICO R$ 18.000,00 "
       f"R$ 4.757,62 R$ 13.242,38{M} {HOJE.year}Rescisao")


class SessaoFalsa:
    def pedir(self, url, **kw):
        if url.endswith(".pdf"):
            return 200, "application/pdf", PDF.encode()
        if "publicacoes.php?id=3953" in url:
            return 200, "text/html", b"<a href='arquivos/3953/FOLHA_DE_PAGAMENTO__2026_0000001.pdf'>PDF</a>"
        return 200, "text/html", LISTA.encode()


class TestPublicacoesFolha(unittest.TestCase):
    def test_cartoes_sem_pegar_o_vizinho(self):
        self.assertEqual(pf.cartoes(LISTA), {(HOJE.year, HOJE.month): "publicacoes.php?id=3953"})

    def test_ler_so_folha_normal(self):
        r = [x for x in pf.ler(PDF) if x["nome"]]
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("LUCAS DUTRA DOS SANTOS", "PREFEITO", "20.000,00", "8.809,96")])

    def test_coletar(self):
        linhas, resumo = pf.coletar(PREF, 1, SessaoFalsa(), ler_pdf=lambda b: b.decode())
        self.assertEqual([(x.nome, x.mandato, x.liquido) for x in linhas], [("LUCAS DUTRA DOS SANTOS", "prefeito", 8809.96)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")

    def test_pdf_quebrado_vira_mes_vazio(self):
        def quebra(b):
            raise ValueError("Unexpected EOF")
        with self.assertRaises(Exception):   # sem nenhum mês publicado, percorrer acusa
            pf.coletar(PREF, 1, SessaoFalsa(), ler_pdf=quebra)


if __name__ == "__main__":
    unittest.main()
