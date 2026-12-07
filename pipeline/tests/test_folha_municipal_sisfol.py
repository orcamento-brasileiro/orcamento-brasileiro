"""Testes do robô da Sisfol, sem rede: a unidade gestora, os movimentos, a tabela (sem o CPF) e a busca por nome.

    uv run -q python -m unittest tests.test_folha_municipal_sisfol
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sisfol

CAMARA = {"ibge": "2600708", "uf": "PE", "municipio": "Aliança", "orgao": "camara"}
PREF = {**CAMARA, "orgao": "prefeitura"}
UNIDADES = [("0", "* * NENHUM SELECIONADO * *"), ("146", "ALIANÇA, CÂMARA MUNICIPAL"),
            ("13", "FUNDO MUNICIPAL DA PREVIDENCIA DE ALIANÇA"), ("12", "PREFEITURA MUNICIPAL DE ALIANÇA")]


def tabela(linhas, total):
    out = []
    for i, (nome, cargo, bruto, liq) in enumerate(linhas):
        out.append(f'<tr data-ri="{i}" class="x"><td colspan="3"><label>{nome}</label></td><td><label>{cargo}</label>'
                   f'</td><td><label>0000016402</label></td><td><label>XXX000000XX</label></td></tr>'
                   f'<tr class="ui-datatable-summaryrow"><td><label>VENCIMENTOS: </label><label>{bruto}</label></td>'
                   f'<td><label>TOTAL BRUTO: </label><label>{bruto}</label></td>'
                   f'<td><label>DESCONTOS: </label><label>1,00</label></td>'
                   f'<td><label>LÍQUIDO: </label><label>{liq}</label></td></tr>')
    return "".join(out) + f"<script>PrimeFaces.cw('DataTable',{{rowCount:{total},rows:6}})</script>"


class PortalFalso(sisfol.Portal):
    def __init__(self, camara=None, pessoas=None):
        super().__init__(s=object())
        self.camara, self.pessoas, self.buscas = camara or {}, pessoas or {}, []
        self.mes_aberto = None

    def entrar(self, orgao):
        self.unidade = dict(UNIDADES)[sisfol.unidade(UNIDADES, orgao)]
        self.anos = {2026}
        self.movs = {(2026, 11): "128", (2026, 10): "120"}

    def abrir_mes(self, ano, mes, nome=""):
        self.mes_aberto = (ano, mes) if (ano, mes) in self.movs else None
        return "ok" if self.mes_aberto else None

    def tudo(self, ano, mes):
        return sisfol.ler_tabela(tabela(self.camara.get((ano, mes), []), 9))[0] if self.abrir_mes(ano, mes) else []

    def buscar_nome(self, nome):
        self.buscas.append(nome)
        return sisfol.ler_tabela(tabela(self.pessoas.get((self.mes_aberto, nome), []), 1))[0]


class TesteSisfol(unittest.TestCase):
    def test_cargo_lido(self):
        self.assertEqual(sisfol.cargo_lido("VEREADOR - N-VER"), "VEREADOR")
        self.assertEqual(sisfol.cargo_lido("VICE PREFETO - 12300"), "VICE PREFEITO")
        self.assertEqual(sisfol.cargo_lido("PSICOLOGO - 1700"), "PSICOLOGO")

    def test_unidade(self):
        self.assertEqual(sisfol.unidade(UNIDADES, CAMARA), "146")
        self.assertEqual(sisfol.unidade(UNIDADES, PREF), "12")
        self.assertIsNone(sisfol.unidade(UNIDADES, {**PREF, "municipio": "Recife"}))

    def test_movimentos_normais(self):
        ops = [("128", "NOVEMBRO - NORMAL - 11/2026"), ("127", "DECIMO - DÉCIMO TERCEIRO - 11/2026"),
               ("125", "1/3 FERIAS VEREADORES - COMPLEMENTAR - 10/2026"), ("120", "OUTUBRO - NORMAL - 10/2026")]
        self.assertEqual(sisfol.movimentos_normais(ops), {(2026, 11): "128", (2026, 10): "120"})

    def test_ler_tabela_sem_cpf(self):
        linhas, total = sisfol.ler_tabela(tabela([("ANA", "VEREADOR - N-VER", "8.500,00", "6.354,88")], 52))
        self.assertEqual((linhas, total), ([{"nome": "ANA", "cargo": "VEREADOR", "bruto": "8.500,00",
                                             "liquido": "6.354,88"}], 52))

    def test_camara(self):
        p = PortalFalso(camara={(2026, 11): [("ANA", "VEREADOR - N-VER", "8.500,00", "6.354,88"),
                                             ("BETO", "ASSESSOR - 12", "2.000,00", "1.800,00")]})
        linhas, resumo = sisfol.coletar(CAMARA, 1, p, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.competencia, x.bruto, x.liquido) for x in linhas],
                         [("ANA", "vereador", "2026-11", 8500.0, 6354.88)])
        self.assertIn("ALIANÇA, CÂMARA MUNICIPAL", resumo["consulta"])

    def test_prefeitura_busca_pelo_nome(self):
        eleitos = [("PREFEITO", "PEDRO ERMIRIO DE ALMEIDA FREITAS FILHO"), ("VICE-PREFEITO", "JOSÉ FRANCISCO DE SALES"),
                   ("VEREADOR", "ANA")]
        p = PortalFalso(pessoas={((2026, 11), "JOSE FRANCISCO"): [("JOSE FRANCISCO DE SALES", "VICE PREFETO - 12300",
                                                                   "12.300,00", "9.099,88")],
                                 ((2026, 10), "JOSE"): [("JOSE FRANCISCO DE SALES", "VICE PREFETO - 12300",
                                                         "12.300,00", "9.099,88"),
                                                        ("JOSE OUTRO", "GARI - 1", "1.000,00", "900,00")]})
        linhas, resumo = sisfol.coletar(PREF, 2, p, eleitos, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.competencia, x.bruto) for x in linhas],
                         [("JOSE FRANCISCO DE SALES", "vice-prefeito", "2026-11", 12300.0),
                          ("JOSE FRANCISCO DE SALES", "vice-prefeito", "2026-10", 12300.0)])
        self.assertEqual(p.buscas[:3], ["PEDRO ERMIRIO", "PEDRO", "JOSE FRANCISCO"])
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_prefeitura_sem_eleitos(self):
        with self.assertRaises(SemConsulta):
            sisfol.coletar(PREF, 1, PortalFalso(), [])


if __name__ == "__main__":
    unittest.main()
