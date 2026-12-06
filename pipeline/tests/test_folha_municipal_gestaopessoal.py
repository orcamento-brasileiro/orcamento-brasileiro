"""Testes do robô da página "Gestão Pessoal" (Câmara de Nova Resende), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_gestaopessoal
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import gestaopessoal as gp

HOJE = date.today()
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
CAM = {"ibge": "3145109", "uf": "MG", "municipio": "Nova Resende", "orgao": "camara", "empresa": "gestaopessoal",
       "link": "https://www.novaresende.cam.mg.gov.br/"}
PDF = """REFERÊNICA NOME CPF SETOR DATA ADMISSÃOCARGA HOR./MENSAL CARGO SUB./VENC. MATRICULA VR. BRUTO VR. LIQUDO
out/26Amilton Jonas Batista ***.111.222-** Corpo Legislativo 01/01/2025 120h/mês VEREADOR 3771,81 84 - - - AG. POL. 0 341,2 0 1578,1 3771,81 1852,51
out/26Cláudio do Carmo Magalhães ***.333.444-** Corpo Legislativo 01/01/2025 120h/mês VER./PRESIDENTE 3771,81 78 - - - AG. POL 0 341,2 0 - 3771,81 3430,61
out/26Valéria Oliveira Violante ***.555.666-** Corpo Legislativo 01/01/2025 120h/mês VEREADORA 3771,81 87 - - - AG. POL. 0 341,2 0 - 3771,81 3430,61
out/26Marcos Roberto Gomes Júnior***.777.888-** Secretaria 02/03/2021 120h/mês SERVIDOR 7670,61 88 - - - COMISSIONADO 0 919,26 981,94 - 7670,61 5887,41"""


def cartao(ano, mes, arq):
    return (f'<div class="card-body"><h5>{mes.upper()} {ano}</h5><p><strong>Tipo:</strong> Folha de Pagamentos</p>'
            f'<p><strong>Ano:</strong> {ano} | <strong>Mês:</strong> {mes}</p><p></p>'
            f'<a href="https://www.novaresende.cam.mg.gov.br/assets/docs/gestaopessoal/{arq}" target="_blank">')


class SessaoFalsa:
    def __init__(self, cartoes):
        self.cartoes, self.pedidos = cartoes, []

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if url.endswith(gp.LISTA):
            return 200, "text/html", ("".join(self.cartoes) if form["page"] == 1 else "").encode()
        return 200, "application/pdf", PDF.encode()


class TestGestaoPessoal(unittest.TestCase):
    def test_ler_sem_cpf_nem_admissao(self):
        r = gp.ler(PDF)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("Amilton Jonas Batista", "VEREADOR", "3771,81", "1852,51"),
                          ("Cláudio do Carmo Magalhães", "VEREADOR PRESIDENTE", "3771,81", "3430,61"),
                          ("Valéria Oliveira Violante", "VEREADORA", "3771,81", "3430,61"),
                          ("Marcos Roberto Gomes Júnior", "SERVIDOR", "7670,61", "5887,41")])
        self.assertNotIn("***", str(r))
        self.assertNotIn("2025", str(r))

    def test_coletar(self):
        s = SessaoFalsa([cartao(HOJE.year, MESES[HOJE.month - 1], "a.pdf"), cartao(HOJE.year - 1, "13º", "b.pdf")])
        linhas, resumo = gp.coletar(CAM, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto) for x in linhas),
                         [("Amilton Jonas Batista", "vereador", 3771.81),
                          ("Cláudio do Carmo Magalhães", "vereador", 3771.81),
                          ("Valéria Oliveira Violante", "vereador", 3771.81)])
        self.assertFalse(any(u.endswith("b.pdf") for u, _ in s.pedidos))   # o 13º não é lido
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
