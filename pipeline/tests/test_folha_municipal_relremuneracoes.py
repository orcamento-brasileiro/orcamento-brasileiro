"""Testes do robô do "Relatório de Remunerações" (Câmara de Paraguaçu Paulista), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_relremuneracoes
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import relremuneracoes as rr

HOJE = date.today()
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
CAM = {"ibge": "3535507", "uf": "SP", "municipio": "Paraguaçu Paulista", "orgao": "camara",
       "empresa": "rel-remuneracoes",
       "link": "https://www.paraguacupaulista.sp.leg.br/index.php/transparencia/remuneracoes-servidores"}
PDF = """Folha Pagamento Agosto/2026
Status do Agente Público Cargo Categoria Divisão Data Vencimento Vantagens fixas Pagamentos eventuais (+) Desconto
1 Ativo Amauri Carlos Caboclo Vereador Político Plenário 01/01/2025 7.264,25 0,00 0,00 '-' 818,49 852,43 0,00 0,00 5.593,33
4 Ativo Daniela Abdalla Paiva Lúcio Assistente Parlamentar Efetivo Depto. Legislativo 02/03/2010 11.255,04 10.879,85 0,00 '-' 3.010,00 4.278,64 72,14 0,00 14.774,11
8 Ativo Fábio Fernando Siqueira dos Santos Presidente Político Plenário 01/01/2025 8.455,86 0,00 100,00 (1) 985,32 1.093,53 0,00 0,00 6.377,01"""


def linha(i, ano, mes, arq):
    return (f'<span id="id_sc_field_assunto_{i}">Folha de Pagamento {mes}/{ano}</span></TD><TD>'
            f"<a href=\"javascript:nm_gp_submit5('http://sapl.paraguacupaulista.sp.leg.br/media/sapl/private/"
            f"documentoadministrativo/1/{arq}', '/relatorios_sapl31/rel_remuneracoes/', 'x')\">")


class SessaoFalsa:
    def __init__(self, grade):
        self.grade, self.urls = grade, []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if url.endswith(rr.GRADE):
            return 200, "text/html", self.grade.encode()
        return 200, "application/pdf", PDF.encode()


class TestRelRemuneracoes(unittest.TestCase):
    def test_ler_so_os_politicos(self):
        r = rr.ler(PDF)
        self.assertEqual(len(r), 3)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r if x["nome"]],
                         [("Amauri Carlos Caboclo", "Vereador", 7264.25, 5593.33),
                          ("Fábio Fernando Siqueira dos Santos", "VEREADOR (Presidente)", 8555.86, 6377.01)])
        self.assertNotIn("2025", str(r))

    def test_coletar(self):
        grade = linha(1, HOJE.year, MESES[HOJE.month - 1], "a.pdf") + linha(2, HOJE.year - 1, "13º Salário", "b.pdf")
        s = SessaoFalsa(grade)
        linhas, resumo = rr.coletar(CAM, 1, s, ler_pdf=lambda b: b.decode())
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas),
                         [("Amauri Carlos Caboclo", "vereador"), ("Fábio Fernando Siqueira dos Santos", "vereador")])
        self.assertTrue(s.urls[1].startswith("https://sapl."))   # o http:// do SAPL não responde
        self.assertFalse(any(u.endswith("b.pdf") for u in s.urls))
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
