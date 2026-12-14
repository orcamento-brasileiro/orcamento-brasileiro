"""Robô dos portais da Syssolution / Eddydata, sem rede: o navegador e o leitor de PDF são trocados por falsos."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import _syssolution_anexos as anexos
from orcamento_pipeline.folha_municipal.robos import syssolution

H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)
LINK = "https://app.restinga.sp.gov.br/transparencia/010000/#/transparencia/folha-pagamento/pesquisa/1/1/2026/TODAS"
CAMARA = {"uf": "SP", "municipio": "Restinga", "orgao": "camara", "ibge": "3542701", "link": LINK,
          "empresa": "syssolution"}
CAB = ("calculo", "data_admissao", "nome", "cargo", "carga_horaria", "departamento", "valor_bruto", "valor_liquido")
PLANILHA = [CAB,
            ("FOLHA", "01/01/2025", "AMARILDO LIZO COSTA", "VEREADOR", "", "CÂMARA MUNICIPAL", "3422.00", "3122.78"),
            ("FOLHA", "01/01/2025", "GISNÉSIO LOPES NAZARÉ", "PRESIDENTE", "", "CÂMARA MUNICIPAL", "3960.00",
             "3596.22"),
            ("13 SALARIO", "01/01/2025", "AMARILDO LIZO COSTA", "VEREADOR", "", "CÂMARA MUNICIPAL", "3422.00",
             "3122.78"),
            ("FOLHA", "01/03/2010", "ANA SECRETARIA", "OFICIAL LEGISLATIVO", "", "CÂMARA MUNICIPAL", "5000.00",
             "4000.00")]

SINTETICO = """UF: MINAS GERAIS 06 nov 2026 12:13
Folha de Pagamento Sintético (Modelo I)
ENTIDADE: CAMARA MUNICIPAL Referência: 10/2026
MATRÍCULA NOME SERVIDOR FUNÇÃO GRUPO/NÍVEL/PADRÃO CONTA CORRENTE PROVENTOS DESCONTOS TOTAL LÍQUIDO
1 ALESSANDRA FABRICIA MARIZ ASSISTENTE ADMINISTRATIVO 1/9/4 0 - 0 19.887,57 4.147,11 15.740,46
81 ANDERSON FERNANDES DA SILVA VEREADOR 2/13/1 0 - 7.273,00 3.240,95 4.032,05
88 THIAGO COSTA E SILVA VEREADOR-PRESIDENTE 2/14/1 0 - 7.273,00 2.149,48 5.123,52
TOTAL DE SERVIDORES: 0021 TOTAIS: 142.129,97 44.567,35 97.562,62
"""
DETALHADO = """UF: MINAS GERAIS Mês/Ano Referência: agosto/2026 FOL1HA: 0001
Detalhamento da Folha de Pagamento de Pessoal (valores em reais)
ADEMAR PEREIRA BARBOSA VENC. VANT. FIXAS PESS. CIVIL FICHA 001VEREADOR 01/01/2025 5.402,80 0,00 0,00 0,00 0,00 0,00 \
5.402,80 1.323,28 557,89 112,70 1.993,87 3.408,93
LAERTE ALVES GOMES VENC. VANT. FIXAS PESS. CIVIL FICHA 001VEREADOR 01/01/2021 5.402,80 0,00 0,00 0,00 0,00 0,00 \
5.402,80 0,00 557,89 27,38 585,27 4.817,53
"""


def xlsx(linhas) -> str:
    import openpyxl
    wb = openpyxl.Workbook()
    for ln in linhas:
        wb.active.append(list(ln))
    fd, caminho = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    wb.save(caminho)
    return caminho


class PortalFalso(syssolution.Portal):
    """O mês anterior tem a planilha; o atual não tem folha."""

    def __init__(self, linhas):
        self.linhas, self.pedidos = linhas, []

    def _planilha(self, ano, mes):
        self.pedidos.append((ano, mes))
        return self.linhas if (ano, mes) == ANT else None


class TestApp(unittest.TestCase):
    def test_endereco(self):
        self.assertEqual(syssolution.endereco(LINK), "https://app.restinga.sp.gov.br/transparencia/010000/")
        self.assertEqual(syssolution.endereco("http://186.249.47.20/transparencia/020000/#/transparencia/portal"),
                         "http://186.249.47.20/transparencia/020000/")
        # Franca (Eddydata): a entidade vem antes de /transparencia/
        self.assertEqual(syssolution.endereco("https://eddydata.franca.sp.gov.br/010000/transparencia/"),
                         "https://eddydata.franca.sp.gov.br/010000/transparencia/")
        self.assertEqual(syssolution.endereco("https://eddydata.franca.sp.gov.br/010000/transparencia/#/transparencia/"
                                              "folha-pagamento/pesquisa/1/11/2026/FOLHA"),
                         "https://eddydata.franca.sp.gov.br/010000/transparencia/")
        with self.assertRaises(SemConsulta):
            syssolution.endereco("https://cmaracai.mg.gov.br/")

    def test_planilha_e_registros(self):
        caminho = xlsx(PLANILHA)
        try:
            linhas = syssolution.planilha(caminho)
        finally:
            os.remove(caminho)
        self.assertEqual(linhas[0]["valor_bruto"], "3422.00")
        regs = syssolution.registros(linhas, "camara")
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in regs], [
            ("AMARILDO LIZO COSTA", "VEREADOR", 3422.0, 3122.78),
            ("GISNÉSIO LOPES NAZARÉ", "PRESIDENTE DA CAMARA (no relatório: PRESIDENTE)", 3960.0, 3596.22)])
        caminho = xlsx([("nome", "cargo"), ("A", "B")])
        try:
            with self.assertRaises(SemConsulta):
                syssolution.planilha(caminho)
        finally:
            os.remove(caminho)

    def test_coleta(self):
        linhas = [dict(zip(CAB, ln)) for ln in PLANILHA[1:]]
        p = PortalFalso(linhas)
        out, resumo = syssolution.coletar(CAMARA, 1, p)
        self.assertEqual([(x.competencia, x.nome) for x in out],
                         [("%d-%02d" % ANT, "AMARILDO LIZO COSTA"), ("%d-%02d" % ANT, "GISNÉSIO LOPES NAZARÉ")])
        self.assertEqual(resumo["consulta"], "https://app.restinga.sp.gov.br/transparencia/010000/#/transparencia/"
                                             "folha-pagamento/pesquisa")

    def test_mes_sem_mandato_conta_como_publicado(self):
        p = PortalFalso([dict(zip(CAB, PLANILHA[4]))])
        out, resumo = syssolution.coletar(CAMARA, 1, p)
        self.assertEqual(out, [])
        self.assertEqual(resumo["meses_publicados"], 1)


class SessaoFalsa:
    def __init__(self, corpos):
        self.corpos = corpos

    def pedir(self, url, *a, **k):
        return (200, "", self.corpos[url]) if url in self.corpos else (404, "", b"")


class TestAnexos(unittest.TestCase):
    def test_e_link(self):
        self.assertTrue(anexos.e_link("https://cmfelixlandia.mg.gov.br/transparencia/1790921346"))
        self.assertFalse(anexos.e_link(LINK))
        self.assertFalse(anexos.e_link("https://cmaracai.mg.gov.br/"))

    def test_itens(self):
        ps = [{"arquivo": 809, "processo": "Registro de Remuneração e Subsídio", "arq_ext": "pdf", "data": "30/10/2026"},
              {"arquivo": 700, "processo": "Primeira Parcela do 13º Salário", "arq_ext": "pdf", "data": "31/07/2026"},
              {"arquivo": 650, "processo": "Demonstrativo de Gasto com Pessoal", "arq_ext": "pdf",
               "data": "30/06/2026"},
              {"arquivo": 100, "processo": "Folha de Pagamento - Fevereiro", "arq_ext": "pdf", "data": "28/02/2019"}]
        self.assertEqual(anexos.itens(ps, hoje=date(2026, 12, 6)), [(809, "Registro de Remuneração e Subsídio")])

    def test_mes_do_pdf(self):
        self.assertEqual(anexos.mes_do_pdf(SINTETICO), (2026, 10))
        self.assertEqual(anexos.mes_do_pdf(DETALHADO), (2026, 8))

    def test_relatorios(self):
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in anexos.ler_pdf(SINTETICO)], [
            ("ANDERSON FERNANDES DA SILVA", "VEREADOR", 7273.0, 4032.05),
            ("THIAGO COSTA E SILVA", "VEREADOR-PRESIDENTE", 7273.0, 5123.52)])
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in anexos.ler_pdf(DETALHADO)], [
            ("ADEMAR PEREIRA BARBOSA", "VEREADOR", 5402.8, 3408.93),
            ("LAERTE ALVES GOMES", "VEREADOR", 5402.8, 4817.53)])
        with self.assertRaises(SemConsulta):
            anexos.ler_pdf("Balancete do mês\n1 2 3")

    def test_coleta_pelos_anexos(self):
        link = "https://cmfelixlandia.mg.gov.br/transparencia/1790921346"
        orgao = {**CAMARA, "uf": "MG", "municipio": "Felixlândia", "link": link}
        texto = SINTETICO.replace("Referência: 10/2026", "Referência: %d/%d" % (ANT[1], ANT[0]))
        url = anexos.CDN.format(cliente="2117", arquivo=809)
        processos = [{"arquivo": 809, "processo": "Registro de Remuneração e Subsídio", "arq_ext": "pdf",
                      "data": "30/%02d/%d" % (ANT[1], ANT[0])}]
        with mock.patch.object(anexos, "_texto_pdf", lambda corpo: texto):
            a = anexos.Anexos(link, SessaoFalsa({url: b"%PDF-1.4"}), lido=("2117", processos))
        out, resumo = syssolution.coletar(orgao, 1, a)
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in out],
                         [("ANDERSON FERNANDES DA SILVA", "vereador", 7273.0),
                          ("THIAGO COSTA E SILVA", "vereador", 7273.0)])
        self.assertEqual(resumo["ultimo_mes"], "%d-%02d" % ANT)


if __name__ == "__main__":
    unittest.main()
