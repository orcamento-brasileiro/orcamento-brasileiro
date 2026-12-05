"""Robô do Portal do Servidor de Guarulhos, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import guarulhos as g
from orcamento_pipeline.folha_municipal.robos._mensal import antes

ORGAO = {"uf": "SP", "municipio": "Guarulhos", "orgao": "prefeitura", "ibge": "3518800"}
A1, M1 = antes(date.today().year, date.today().month)   # o último mês publicado
A2, M2 = antes(A1, M1)

FORM = ('<select id="cargo"><option value="">--- SELECIONE --- </option ><option value="298">CHEFE DE GABINETE DO '
        'PREFEITO</option><option value="218">PREFEITO MUNICIPAL</option><option value="236">VICE - PREFEITO'
        '</option></select>')
CAB = ("<thead><tr><td>NOME (Cod. Funcional)</td><td>LOCAL</td><td>ADMISSÃO</td><td>DEMISSÃO</td><td>C.H.</td>"
       "<td>CARGO</td><td>COMISSIONAMENTO</td><td>REMUNERAÇÃO</td><td>ANTECIP</td><td>HON</td><td>ABONO</td>"
       "<td>FÉRIAS/13o.</td><td>CAT</td><td>REDUTOR</td><td>DESCONTOS</td><td>LÍQUIDO</td><td>REFERÊNCIA</td></tr>"
       "</thead>")


def linha(nome, cargo, rem, ferias, liq, ref):
    v = [nome, "GABINETE", "01/01/2025", "", "200", cargo, "", rem, "0.00", "0.00", "0.00", ferias, "0.00", "0.00",
         "1,000.00", liq, ref]
    return "<tr>" + "".join(f"<td>{x}</td>" for x in v) + "</tr>"


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            return FORM
        ref = f"{form['mes']}/{form['ano']}"
        if (int(form["ano"]), int(form["mes"])) not in ((A1, M1), (A2, M2)):
            return ""
        if form["cargo"] == "218":
            ferias = "5,000.00" if (int(form["ano"]), int(form["mes"])) == (A2, M2) else "0.00"
            return CAB + linha("LUCAS S. PROMESSIA (82937)", "PREFEITO MUNICIPAL", "29,562.46", ferias,
                               "21,430.60", ref) + "Pág: 1 / 1"
        if form["cargo"] == "236" and (int(form["ano"]), int(form["mes"])) == (A1, M1):
            return CAB + linha("THIAGO A. L. FONSECA (83023)", "VICE - PREFEITO", "17,889.66", "0.00", "8,822.73",
                               ref) + "Pág: 1 / 1"
        return CAB + "Pág: 1 / 1"


class TestGuarulhos(unittest.TestCase):
    def test_num_com_virgula_de_milhar(self):
        self.assertEqual(g.num("29,562.46"), 29562.46)
        self.assertEqual(g.num(" 0.00"), 0.0)
        self.assertIsNone(g.num(""))

    def test_cargos_de_mandato(self):
        self.assertEqual(g.cargos(FORM), [("218", "PREFEITO MUNICIPAL"), ("236", "VICE - PREFEITO")])

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = g.coletar(ORGAO, 12, s)
        c1, c2 = f"{A1}-{M1:02d}", f"{A2}-{M2:02d}"
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         sorted([(c1, "prefeito", "LUCAS S. PROMESSIA", 29562.46, 21430.6),
                                 (c1, "vice-prefeito", "THIAGO A. L. FONSECA", 17889.66, 8822.73),
                                 (c2, "prefeito", "LUCAS S. PROMESSIA", 29562.46, None)]))
        com_ferias = [x for x in linhas if x.competencia == c2][0]
        self.assertIn("férias/13º", com_ferias.situacao)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), (c1, 2))
        # só os códigos de prefeito e vice foram pedidos
        self.assertEqual({f["cargo"] for _, f in s.pedidos if f}, {"218", "236"})

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            g.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
