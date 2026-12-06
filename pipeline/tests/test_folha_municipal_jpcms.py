"""Testes do robô da JP CMS (Alagoas: arquivos de folha por mês), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_jpcms
"""

from __future__ import annotations

import io
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import jpcms

HOJE = date.today()
MES = f"{HOJE.month:02d}/{HOJE.year}"
CAMARA = {"ibge": "2704609", "uf": "AL", "municipio": "Limoeiro de Anadia", "orgao": "camara",
          "empresa": "outra:jpcms.com.br", "link": "https://jpcms.com.br/x",
          "site": "https://www.camaralimoeirodeanadia.al.gov.br/"}
RAIZ = "https://www.camaralimoeirodeanadia.al.gov.br"

LISTA = f"""<table>
<tr><td>Folha</td><td>Folha de pagamento</td><td>01/08/2026</td><td>{MES}</td>
    <td><a href="/arquivo/5/12/999/xls">XLS</a> <a href="/arquivo/5/12/999/csv">CSV</a></td></tr>
<tr><td>Folha</td><td>Folha do 13º salário</td><td>20/12/2025</td><td>12/2025</td>
    <td><a href="/arquivo/5/12/998/csv">CSV</a></td></tr>
</table>"""

# o CSV é o texto do relatório "Bruto / Líquido": nome com a matrícula grudada, "CPF CARGO", valores
CSV = """CAMARA MUNICIPAL DE LIMOEIRO DE ANADIA,,
RELATORIO BRUTO / LIQUIDO,,
JOSE DA SILVA 123,***.456.789-** VEREADOR,"10.200,00 1.500,00 8.700,00"
MARIA SOUZA 124,111.222.333-44 PRESIDENTE DA CAMARA VEREADORA,"12.000,00 2.000,00 10.000,00"
PEDRO LIMA 125,***.456.789-** ASSESSOR DE VEREADOR,"3.000,00 300,00 2.700,00"
"""


class SessaoFalsa:
    def __init__(self, csv=CSV):
        self.csv, self.pedidos = csv, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if url == RAIZ + jpcms.LISTA_LAI:
            return 200, "text/html", LISTA.encode()
        if url == RAIZ + "/arquivo/5/12/999/csv":
            return 200, "text/csv", self.csv.encode("latin-1")
        return 404, "", b""


class TestJpcms(unittest.TestCase):
    def test_site(self):
        self.assertEqual(jpcms.site(CAMARA), RAIZ)
        with self.assertRaises(SemConsulta):
            jpcms.site({"link": "https://jpcms.com.br/x", "site": ""})

    def test_competencia(self):
        self.assertEqual(jpcms.competencia("07/2026"), (2026, 7))
        self.assertEqual(jpcms.competencia("Folha - 12.2025"), (2025, 12))
        self.assertEqual(jpcms.competencia("10-2026"), (2026, 10))
        self.assertEqual(jpcms.competencia("Folha de Março 2026"), (2026, 3))
        self.assertIsNone(jpcms.competencia("Folha - 13.2025"))

    def test_arquivos_sem_o_13(self):
        self.assertEqual(jpcms.arquivos(LISTA, RAIZ + jpcms.LISTA_LAI),
                         [((HOJE.year, HOJE.month), RAIZ + "/arquivo/5/12/999/csv")])

    def test_ler_csv_sem_cpf_no_nome(self):
        ls = jpcms.ler_csv(CSV)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in ls],
                         [("JOSE DA SILVA", "VEREADOR", 10200.0, 8700.0),
                          ("MARIA SOUZA", "PRESIDENTE DA CAMARA VEREADORA", 12000.0, 10000.0)])
        self.assertEqual(jpcms.ler_csv("FOLHA DE FERIAS\n" + CSV), [])

    def test_ler_planilha(self):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["PREFEITURA MUNICIPAL DE BARRA DE SANTO ANTÔNIO"])
        ws.append(["NOME COMPLETO", "FUNÇÃO", "SALÁRIO BRUTO", "SALÁRIO LÍQUIDO"])
        ws.append(["LIVIA CARLA", "PREFEITA", 24000, 17592.38])
        f = io.BytesIO()
        wb.save(f)
        self.assertEqual(jpcms.ler_planilha(f.getvalue()),
                         [{"nome": "LIVIA CARLA", "cargo": "PREFEITA", "bruto": 24000.0, "liquido": 17592.38}])

    def test_coletar(self):
        linhas, resumo = jpcms.coletar(CAMARA, 12, SessaoFalsa())
        self.assertEqual([(x.nome, x.mandato, x.competencia) for x in linhas],
                         [("JOSE DA SILVA", "vereador", f"{HOJE.year}-{HOJE.month:02d}"),
                          ("MARIA SOUZA", "vereador", f"{HOJE.year}-{HOJE.month:02d}")])
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_espera_no_429(self):
        class Apressada(SessaoFalsa):
            def __init__(self):
                super().__init__()
                self.recusas = 1

            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                if url.endswith("/csv") and self.recusas:
                    self.recusas -= 1
                    return 429, "", b""
                return super().pedir(url, form, json_corpo, cabecalhos)

        linhas, _ = jpcms.coletar(CAMARA, 12, Apressada(), espera=0)
        self.assertEqual(len(linhas), 2)

    def test_mes_publicado_sem_eleitos(self):
        linhas, resumo = jpcms.coletar(CAMARA, 12, SessaoFalsa(csv="NOME,CARGO\nPEDRO,AUXILIAR,\"1.000,00\"\n"))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 1)


if __name__ == "__main__":
    unittest.main()
