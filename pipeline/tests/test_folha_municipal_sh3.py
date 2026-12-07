"""Testes do robô do portal da SH3 Informática (Câmara de Barão do Monte Alto), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_sh3
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import sh3

HOJE = date.today()
B = "http://transparencia.cmbaraodomontealto.mg.gov.br"
CAM = {"ibge": "3105301", "uf": "MG", "municipio": "Barão do Monte Alto", "orgao": "camara", "empresa": "outra:sh3",
       "link": B + "/Folha"}
COMP = f"{HOJE.month:02d}/{HOJE.year}"


def bloco(nome, cargo, bruto, liq):
    return (f"<div>Folha Salarial - Mês / {HOJE.year}</div><div>Nome: {nome} </div><div>CPF : ***.123.456-**</div>"
            f"<div>Cargo: {cargo}</div><div>Competência: {COMP}</div><td>&nbsp;Remuneração Bruta:</td><td>R$ {bruto}</td>"
            f"<td>&nbsp;Total da Remuneração Após Deduções:</td><td>R$ {liq}</td>")


DADOS = bloco("LEONARDO", "VEREADOR", "6.000,00", "4.973,40") + bloco("JOSE", "VEREADOR - PRESIDENTE", "7.500,00", "6.000,00") \
    + bloco("MARIA", "ASSESSOR CONTABIL", "3.000,00", "2.700,00")


class SessaoFalsa:
    def __init__(self):
        self.forms = []

    def pedir(self, url, form=None, **kw):
        if url.endswith("/Folha"):
            return 200, "text/html", b'open("POST", "/gerar_relatorio.php?Data=" + x + "&SHA1_TOKEN=abc123&INT_TOKEN=55");'
        if "gerar_relatorio.php?Data=" in url:
            self.forms.append(form)
            return 200, "text/html", f"001 - {form['Mes']}{form['INT_EXR']}".encode()
        if "gerar_relatorio.php?INT_THREAD=" in url:
            return 200, "text/html", b"<script></script>"
        if "Aguarda_Resultado_Thread" in url:
            if f"INT_THREAD={HOJE.month}{HOJE.year}&" in url:
                return 200, "text/html", b"001 - /Dados/x.html"
            return 200, "text/html", "000 - Nenhuma informação".encode("latin-1")
        return 200, "text/html", DADOS.encode("latin-1")


class TestSh3(unittest.TestCase):
    def test_ler_sem_cpf(self):
        r = sh3.ler(DADOS)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r][0],
                         ("LEONARDO", "VEREADOR", "6.000,00", "4.973,40"))
        self.assertNotIn("123", repr(r))

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = sh3.coletar(CAM, 1, s, espera=0)
        self.assertEqual(sorted((x.nome, x.mandato, x.liquido) for x in linhas),
                         [("JOSE", "vereador", 6000.0), ("LEONARDO", "vereador", 4973.4)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")
        self.assertEqual(s.forms[0]["URL"], "Folha")


if __name__ == "__main__":
    unittest.main()
