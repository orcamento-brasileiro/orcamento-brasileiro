"""Robô da Câmara de Piracicaba sem rede: páginas falsas de "Despesas de Gabinetes e Departamentos".

    uv run -q python -m unittest tests.test_folha_municipal_camarapiracicaba
"""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import camarapiracicaba as R

ORGAO = {"ibge": "3538709", "uf": "SP", "municipio": "Piracicaba", "orgao": "camara", "empresa": "camarapiracicaba",
         "link": R.URL}
GABS = {2026: ["Ver. Gesiel Alves Maria", "Ver. Silvia Maria Morales (Mandato Coletivo)"],
        2025: ["Ver. Gesiel Alves Maria", "Ver. Silvia Morales &quot;Mandato Coletivo&quot;", "Ver. Rai de Almeida"]}
NOMES = {1: ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho"],
         2: ["Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]}


def pagina(ano, sem, gab):
    opcoes = "".join(f'<option value="{g}">{g}</option>' for g in GABS.get(ano, []))
    corpo = ('<form method="post"><select id="gab" name="gab" style="w">' + opcoes + "</select>"
             '<input name="__RequestVerificationToken" type="hidden" value="tk" /></form>')
    if gab:
        if sem == 2 and ano == 2026:
            vals = ["(Qtde: 1) 18,500.000", "(Qtde: 2) 37,000.000", "(Qtde: 1) 16,033.330", "0.000", "0.000", "0.000"]
        elif ano == 2026 or (ano == 2025 and sem == 2):
            vals = ["18,500.000"] * 6
        else:
            vals = ["0.000"] * 6
        cab = "".join(f"<th>{n}</th>" for n in NOMES[sem])
        lin = "".join(f"<td>{v}</td>" for v in vals)
        corpo += ('<table class="mod1"><thead><tr><th>Evento</th>' + cab + "</tr></thead><tbody>"
                  '<tr><td style="text-align: left;">Loca&#xE7;&#xE3;o de ve&#xED;culo</td>' + lin + "</tr>"
                  '<tr><td style="text-align: left;">Subs&#xED;dio Vereador</td>' + lin + "</tr>"
                  '<tr><td style="text-align: left;">Sal&#xE1;rio Chefe Gab. Parlamentar</td>' + lin + "</tr>"
                  "</tbody></table>")
    return corpo


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        assert url == R.URL
        self.pedidos.append(form)
        if form is None:
            return pagina(2026, 2, "")
        assert form["__RequestVerificationToken"] == "tk"
        import html
        return pagina(form["ano"], form["sem"], html.unescape(form["gab"]) if form["gab"] else "")


class TestCamaraPiracicaba(unittest.TestCase):
    def test_subsidios(self):
        p = pagina(2026, 2, "Ver. X")
        self.assertEqual(R.subsidios(p), {7: (18500.0, 1), 8: (37000.0, 2), 9: (16033.33, 1)})
        self.assertEqual(R.gabinetes(p), GABS[2026])

    def test_nomes(self):
        self.assertEqual(R.nome_do_gabinete("Ver. Silvia Maria Morales (Mandato Coletivo)"),
                         ("Silvia Maria Morales", "mandato coletivo"))
        self.assertEqual(R.nome_do_gabinete("Ver. Valdir Vieira Marques (Paraná)"), ("Valdir Vieira Marques", ""))
        novos = ["Paulo Henrique Paranhos Ribeiro", "Raimunda Ferreira de Almeida", "José Everaldo Borges",
                 "Laércio Trevisan Junior", "Rerlison Teixeira de Rezende", "José Antonio Pereira"]
        self.assertEqual(R.canonico("Paulo H P Ribeiro", novos), "Paulo Henrique Paranhos Ribeiro")
        self.assertEqual(R.canonico("Rai de Almeida", novos), "Raimunda Ferreira de Almeida")
        self.assertEqual(R.canonico("Josef Borges", novos), "José Everaldo Borges")
        self.assertEqual(R.canonico("Laércio Trevisan Jr.", novos), "Laércio Trevisan Junior")
        self.assertEqual(R.canonico("Rerlison Texeira de Rezende", novos), "Rerlison Teixeira de Rezende")
        self.assertEqual(R.canonico("Zezinho Pereira", novos), "Zezinho Pereira")   # apelido: fica como está

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = R.coletar(ORGAO, 6, s, hoje=date(2026, 12, 6))
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["meses_publicados"], 6)
        comps = sorted({x.competencia for x in linhas})
        self.assertEqual(comps, ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"])
        ago = {x.nome: x for x in linhas if x.competencia == "2026-08"}
        self.assertEqual(ago["Gesiel Alves Maria"].bruto, 37000.0)
        self.assertEqual(ago["Gesiel Alves Maria"].situacao, "Qtde: 2")
        self.assertEqual(ago["Silvia Maria Morales"].situacao, "mandato coletivo; Qtde: 2")
        self.assertEqual({x.situacao for x in linhas if x.competencia == "2026-07"}, {"", "mandato coletivo"})
        self.assertTrue(all(x.mandato == "vereador" and x.liquido is None and x.orgao == "camara" for x in linhas))

    def test_ano_anterior_usa_os_nomes_do_ano_novo(self):
        linhas, resumo = R.coletar(ORGAO, 12, SessaoFalsa(), hoje=date(2026, 12, 6))
        self.assertEqual(resumo["meses_publicados"], 12)
        dez = {x.nome for x in linhas if x.competencia == "2025-12"}
        self.assertEqual(dez, {"Gesiel Alves Maria", "Silvia Maria Morales", "Rai de Almeida"})

    def test_prefeitura_nao(self):
        with self.assertRaises(SemConsulta):
            R.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
