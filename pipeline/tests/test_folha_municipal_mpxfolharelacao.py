"""Testes do robô da folha da MPX juntada à relação nominal (Prefeitura de Serra Nova Dourada), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_mpxfolharelacao
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import mpxfolharelacao as mx

HOJE = date.today()
R = "https://transparencia.serranovadourada.mt.gov.br/"
PREF = {"ibge": "5107875", "uf": "MT", "municipio": "Serra Nova Dourada", "orgao": "prefeitura",
        "empresa": "mpx-folha-relacao", "link": R + "Gestao-de-pessoas/Folha-de-pagamento/"}
NOMES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def item(titulo, pdf, data=f"{HOJE.day:02d}/{HOJE.month:02d}/{HOJE.year}"):
    return (f'<section class=" box-txt"> <b>Data:</b> {data} </section> <section class=" box-txt"> <b>Titulo:</b> '
            f'{titulo} </section> <a class="item-download" href="fotos_downloads/{pdf}.pdf">Visualizar</a>')


FOLHA = f"""Prefeitura Municipal de Serra Nova Dourada Mês/Ano
BRASIL, 142, CENTRO. Serra Nova Dourada-MT {HOJE.month:02d}/{HOJE.year}
Matrícula Nome Proventos Descontos Líquido Banco/Agência/Conta Status
987-1 ELSON FARIAS DE SOUSA 30.799,93 21.335,46 9.464,47 /-/-
471-2 ADAO BATISTA RAMOS 48,62 48,62 0,00 /-/-"""
RELACAO = """MatrículaNome Nome Cargo Atual Vlr.Sal.Atual
471 ADAO BATISTA RAMOS GUARDA/VIGIA 1.167,45
987 ELSON FARIAS DE SOUSA PREFEITO 20.999,93"""


class SessaoFalsa:
    def pedir(self, url, **kw):
        if url.endswith("/Folha-de-pagamento/"):
            return 200, "text/html", item(f"FOLHA DE {NOMES[HOJE.month - 1]}", "658").encode()
        if url.endswith("/Relacao-nominal-dos-servidores/"):
            return 200, "text/html", item(f"RELAÇÃO DE SERVIDORES DE {NOMES[HOJE.month - 1]}", "597").encode()
        if url.endswith("658.pdf"):
            return 200, "application/pdf", FOLHA.encode()
        return 200, "application/pdf", RELACAO.encode()


class TestMpxFolhaRelacao(unittest.TestCase):
    def test_ano_do_titulo(self):
        self.assertEqual(mx.itens(item("FOLHA DE DEZEMBRO", "1", "05/01/2026"), R),
                         [(2025, 12, R + "fotos_downloads/1.pdf")])

    def test_juntar(self):
        self.assertEqual(mx.ler_folha(FOLHA, mx.cargos(RELACAO)),
                         [{"nome": "ELSON FARIAS DE SOUSA", "cargo": "PREFEITO", "bruto": "30.799,93",
                           "liquido": "9.464,47"}, {"nome": "", "cargo": ""}])

    def test_coletar(self):
        linhas, resumo = mx.coletar(PREF, 1, SessaoFalsa(), ler_pdf=lambda b: b.decode())
        self.assertEqual([(x.nome, x.mandato, x.liquido) for x in linhas], [("ELSON FARIAS DE SOUSA", "prefeito", 9464.47)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
