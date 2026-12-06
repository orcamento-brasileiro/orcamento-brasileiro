"""Robôs de PDF e listas de Câmaras do Piauí e da Prefeitura de Luís Domingues (lote E2), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import cidadaopi as cp
from orcamento_pipeline.folha_municipal.robos import listaservidores as ls
from orcamento_pipeline.folha_municipal.robos import luisdomingues as ld

HOJE = date(2026, 12, 6)

PDF_B = """CAMARA MUNICIPAL DE PARNAGUA Mês/Ano
AV MARQUES DE PARANAGUA, SN, CENTRO. PARNAGUA-PI 05/2026
Folha de Pagamento 18/05/2026 16:35:03
Data Pagamento: 18/05/2026 - Folha Mensal
Matrícula Nome do Trabalhador Admissão Cargo
7-1 CARLOS SEBASTIAO DE MELO PEREIRA 01/01/2017 0001 - VEREADOR PRESIDENTE
P 899 SUBSIDIO 30.00D 9.000,00 D 010 CONSIGNADO SICOOB 15/44 1.759,11
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 9.000,00 9.000,00 9.000,00 4.041,73 4.958,27
Matrícula Nome do Trabalhador Admissão Cargo
9-1 JOSE ASSESSOR 01/01/2025 0007 - ASSESSOR
Base FGTS Valor FGTS Base Prev. Base IRRF Proventos Descontos Líquido
0,00 0,00 1.621,00 1.621,00 1.621,00 121,57 1.499,43"""

PDF_A = """CAMARA MUNICIPAL DE PALMEIRA DO PIAUI
JULHO/2026 Folha de Pagamento Analítica (Mensal) Página: 1 / 4
PAULINO JOSE CAZUZA ALMEIDA DA LUZ AMOBRAINMCO F IDLOH BOR EASIL AG: 1 C/C: 2 VEREADOR
ADM: 01/01/2025 VEREADOR CPF: 000.000.000-00 SAL: 4.500,00 ATIVO
0001 SALARIO MENSAL 31 4.500,00 5001 INSS 14.00 431,50
9003 TOTAL DE PROVENTOS 4.500,00
9005 LIQUIDO A RECEBER 4.068,50
ROMULO OLIVEIRA PESSOA BANCO DO BRASIL AG: 1 C/C: 2 VEREADOR
ADM: 01/01/2017 VEREADOR - MEMBRO MESA CPF: 000.000.000-00 SAL: 4.500,00 ATIVO
2001 GRATIFICAÇÃO MESA DIRETORA 1.575,00 5010 PENSAO DE ALIMENTOS 100.00 1.621,00
9003 TOTAL DE PROVENTOS 6.075,00
9005 LIQUIDO A RECEBER 4.022,50"""

LISTA = ('<select name="ano"><option value="2026" selected>2026</option><option value="2025">2025</option></select>'
         '<table><thead><tr><th>Mês/Ano</th><th>Total</th><th></th></tr></thead><tbody>'
         '<tr><td><div>Março/2026</div></td><td>15</td><td><a href="https://x.pi.leg.br/uploads/1/2026-04-CM Folhaº.pdf">'
         'Detalhes</a></td></tr></tbody></table>')


class TestCidadaoPI(unittest.TestCase):
    def test_lista_e_mes_do_pdf(self):
        self.assertEqual(cp.lista(LISTA, "https://x.pi.leg.br/cidadao/folhapagamento"),
                         [(2026, 3, "https://x.pi.leg.br/uploads/1/2026-04-CM%20Folha%C2%BA.pdf")])
        self.assertEqual(cp.anos(LISTA), [2026, 2025])
        self.assertEqual(cp.competencia(PDF_B), (2026, 5))
        self.assertEqual(cp.competencia(PDF_A), (2026, 7))
        self.assertTrue(cp.mensal(PDF_B) and cp.mensal(PDF_A))
        self.assertFalse(cp.mensal(PDF_B.replace("Folha Mensal", "13º Salário")))

    def test_ler_relatorio_b(self):
        self.assertEqual(cp.ler(PDF_B), [
            {"nome": "CARLOS SEBASTIAO DE MELO PEREIRA", "cargo": "VEREADOR PRESIDENTE", "bruto": "9.000,00",
             "liquido": "4.958,27"},
            {"nome": "JOSE ASSESSOR", "cargo": "ASSESSOR", "bruto": "1.621,00", "liquido": "1.499,43"}])

    def test_ler_relatorio_a_com_nome_embaralhado(self):
        regs = cp.ler(PDF_A, ["PAULINO JOSE CAZUZA ALMEIDA DA LUZ"])
        self.assertEqual(regs, [
            {"nome": "PAULINO JOSE CAZUZA ALMEIDA DA LUZ", "cargo": "VEREADOR", "bruto": "4.500,00",
             "liquido": "4.068,50"},
            {"nome": "ROMULO OLIVEIRA PESSOA", "cargo": "VEREADOR - MEMBRO MESA", "bruto": "6.075,00",
             "liquido": "4.022,50"}])

    def test_coletar_usa_o_mes_do_pdf(self):
        class S:
            def texto(self, url, form=None, **kw):
                return LISTA if "ano=2026" in url or "?" not in url else LISTA.replace("<tbody>", "<tbody></tbody>")

            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                return 200, "application/pdf", b"%PDF-1.4"
        orgao = {"uf": "PI", "municipio": "Parnaguá", "orgao": "camara", "ibge": "2207603",
                 "link": "https://x.pi.leg.br/cidadao/folhapagamento"}
        with mock.patch.object(cp, "texto_pdf", return_value=PDF_B), \
                mock.patch.object(cp, "eleitos_2024", return_value=[]):
            linhas, resumo = cp.coletar(orgao, 12, S(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-05", "CARLOS SEBASTIAO DE MELO PEREIRA", 9000.0, 4958.27)])
        self.assertEqual(resumo["ultimo_mes"], "2026-05")


class TestListaServidores(unittest.TestCase):
    def test_ler_mistura_utf8_e_latin1(self):
        corpo = ("<table><tr><th>CPF</th><th>Nome</th><th>Lotação</th><th>Função</th><th>Valor Bruto R$</th>"
                 "<th>Valor de Descontos R$</th><th>Valor Líquido R$</th></tr>\n").encode("utf-8")
        corpo += ("<tr><td>000.000.000-00</td><td>EDUARDO COÊLHO MENDES</td><td>CAMARA</td><td>VEREADOR</td>"
                  "<td>4.400,00</td><td>1.503,00</td><td>2.897,05</td></tr>\n").encode("latin-1")
        corpo += b"<tr><td></td><td></td><td></td><td></td><td>48.340,08</td><td>7.656,00</td><td>40.689,25</td></tr>"
        self.assertEqual(ls.ler(ls.decodificar(corpo)), [
            {"nome": "EDUARDO COÊLHO MENDES", "cargo": "VEREADOR", "bruto": "4.400,00", "liquido": "2.897,05"}])

    def test_base(self):
        self.assertEqual(ls.base("https://belavista.pi.leg.br/index.php/transparencia/servidores/folha-de-pagamento"),
                         "https://belavista.pi.leg.br/listaservidores/")


class TestLuisDomingues(unittest.TestCase):
    def test_meses_e_linhas(self):
        dados = [["2026", "Prefeitura Municipal", "Abril", "30/04/26", "1-FOLHA ABRIL 2026.pdf"],
                 ["2026", "Prefeitura Municipal", "Marco", "31/03/26", "2-FOLHA MARÇO 2026.pdf"]]
        self.assertEqual(ld.meses_publicados(dados), {(2026, 4): "1-FOLHA ABRIL 2026.pdf",
                                                      (2026, 3): "2-FOLHA MARÇO 2026.pdf"})
        texto = ("469-2 01/01/2017 000******000 EMANUEL IZAQUE OLIVEIRA CIRINO SPARNETFAERITIOA SPARNETFAERITIOA FPM "
                 "eletivo 40,00 12.000,00 3.107,62 8.892,38\n"
                 "45-1 02/01/2002 000******000 GIBSON JAIR BRAGA QUEIROZ TECNICO DE TECNICO DE FPM Efetivos 30,00 "
                 "5.861,68 0,00 5.861,68\n"
                 "1020-2 01/01/2025 000******000 GIBSON JAIR BRAGA QUEIROZ JUNIOR EVFICEET IPVROEFEITO FPM eletivo "
                 "40,00 6.000,00 0,00 6.000,00")
        eleitos = [("PREFEITO", "EMANUEL IZAQUE OLIVEIRA CIRINO"), ("VICE-PREFEITO", "GIBSON JAIR BRAGA QUEIROZ JUNIOR")]
        self.assertEqual([(r["nome"], r["bruto"], r["liquido"]) for r in ld.ler(texto, eleitos)],
                         [("EMANUEL IZAQUE OLIVEIRA CIRINO", "12.000,00", "8.892,38"),
                          ("GIBSON JAIR BRAGA QUEIROZ JUNIOR", "6.000,00", "6.000,00")])


if __name__ == "__main__":
    unittest.main()
