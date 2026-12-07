"""Testes do robô das listas de folha (`/transparencia/lista-folha/...`, Jaciara), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_listafolha
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import listafolha as lf

HOJE = date.today()
MESES = ["Janeiro", "Fevereiro", "Marco", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
LINK = "https://www.camarajaciara.mt.gov.br/transparencia/lista-folha/pessoal/26/Remuneracao-de-Agentes-Publicos/0/0/2026/"
CAM = {"ibge": "5104807", "uf": "MT", "municipio": "Jaciara", "orgao": "camara", "empresa": "lista-folha", "link": LINK}
MES = f"{MESES[HOJE.month - 1]}{HOJE.year}"
LISTA = (f"<a href='exibir-folha/0/423/Folha-de-Pagamento-Complementar---{MES}/'>"
         f"<td onclick=\"parent.document.location.href = 'https://www.camarajaciara.mt.gov.br/transparencia/"
         f"exibir-folha/0/230/Folha-de-Pagamento-Mensal---{MES}/'\">")
FOLHA = ("<table id='tabFolha'><thead><tr><th>NOME</th></tr></thead><tbody>"
         "<tr><td>CLAUDECIO</td><td>VEREADORES</td><td>111.222.333-44</td><td>VEREADOR</td><td>0.00</td>"
         "<td>6592.64</td><td>0.00</td><td>6592.64</td><td>724.47</td><td>604.18</td><td>1648.16</td><td>3615.83</td></tr>"
         "<tr><td>AIEZER</td><td>COMISSIONADO</td><td>555.666.777-88</td><td>ASSESSOR</td><td>6973.65</td>"
         "<td>0.00</td><td>0.00</td><td>6973.65</td><td>777.81</td><td>745.02</td><td>0.00</td><td>5450.82</td></tr>"
         "</tbody></table>")


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        if "/lista-folha/" in url:
            return (200, "text/html", LISTA.encode("latin-1")) if url.endswith(f"/{HOJE.year}/") else (404, "", b"")
        return 200, "text/html", FOLHA.encode("latin-1")


class TestListaFolha(unittest.TestCase):
    def test_modelo(self):
        self.assertTrue(lf.modelo(LINK).endswith("/0/0/{ano}/"))
        with self.assertRaises(SemConsulta):
            lf.modelo("https://www.camarajaciara.mt.gov.br/transparencia/")

    def test_so_a_folha_mensal(self):
        f = lf.folhas(LISTA, LINK)
        self.assertEqual(list(f.values()), [["https://www.camarajaciara.mt.gov.br/transparencia/exibir-folha/0/230/"
                                             f"Folha-de-Pagamento-Mensal---{MES}/"]])

    def test_ler_sem_cpf(self):
        r = lf.ler(FOLHA)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("CLAUDECIO", "VEREADOR", "6592.64", "3615.83"), ("AIEZER", "ASSESSOR", "6973.65", "5450.82")])
        self.assertNotIn("111.222", str(r))

    def test_coletar(self):
        linhas, resumo = lf.coletar(CAM, 1, SessaoFalsa())
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("CLAUDECIO", "vereador", 6592.64, 3615.83)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
