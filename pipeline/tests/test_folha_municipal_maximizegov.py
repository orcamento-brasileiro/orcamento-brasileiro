"""Robô do portal da MaximizeGov (Prefeitura de Caxias, MA), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import maximizegov as mx

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "MA", "municipio": "Caxias", "orgao": "prefeitura", "ibge": "2103000",
         "link": "https://transparencia.exemplo.ma.gov.br/folha"}


def pagina(mes_nome, ano, regs):
    corpo = "".join(f"<tr><td>{n}</td><td>{c}</td><td>{b}</td><td>{d}</td><td>{l}</td></tr>" for n, c, b, d, l in regs)
    return (f"<h3>COMPETÊNCIA: {mes_nome}/{ano}</h3><table><thead><tr><th>Nome</th></tr></thead>"
            f"<tbody>{corpo}</tbody></table>")


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        # o portal devolve o mês mais novo publicado quando o pedido ainda não tem folha
        if url.endswith("mes=6"):
            return pagina("Junho", 2026, [("ANA PREFEITA", "PREFEITO", "17.500,00", "4.620,12", "12.879,88")])
        return pagina("Julho", 2026, [("ANA PREFEITA", "PREFEITO", "17.500,00", "4.620,12", "12.879,88"),
                                      ("BETO VICE", "VICE-PREFEITO", "14.000,00", "3.657,62", "10.342,38"),
                                      ("CAIO SERVIDOR", "AGENTE ADMINISTRATIVO", "2.000,00", "100,00", "1.900,00")])


class TestMaximizeGov(unittest.TestCase):
    def test_competencia(self):
        self.assertEqual(mx.competencia(pagina("Março", 2026, [])), (2026, 3))
        self.assertIsNone(mx.competencia("<p>sem título</p>"))

    def test_so_o_mes_da_competencia(self):
        linhas, resumo = mx.coletar(ORGAO, 2, SessaoFalsa(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-07", "prefeito", "ANA PREFEITA", 17500.0, 12879.88),
                          ("2026-07", "vice-prefeito", "BETO VICE", 14000.0, 10342.38),
                          ("2026-06", "prefeito", "ANA PREFEITA", 17500.0, 12879.88)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 2))

    def test_pessoa_repetida_no_mes_fica_a_primeira_linha(self):
        p = pagina("Setembro", 2025, [("ANA PREFEITA", "PREFEITO", "17500", "4575,42", "12924,58"),
                                      ("ANA PREFEITA", "PREFEITO", "17500", "13325,42", "4174,58")])
        self.assertEqual(mx.ler(p), [{"nome": "ANA PREFEITA", "cargo": "PREFEITO", "bruto": "17500",
                                      "liquido": "12924,58"}])

    def test_tabela_de_tres_colunas(self):
        p = ("<h3>COMPETÊNCIA: Setembro/2026</h3><table><thead><tr><th>RELAÇÃO</th></tr></thead><tbody>"
             "<tr><td>ENOQUE</td><td>PREFEITO (A)</td><td>R$ 23.000,00</td></tr></tbody></table>")
        self.assertEqual(mx.ler(p), [{"nome": "ENOQUE", "cargo": "PREFEITO (A)", "bruto": "R$ 23.000,00",
                                      "liquido": None}])

    def test_tabela_de_tres_colunas_so_com_o_liquido(self):
        p = ("<h3>COMPETÊNCIA: Setembro/2026</h3><table><thead><tr><th>NOME</th><th>CARGO</th>"
             "<th>VALOR_LIQUIDO</th></tr></thead><tbody>"
             "<tr><td>AILTON</td><td>PREFEITO</td><td>R$ 19.723,68</td></tr></tbody></table>")
        self.assertEqual(mx.ler(p), [{"nome": "AILTON", "cargo": "PREFEITO", "bruto": None,
                                      "liquido": "R$ 19.723,68"}])

    def test_camara_de_caxias_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            mx.coletar({**ORGAO, "orgao": "camara", "link": "https://transparencia.caxias.ma.gov.br/x"}, 12,
                       SessaoFalsa(), hoje=HOJE)

    def test_camara_com_portal_proprio(self):
        class Camara(SessaoFalsa):
            def texto(self, url, form=None, **kw):
                return pagina("Julho", 2026, [("ANA PREFEITA", "PREFEITO", "1", "0", "1"),
                                              ("DUDA", "VEREADOR", "8.000,00", "1.000,00", "7.000,00")])
        linhas, _ = mx.coletar({**ORGAO, "orgao": "camara", "municipio": "Chapadinha"}, 1, Camara(), hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome, x.bruto) for x in linhas], [("vereador", "DUDA", 8000.0)])


if __name__ == "__main__":
    unittest.main()
