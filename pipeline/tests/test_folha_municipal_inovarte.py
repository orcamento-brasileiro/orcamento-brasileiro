"""Testes do robô do portal da Inovarte (CSV da folha analítica por mês), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_inovarte
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import inovarte as ino

HOJE = date.today()
PREF = {"ibge": "3150505", "uf": "MG", "municipio": "Pimenta", "orgao": "prefeitura",
        "empresa": "outra:inovarteinfo.com.br", "link": "https://inovarteinfo.com.br/prefeiturapimenta/index.php?act=folha"}
CSV = ("PREFEITURA MUNICIPAL DE PIMENTA,,,,,,,,,,,,,,,,,\n"
       "Folha de Pagamento Analítica,,,,,,,,,,,,,,,,,\n"
       ",Nome,Lotação,Cargo,,Admissão,Subsídio,Vantagens,Gratificações,Eventuais,Retroativo,Auxílios,Total,"
       "Outros,Previdência,IR,Descontos,Líquido,\n"
       ",GEOVANIO GUALBERTO MACEDO,Prefeito,PREFEITO,,01/01/2021,22.872.86,0.00,0.00,0.00,0.00,0.00,22.872.86,"
       "0.00,2.516.01,3.581.65,6.097.66,16.775.20,\n"
       ",MARIA DA SILVA,Saúde,ENFERMEIRA,,03/02/2015,4.100.00,820.00,0.00,0.00,0.00,0.00,4.920.00,"
       "0.00,541.20,120.00,661.20,4.258.80,\n"
       ",JOSE DE SOUZA,Gabinete,VICE-PREFEITO,,01/01/2025,9.000.00,0.00,0.00,0.00,0.00,0.00,9.000.00,"
       "0.00,990.00,700.00,1.690.00,7.310.00,\n"
       ",TOTAL GERAL,,,,,,,,,,,,,,,,,\n")


class SessaoFalsa:
    def __init__(self, folhas):
        self.folhas, self.urls = folhas, []

    def pedir(self, url, **kw):
        self.urls.append(url)
        for (ano, mes), corpo in self.folhas.items():
            if f"EXER{ano}MES{mes}TIPO0" in url:
                return 200, "text/csv", corpo.encode()
        return 404, "text/html", b"<html>Not Found</html>"


class TestInovarte(unittest.TestCase):
    def test_pasta(self):
        self.assertEqual(ino.pasta(PREF["link"]), "https://inovarteinfo.com.br/prefeiturapimenta/")
        self.assertEqual(ino.pasta("https://inovarteinfo.com.br/camarapimenta/"), "https://inovarteinfo.com.br/camarapimenta/")
        with self.assertRaises(SemConsulta):
            ino.pasta("http://pimenta.mg.gov.br/portalprefeitura/")

    def test_valor_com_ponto_nos_centavos(self):
        self.assertEqual(ino.valor("22.872.86"), 22872.86)
        self.assertEqual(ino.valor("541.20"), 541.2)
        self.assertEqual(ino.valor("1.690.00"), 1690.0)

    def test_ler(self):
        r = ino.ler(CSV.encode())
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("GEOVANIO GUALBERTO MACEDO", "PREFEITO", 22872.86, 16775.2),
                          ("MARIA DA SILVA", "ENFERMEIRA", 4920.0, 4258.8),
                          ("JOSE DE SOUZA", "VICE-PREFEITO", 9000.0, 7310.0)])
        self.assertNotIn("2021", str(r))   # a data de admissão não sai

    def test_coletar(self):
        s = SessaoFalsa({(HOJE.year, HOJE.month): CSV})
        linhas, resumo = ino.coletar(PREF, 1, s)
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("GEOVANIO GUALBERTO MACEDO", "prefeito", 22872.86, 16775.2),
                          ("JOSE DE SOUZA", "vice-prefeito", 9000.0, 7310.0)])
        self.assertIn("FOLHAPAGTO_EXER", s.urls[0])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")

    def test_sem_folha(self):
        with self.assertRaises(SemConsulta):
            ino.coletar(PREF, 1, SessaoFalsa({}))


if __name__ == "__main__":
    unittest.main()
