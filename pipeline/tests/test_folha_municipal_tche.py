"""Robô dos portais Tche (GeneXus Java, RS), sem rede (o navegador é trocado por um falso)."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tche

LINK = "https://transparencia.barrafunda.rs.gov.br/TransparenciaJavaEnvironment/com.tche.transparencia.wfolha"
ORGAO = {"uf": "RS", "municipio": "Barra Funda", "orgao": "prefeitura", "ibge": "4301925", "link": LINK,
         "empresa": "tche"}
CAB = ["Exercício", "Mês da folha de pagamento", "Ente:", "Matrícula do funcionário", "Nome do funcionário", "Ente",
       "Departamento", "Cargo", "Vinculo", "Tipo da folha", "Valor base", "Valor bruto", "Valor da previdência",
       "Valor do Irf", "Admissão", "Exonerado/Demitido", "Carga Horária", ""]
H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)


def lin(nome, ente, cargo, bruto, vinculo="PREFEITO E VICE"):
    return ["2026", "Outubro", "1", "1066", nome, ente, "GABINETE", cargo, vinculo, "Mensal", "3.632,80", bruto,
            "630,65", "3.312,43", "01/01/2025", "/ /", "40", ""]


def barra(ano, mes, cargo="", vazio=False):
    filtro = f"Exercício ({ano})" + (f", Cargo ({cargo})" if cargo else "")
    texto = f"Filtrando por {filtro}, Mês da folha de pagamento ({tche.MESES[mes - 1]}) e Tipo da folha (Mensal)"
    return ("Não houve movimentações para o período selecionado\n" + texto) if vazio else \
        f"Prim\nAnt\n1\nSeg\nÚlt\n{texto}\nPágina 1 de 1"


class PortalFalso(tche.Portal):
    """Só a grade: o mês atual não tem folha; o anterior tem prefeito (dois pagamentos), vice e outros cargos."""

    def __init__(self):
        self.pedidos = []

    def _aplicar(self, ano, mes, cargo):
        self.pedidos.append((ano, mes, cargo))
        if (ano, mes) != ANT:
            return {"cab": CAB, "linhas": [], "barra": barra(ano, mes, cargo, vazio=True)}
        todas = [lin("ANDRE SIGNOR", "Executivo", "PREFEITO", "16.169,91"),
                 lin("ANDRE SIGNOR", "Executivo", "PREFEITO", "1.000,00"),
                 lin("ENIO COTICA", "Executivo", "VICE PREFEITO", "10.104,88"),
                 lin("JOAO VEREADOR", "Legislativo", "VEREADOR", "3.979,27"),
                 lin("MARIA", "Executivo", "ENFERMEIRO", "6.936,63", "ESTATUTARIO")]
        linhas = [x for x in todas if x[7].startswith(cargo)]
        return {"cab": CAB, "linhas": linhas, "barra": barra(ano, mes, cargo)}


class TestTche(unittest.TestCase):
    def test_endereco_da_folha(self):
        self.assertEqual(tche.endereco(LINK), LINK)
        self.assertEqual(
            tche.endereco("https://portal.chapada.rs.gov.br/TransparenciaJavaEnvironment/"
                          "com.tche.transparencia.wtransparencia"),
            "https://portal.chapada.rs.gov.br/TransparenciaJavaEnvironment/com.tche.transparencia.wfolha")
        self.assertEqual(
            tche.endereco("http://200.71.123.65:8081/TransparenciaJavaEnvironment/servlet/"
                          "com.tche.transparencia.wtransparencia"),
            "http://200.71.123.65:8081/TransparenciaJavaEnvironment/servlet/com.tche.transparencia.wfolha")
        with self.assertRaises(SemConsulta):
            tche.endereco("https://www.camarasjm.rs.gov.br/tabela-de-cargos/")

    def test_filtro_aplicado_e_paginas(self):
        b = barra(2026, 10, "PREFEIT")
        self.assertTrue(tche.filtro_aplicado(b, 2026, 10, "PREFEIT"))
        self.assertFalse(tche.filtro_aplicado(b, 2026, 10, ""))
        self.assertFalse(tche.filtro_aplicado(b, 2026, 9, "PREFEIT"))
        self.assertEqual(tche.paginas("Página 2 de 29"), (2, 29))
        self.assertEqual(tche.paginas("Não houve movimentações"), (1, 0))

    def test_registros_sem_o_outro_ente(self):
        g = {"cab": CAB, "linhas": [lin("A", "Executivo", "PREFEITO", "1,00"), lin("B", "Legislativo", "VEREADOR",
                                                                                   "2,00")]}
        self.assertEqual([r["nome"] for r in tche.registros(g, "prefeitura")], ["A"])
        self.assertEqual(tche.registros(g, "camara"),
                         [{"nome": "B", "cargo": "VEREADOR", "bruto": 2.0, "liquido": None,
                           "situacao": "PREFEITO E VICE"}])
        with self.assertRaises(SemConsulta):
            tche.registros({"cab": ["Nome"], "linhas": [["X"]]}, "prefeitura")

    def test_coleta(self):
        p = PortalFalso()
        linhas, resumo = tche.coletar(ORGAO, 1, p)
        comp = "%d-%02d" % ANT
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            (comp, "prefeito", "ANDRE SIGNOR", 17169.91, None),
            (comp, "vice-prefeito", "ENIO COTICA", 10104.88, None)])
        self.assertIn("somados", linhas[0].situacao)
        self.assertEqual(resumo["ultimo_mes"], comp)
        self.assertIn((ANT[0], ANT[1], "VICE"), p.pedidos)

    def test_mes_com_folha_sem_mandato_conta_como_publicado(self):
        p = PortalFalso()
        linhas, resumo = tche.coletar({**ORGAO, "orgao": "camara"}, 1, p)
        self.assertEqual([x.nome for x in linhas], ["JOAO VEREADOR"])
        p2 = PortalFalso()
        p2._aplicar = lambda a, m, c: ({"cab": CAB, "linhas": [lin("MARIA", "Executivo", "ENFERMEIRO", "1,00")],
                                        "barra": barra(a, m, c)} if not c else
                                       {"cab": CAB, "linhas": [], "barra": barra(a, m, c, vazio=True)})
        linhas, resumo = tche.coletar(ORGAO, 2, p2)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 2)


if __name__ == "__main__":
    unittest.main()
