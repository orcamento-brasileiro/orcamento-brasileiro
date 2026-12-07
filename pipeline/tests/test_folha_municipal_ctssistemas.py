"""Robô do SIGEP da CTS Sistemas (Câmara de Itatira/CE), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_ctssistemas
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ctssistemas as cts

HOJE = date(2026, 12, 7)
CAM = {"uf": "CE", "municipio": "Itatira", "orgao": "camara", "ibge": "2306603",
       "link": "http://ctssistemas-ce.com.br/SIGEP/transparencia024.asp"}
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def td(x):
    return f'<td bgcolor=#FFFFFF>{x}</td>'


def pag_valores(ano, pessoas):
    cab = '<tr><td align="center" bgcolor="silver">Nome do Servidor</td>' + "".join(
        f'<td align="center" bgcolor="silver">{m}</td>' for m in MESES)
    corpo = "".join("<tr>" + td(n) + "".join(f'<td  align="RIGHT">{v}</td>' for v in vs) + "<tr>"
                    for n, vs in pessoas)
    return (f'<form name="relatorios"><td><h1>VALORES RECEBIDOS PELOS SERVIDORES NO EXERC&Iacute;CIO DE {ano}</h1></td>'
            f'<table width="1400" border=1>{cab}{corpo}</table></form>').encode("latin-1")


def pag_cadastro(ano, pessoas):
    cab = "<tr>" + "".join(f'<td bgcolor="silver">{c}</td>' for c in (
        "Nome do Servidor", "Data da Admissão", "Vínculo", "Remuneração Mensal", "Departamento", "Setor", "Cargo",
        "Situação ")) + "</tr>"
    corpo = "".join("<tr>" + "".join(td(x) for x in (n, "01/01/2025", vinc, "1,00", "DEP", "", cargo, "ATIVO"))
                    + "</tr>" for n, cargo, vinc in pessoas)
    return (f'<td><h1>RELAÇÃO DOS SERVIDORES NO EXERCÍCIO DE {ano}</h1></td><table>{cab}{corpo}</table>'
            ).encode("latin-1")


Z = "0,00"
VALORES = {
    2026: [("ANA PRESIDENTA", ["10.430,00"] * 7 + [Z] * 5),
           ("BRUNO VEREADOR", [Z] + ["10.000,00"] * 6 + [Z] * 5),
           ("CARLA ASSESSORA", ["1.621,00"] * 7 + [Z] * 5)],
    2025: [("ANA PRESIDENTA", ["10.430,00"] * 12),
           ("BRUNO VEREADOR", ["9.000,00"] * 12),
           ("CARLA ASSESSORA", ["1.518,00"] * 12)],
}
CADASTRO = [("ANA PRESIDENTA", "VEREADOR(A)", "Cargo Eletivo"), ("BRUNO VEREADOR", "VEREADOR(A)", "Cargo Eletivo"),
            ("CARLA ASSESSORA", "ASSESSOR PARLAMENTAR", "Comissionado")]


class SessaoFalsa:
    def __init__(self, valores=VALORES):
        self.pedidos, self.valores = [], valores

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        self.pedidos.append(q)
        ano = int(q["ano"])
        if q["opcrel"] == "VALORES":
            return 200, "text/html", pag_valores(ano, self.valores.get(ano, []))
        return 200, "text/html", pag_cadastro(ano, CADASTRO)


class TestCts(unittest.TestCase):
    def test_vereadores_com_valor_como_bruto(self):
        s = SessaoFalsa()
        linhas, resumo = cts.coletar(CAM, 12, s, hoje=HOJE)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"], resumo["cargos"]),
                         ("2026-07", 12, "VEREADOR(A)"))
        primeiras = [(x.competencia, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas[:2]]
        self.assertEqual(primeiras, [("2026-07", "ANA PRESIDENTA", 10430.0, None, "Cargo Eletivo"),
                                     ("2026-07", "BRUNO VEREADOR", 10000.0, None, "Cargo Eletivo")])
        # a assessora não entra; em jan/2026 Bruno tem 0,00 e fica fora daquele mês
        self.assertNotIn("CARLA ASSESSORA", {x.nome for x in linhas})
        self.assertEqual([x.nome for x in linhas if x.competencia == "2026-01"], ["ANA PRESIDENTA"])
        self.assertEqual(min(x.competencia for x in linhas), "2025-08")
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertTrue(all(x.fonte.endswith(f"ano={x.competencia[:4]}&opcrel=VALORES") for x in linhas))
        # nunca pede a opção com endereço e nome da mãe
        self.assertTrue(all(q["opcrel"] in ("VALORES", "") and q["codesc"] == "024" for q in s.pedidos))

    def test_codesc_do_link(self):
        self.assertEqual(cts.codesc_do_link("http://ctssistemas-ce.com.br/SIGEP/transparencia024.asp"), "024")
        self.assertEqual(cts.codesc_do_link("http://x/SIGEP/mostra_servidor.asp?codesc=031&ano=2026"), "031")
        with self.assertRaisesRegex(SemConsulta, "codesc"):
            cts.codesc_do_link("http://ctssistemas-ce.com.br/SIGEP/")

    def test_sem_tabela(self):
        class SemTabela(SessaoFalsa):
            def pedir(self, url, **kw):
                return 200, "text/html", b"<html>Entidade nao encontrada</html>"
        with self.assertRaisesRegex(SemConsulta, "valores mensais"):
            cts.coletar(CAM, 12, SemTabela(), hoje=HOJE)

    def test_nada_publicado(self):
        s = SessaoFalsa({2026: [("ANA PRESIDENTA", [Z] * 12)], 2025: [("ANA PRESIDENTA", [Z] * 12)]})
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha"):
            cts.coletar(CAM, 12, s, hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
