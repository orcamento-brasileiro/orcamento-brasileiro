"""Testes do robô do Transparência 131 (impublicacoes.org), sem rede: páginas falsas no formato da de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_impublicacoes
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import impublicacoes as R

FORM = ('<form action="folhapag_rh.php?id=ba_pm_x" method="post" name="frm_receita" id="frm_receita">'
        '<table><tr><th>Nome<br /><input type="tex" name="nm_servidor"></th></tr>'
        '<tr><th>Regime<br /><select name="regime"><option value="6">6 - Agente Político</option></select></th>'
        '</tr></table></form>')
CABECALHO = ("<tr class='header'><th>Matrícula</th><th>Nome</th><th>Dt. Admis.</th><th>C.Hora</th><th>Cargo</th>"
             "<th>Regime</th><th>Lotação</th><th>Valor Base</th><th>Provento</th><th>Descontos</th>"
             "<th>IRRF/INSS</th><th>Líquido</th><th>Info</th></tr>")


def _linha(mat, nome, cargo, regime, provento, liquido):
    detalhe = (f"<div id='print' style='display:none'><div id='container'><div>"
               f"<p><strong>Matrícula:</strong> {mat}</p><p><strong>Nome:</strong> {nome}</p>"
               f"<p><strong>Provento:</strong> {provento}</p></div></div></div>")
    return (f"<tr><td>{mat}</td><td>{nome}</td><td>0</td><td>40</td><td>{cargo}   </td><td>{regime}</td>"
            f"<td>LOTACAO</td><td>{provento}</td><td style='text-align:center'>{provento}</td><td>1,00</td>"
            f"<td>1,00</td><td>{liquido}</td><td><a href='#'>Detalhes</a></td></tr>{detalhe}")


def _pagina(linhas, form=True, tabela=True):
    t = ""
    if tabela:
        t = ("<!--  <table width=\"100%\" border=\"1\" style=\"background:#FFF\">-->"
             f"<table id='mt' class='table'><thead>{CABECALHO}</thead>"
             + "".join(_linha(*ln) for ln in linhas) + "</tbody></table>")
    return f"<html>{FORM if form else ''}{t}</html>"


PREFEITURA = {
    (2026, 10): [(1, "ANA", "PREFEITO MUNICIPAL", "Agente Político", "22.500,00", "16.504,88"),
                 (2, "BETO", "VICE-PREFEITO", "Agente Político", "11.250,00", "4.530,13"),
                 (3, "CAIO", "CHEFE DE GABINETE DA PREFEITA", "Cargo em Comissão", "6.000,00", "4.973,39"),
                 (4, "DORA", "SECRETARIO MUNICIPAL DE SAUDE", "Agente Político", "9.371,45", "6.986,68"),
                 # a mesma linha duas vezes (o portal às vezes repete): conta uma
                 (1, "ANA", "PREFEITO MUNICIPAL", "Agente Político", "22.500,00", "16.504,88")],
    # setembro sem folha
    (2026, 8): [(1, "ANA", "PREFEITO MUNICIPAL", "Agente Político", "22.500,00", "16.000,00")],
}
CAMARA = {
    (2026, 11): [(9, "EVA", "VEREADORA", "Agente Político", "7.000,00", "5.500,00"),
                 (10, "FABIO", "PRESIDENTE", "Agente Político", "10.000,00", "7.900,00"),
                 (11, "GIL", "ASSESSOR DE VEREADOR", "Cargo em Comissão", "2.000,00", "1.800,00")],
}


class Falsa:
    """Responde aos POSTs como o servidor: a folha do mês pedido ou a tabela vazia."""

    def __init__(self, folhas, status=200, **kw):
        self.folhas, self.status, self.kw, self.pedidos = folhas, status, kw, []

    def postar(self, url, form):
        self.pedidos.append((url, form))
        ano, mes = int(form["ano"]), int(form["mes"])
        return self.status, _pagina(self.folhas.get((ano, mes), []), **self.kw)


ORGAO = {"uf": "BA", "municipio": "Carinhanha", "orgao": "prefeitura", "ibge": "2907103",
         "link": "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_pm_carinhanha"}


class TestLink(unittest.TestCase):
    def test_telas_do_mesmo_orgao(self):
        self.assertEqual(R.ler_link(ORGAO["link"]),
                         "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_pm_carinhanha")
        self.assertEqual(R.ler_link("http://impublicacoes.org/transparencia131/chart.php?id=ba_pm_lajedao"),
                         "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_pm_lajedao")
        self.assertEqual(R.ler_link("https://impublicacoes.org/transparencia131/folhapag.php?id=ba_cm_serra_preta"),
                         "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_cm_serra_preta")
        self.assertEqual(R.ler_link("https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_pm_pintadas#"),
                         "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_pm_pintadas")

    def test_link_ruim(self):
        with self.assertRaises(SemConsulta):
            R.ler_link("https://outro.com.br/folhapag_rh.php?id=ba_pm_x")
        with self.assertRaises(SemConsulta):
            R.ler_link("https://impublicacoes.org/transparencia131/folhapag_rh.php")


class TestFolha(unittest.TestCase):
    def test_le_so_as_colunas_que_interessam(self):
        f = R.ler_folha(_pagina(PREFEITURA[(2026, 10)]))
        self.assertEqual(len(f), 5)   # o quadro de detalhe não vira linha
        self.assertEqual(f[0], {"nome": "ANA", "cargo": "PREFEITO MUNICIPAL", "regime": "Agente Político",
                                "bruto": "22.500,00", "liquido": "16.504,88"})
        self.assertNotIn("matricula", f[0])

    def test_mes_vazio(self):
        self.assertEqual(R.ler_folha(_pagina([])), [])

    def test_sem_formulario_ou_tabela(self):
        with self.assertRaises(SemConsulta):
            R.ler_folha(_pagina([], form=False))
        with self.assertRaises(SemConsulta):
            R.ler_folha(_pagina([], tabela=False))


class TestColetar(unittest.TestCase):
    def test_prefeitura(self):
        s = Falsa(PREFEITURA)
        linhas, resumo = R.coletar(ORGAO, 2, sessao=s, hoje=date(2026, 12, 5))
        self.assertEqual([(ln.competencia, ln.mandato, ln.nome, ln.bruto, ln.liquido) for ln in linhas], [
            ("2026-10", "prefeito", "ANA", 22500.0, 16504.88),
            ("2026-10", "vice-prefeito", "BETO", 11250.0, 4530.13),
            ("2026-08", "prefeito", "ANA", 22500.0, 16000.0)])
        self.assertEqual(linhas[0].situacao, "Agente Político")
        self.assertEqual(linhas[0].empresa, "impublicacoes")
        self.assertEqual(linhas[0].ibge, 2907103)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE-PREFEITO")
        # dez, nov, out, set, ago; pede o mês inteiro (regime -1)
        self.assertEqual([(f["ano"], f["mes"], f["regime"]) for _, f in s.pedidos],
                         [("2026", "12", "-1"), ("2026", "11", "-1"), ("2026", "10", "-1"), ("2026", "9", "-1"),
                          ("2026", "8", "-1")])

    def test_camara_conta_a_mesa(self):
        o = ORGAO | {"orgao": "camara", "municipio": "Serra Preta",
                     "link": "https://impublicacoes.org/transparencia131/folhapag.php?id=ba_cm_serra_preta"}
        linhas, resumo = R.coletar(o, 1, sessao=Falsa(CAMARA), hoje=date(2026, 12, 5))
        self.assertEqual([(ln.mandato, ln.nome, ln.cargo) for ln in linhas],
                         [("vereador", "EVA", "VEREADORA"), ("vereador", "FABIO", "PRESIDENTE")])
        self.assertEqual(resumo["consulta"],
                         "https://impublicacoes.org/transparencia131/folhapag_rh.php?id=ba_cm_serra_preta")

    def test_13o_no_mesmo_mes_fica_de_fora(self):
        folha = {(2026, 12): [(1, "ANA", "PREFEITO", "Agente Político", "22.500,00", "10.561,49"),
                              (1, "ANA", "PREFEITO", "Agente Político", "22.500,00", "16.531,31")],
                 (2026, 11): [(1, "ANA", "PREFEITO", "Agente Político", "19.416,54", "14.269,37"),
                              (1, "ANA", "PREFEITO", "Agente Político", "9.708,27", "9.708,27")]}
        linhas, _ = R.coletar(ORGAO, 2, sessao=Falsa(folha), hoje=date(2026, 12, 5))
        self.assertEqual([(ln.competencia, ln.bruto, ln.liquido) for ln in linhas],
                         [("2026-12", 22500.0, 16531.31), ("2026-11", 19416.54, 14269.37)])
        self.assertEqual(linhas[1].situacao,
                         "Agente Político (fora: outro pagamento no mês, provável 13º, bruto 9.708,27)")

    def test_presidente_na_prefeitura_nao_conta(self):
        folha = {(2026, 12): [(1, "X", "PRESIDENTE", "Agente Político", "1,00", "1,00")]}
        linhas, resumo = R.coletar(ORGAO, 1, sessao=Falsa(folha), hoje=date(2026, 12, 5))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_sem_folha_ha_dois_anos(self):
        s = Falsa({(2021, 6): PREFEITURA[(2026, 10)]})
        with self.assertRaises(SemConsulta) as e:
            R.coletar(ORGAO, 12, sessao=s, hoje=date(2026, 12, 5))
        self.assertIn("24 meses", str(e.exception))
        self.assertEqual(len(s.pedidos), R.MESES_VAZIOS)

    def test_erro_http(self):
        with self.assertRaises(ConnectionError):
            R.coletar(ORGAO, 1, sessao=Falsa(PREFEITURA, status=403), hoje=date(2026, 12, 5))


if __name__ == "__main__":
    unittest.main()
