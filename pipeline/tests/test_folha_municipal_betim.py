"""Robô de Betim (planilhas da Prefeitura e PDFs da Câmara), sem rede."""

from __future__ import annotations

import io
import json
import unittest
from datetime import date

import openpyxl

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import betim as bt

PREF = {"uf": "MG", "municipio": "Betim", "orgao": "prefeitura", "ibge": "3106705", "link": ""}
CAM = {**PREF, "orgao": "camara"}
HOJE = date(2026, 12, 5)
DOCS = "https://sistemas.betim.mg.gov.br/transparencia/docs/remuneracao/"
ABAS = {"Abas": [
    {"ServicoAbaLink": "remuneracao-pmb", "ServicoAbaConteudoEstatico":
        f'<a href="{DOCS}remuneracao_outubro_2026.pdf">PDF</a><a href="{DOCS}remuneracao_outubro_2026.xlsx">XLSX</a>'
        f'<a href="{DOCS}remuneracao_março_2026.xlsx">XLSX</a>'},
    {"ServicoAbaLink": "remuneracao-saae", "ServicoAbaConteudoEstatico": f'<a href="{DOCS}outro_novembro_2026.xlsx">'}]}


def planilha() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["PREFEITURA MUNICIPAL DE BETIM - REMUNERAÇÃO"])
    ws.append(["Matrícula", "Nome", "Função", "Lotação", "Total Rend.\nBrutos", "Previdência", "Rend. Líquido. Total"])
    ws.append([111, "HERON DOMINGUES GUIMARAES", "PREFEITO MUNICIPAL", "GABINETE", 37128.03, None, None])
    ws.append([None, None, None, None, None, -4000.0, 27110.20])
    ws.append([112, "FULANO DE TAL", "ASSESSOR", "SEC", 9000.0, None, None])
    ws.append([None, None, None, None, None, -800.0, 7000.0])
    ws.append([113, "CLEUSA BERNADETH LARA CORREA", "VICE-PREFEITO MUNICIPAL", "GABINETE", 24751.61, None, 18137.30])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def planilha_titulos_em_cima() -> bytes:
    """Como a de 01/2026: os títulos dos valores ficam na linha acima da de Matrícula/Nome/Função."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([None, None, None, None, "Total Rend. Brutos (9)", None, "Rend. Líquido. Total (15)", None, None,
               "Indenizações (16)"])
    ws.append(["Matrícula (1)", "Nome", "Função", "Lotação", None, None, None, None, None, None])
    # o líquido cai uma coluna à direita do título (célula mesclada), e na segunda linha da pessoa
    ws.append([111, "HERON DOMINGUES GUIMARAES", "PREFEITO MUNICIPAL", "GABINETE", 37128.03, None, None, None, None,
               0])
    ws.append([None, None, None, None, None, None, None, 27110.20, None, None])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


class SessaoPMB:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        assert url == bt.ABAS
        return json.dumps(ABAS)

    def pedir(self, url, form=None, **kw):
        self.urls.append(url)
        return 200, "application/vnd.openxmlformats", planilha()


def pdf_linha(mat, nome, cargo, vinc, valores, tipo):
    return f"{mat} {nome} 01/01/2025 {cargo} - {vinc} GABINETE PARLAMENTAR A {' '.join(valores)} {tipo}"


PROVENTOS = ["20.729,84"] + ["0,00"] * 13
DESCONTOS = ["-2.280,28", "-3.000,00"] + ["0,00"] * 4


class TestBetim(unittest.TestCase):
    def test_arquivos_da_aba_pmb(self):
        self.assertEqual(bt.arquivos_pmb(ABAS), {(2026, 10): DOCS + "remuneracao_outubro_2026.xlsx",
                                                 (2026, 3): DOCS + "remuneracao_março_2026.xlsx"})

    def test_planilha_junta_as_duas_linhas(self):
        regs = bt.ler_xlsx_pmb(planilha())
        self.assertEqual(regs[0], {"nome": "HERON DOMINGUES GUIMARAES", "cargo": "PREFEITO MUNICIPAL",
                                   "bruto": 37128.03, "liquido": 27110.2})
        self.assertEqual(len(regs), 3)

    def test_planilha_com_titulos_em_duas_linhas(self):
        self.assertEqual(bt.ler_xlsx_pmb(planilha_titulos_em_cima()),
                         [{"nome": "HERON DOMINGUES GUIMARAES", "cargo": "PREFEITO MUNICIPAL", "bruto": 37128.03,
                           "liquido": 27110.2}])

    def test_prefeitura(self):
        s = SessaoPMB()
        linhas, resumo = bt.coletar(PREF, 1, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "HERON DOMINGUES GUIMARAES", 37128.03, 27110.2),
                          ("2026-10", "vice-prefeito", "CLEUSA BERNADETH LARA CORREA", 24751.61, 18137.3)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(s.urls, [DOCS + "remuneracao_outubro_2026.xlsx"])

    def test_pdf_da_camara_so_folha_normal(self):
        pagina = "\n".join([
            "Matrícula Nome Admissão Cargo ...",
            pdf_linha("00123", "EDSON LEONARDO", "Vereador", "AP", PROVENTOS + DESCONTOS, 1),
            pdf_linha("00123", "EDSON LEONARDO", "Vereador", "AP", PROVENTOS + DESCONTOS, 4),
            pdf_linha("00124", "ADELIO CARLOS", "Vereador", "AP", ["19742,7"] + ["0,00"] * 13 + DESCONTOS, 1),
            pdf_linha("00456", "MARIA ASSESSORA", "Assessor Parlamentar", "C", PROVENTOS + DESCONTOS, 1),
        ])
        self.assertEqual(bt.ler_pdf_camara([pagina]),
                         [{"nome": "EDSON LEONARDO", "cargo": "Vereador", "bruto": 20729.84, "liquido": 15449.56},
                          {"nome": "ADELIO CARLOS", "cargo": "Vereador", "bruto": 19742.7, "liquido": 14462.42},
                          {"nome": "MARIA ASSESSORA", "cargo": "Assessor Parlamentar", "bruto": 20729.84,
                           "liquido": 15449.56}])

    def test_camara_mes_sem_pdf(self):
        class Sessao404:
            def pedir(self, url, form=None, **kw):
                return 404, "text/html", b"<html>nao achado</html>"
        with self.assertRaises(SemConsulta):   # nenhum mês publicado
            bt.coletar(CAM, 12, Sessao404(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
