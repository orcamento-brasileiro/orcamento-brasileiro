"""Robô da consulta de pessoal da Prefeitura de Belém, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import belem

ORGAO = {"uf": "PA", "municipio": "Belém", "orgao": "prefeitura", "ibge": "1501402", "link": belem.BASE}
CAB = ["Exerc.", "Mês", "Orgão", "Nome", "Cargo", "Lotação", "Tipo Folha", "Remuneração", "Retroativos",
       "Férias/ Outros", "Desc. Const..", "Imposto Prev.", "Outros desc.", "Vlr. Liq", "Admissão", "Exoneração",
       "Carga horária"]


def tabela(linhas, paginas=1):
    th = "".join(f"<th scope='col'>{c}</th>" for c in CAB)
    trs = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in ln) + "</tr>" for ln in linhas)
    pag = "".join(f"<a onclick='dados({n})'>{n}</a>" for n in range(1, paginas + 1))
    return f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>{pag}"


def ln(ano, mes, nome, cargo, rem, ferias, imp, liq, tipo="FOPAG", org="GABP"):
    return [str(ano), str(mes), org, nome, cargo, "PREFEITO", tipo, f"R$ {rem}", "R$ 0,00", f"R$ {ferias}",
            "R$ 0,00", f"R$ {imp}", "R$ 0,00", f"R$ {liq}", "01/01/2025", "", "180"]


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def post(self, rota, form):
        self.pedidos.append((rota, dict(form)))
        ano = int(form["exercicio"])
        if rota == "Site/DadosComboCargo/":
            if ano < 2025:
                return "<option value='' selected>Todos</option>"
            return ("<option value='' selected>Todos</option><option value=\"PREFEITO MUNICIPAL\">PREFEITO MUNICIPAL"
                    "</option><option value=\"SUBPREFEITO\">SUBPREFEITO</option>"
                    "<option value=\"VICE-PREFEITO\">VICE-PREFEITO</option>")
        cargo, pagina = form["cargo"], int(form["pagina"])
        if cargo == "PREFEITO MUNICIPAL" and ano == 2026:
            if pagina == 1:
                return tabela([ln(2026, 10, "IGOR NORMANDO", cargo, "25.332,25", "0,00", "6.773,99", "18.558,26"),
                               ln(2026, 11, "IGOR NORMANDO", cargo, "25.332,25", "0,00", "6.773,99", "18.558,26")],
                              paginas=2)
            return tabela([ln(2026, 13, "IGOR NORMANDO", cargo, "25.332,25", "0,00", "6.773,99", "18.558,26"),
                           ln(2026, 11, "IGOR NORMANDO", cargo, "1.000,00", "0,00", "0,00", "1.000,00", "FERIAS")],
                          paginas=2)
        if cargo == "VICE-PREFEITO" and ano == 2026:
            return tabela([ln(2026, 11, "CASSIO ANDRADE", cargo, "24.570,19", "100,00", "6.564,42", "18.105,77",
                              org="GABVICE")])
        if cargo == "PREFEITO MUNICIPAL" and ano == 2025:
            return tabela([ln(2025, 12, "IGOR NORMANDO", cargo, "25.332,25", "0,00", "6.747,56", "18.584,69")])
        return tabela([])


class TestBelem(unittest.TestCase):
    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = belem.coletar(ORGAO, 12, s, hoje=date(2026, 12, 5))
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2025-12", "prefeito", "IGOR NORMANDO", 25332.25, 18584.69),
                          ("2026-10", "prefeito", "IGOR NORMANDO", 25332.25, 18558.26),
                          ("2026-11", "prefeito", "IGOR NORMANDO", 25332.25, 18558.26),
                          ("2026-11", "vice-prefeito", "CASSIO ANDRADE", 24670.19, 18105.77)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))
        # só os cargos de mandato foram pedidos (SUBPREFEITO não)
        self.assertEqual({f["cargo"] for r, f in s.pedidos if r == "Site/DadosTableFolha/"},
                         {"PREFEITO MUNICIPAL", "VICE-PREFEITO"})

    def test_limite_de_meses(self):
        linhas, resumo = belem.coletar(ORGAO, 1, SessaoFalsa(), hoje=date(2026, 12, 5))
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_tabela(self):
        regs, ultima = belem.tabela(tabela([ln(2026, 1, "A", "PREFEITO MUNICIPAL", "1,00", "0,00", "0,00", "1,00")],
                                           paginas=3))
        self.assertEqual((regs[0]["Nome"], regs[0]["Vlr. Liq"], ultima), ("A", "R$ 1,00", 3))

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            belem.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
