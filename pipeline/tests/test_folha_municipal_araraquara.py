"""Robô do Gestão Transparente da Prefeitura de Araraquara, sem rede."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import araraquara as aq

ORGAO = {"uf": "SP", "municipio": "Araraquara", "orgao": "prefeitura", "ibge": "3503208"}
HOJE = date(2026, 12, 5)
ELEITOS = [("VICE-PREFEITO", "LUCIMEIRE DE FÁTIMA LAURINDO"), ("PREFEITO", "LUIS CLAUDIO LAPENA BARRETO"),
           ("VEREADOR", "FULANO DE TAL")]
ENTRADA = ("<html><form id='form'><input id='obj' name='obj' tipo='input' type='hidden' value='EPFGLJBIUL' "
           "valueType='variavel'></form></html>")


def linha(nome, mes, ano, tipo, bruto, liquido):
    tds = ["", nome, str(mes), str(ano), tipo, bruto, "0.0", "0.0", "0.0", "0.0", "988.07", "1.0", "0.0", bruto,
           liquido]
    return "<tr tipo='tr' class='corNao'>" + "".join(f"<td align='left'>{x}</td>" for x in tds) + "</tr>"


def grade(linhas, total):
    return (f'<input type="hidden" name="_gridAllRecords" id="_gridAllRecords" value="{total}">'
            "<table id=\"_gridTableLinhas\"><tr><th>Nome_Funcionario</th></tr>" + "".join(linhas) + "</table>")


MENSAL = "Folha de Pagamento Mensal"
DADOS = {"LUIS CLAUDIO LAPENA BARRETO": [linha("Luis Claudio Lapena Barreto", 10, 2026, MENSAL, "29325.0", "21609.42"),
                                         linha("Luis Claudio Lapena Barreto", 9, 2026, MENSAL, "29325.0", "21609.42"),
                                         linha("Luis Claudio Lapena Barreto Neto", 9, 2026, MENSAL, "1.0", "1.0")],
         "LUCIMEIRE DE": [linha("Lucimeire de Fatima Laurindo", 10, 2026, MENSAL, "15.12", "15.12"),
                          linha("Lucimeire de Fatima Laurindo", 10, 2026, MENSAL, "14662.5", "11031.24"),
                          linha("Lucimeire de Fatima Laurindo", 9, 2026, "", "0.0", "0.0")]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []
        self.lidas = 0

    def texto(self, url, form=None, **kw):
        self.pedidos.append(dict(form or {}))
        if url == aq.ENTRADA:
            return ENTRADA
        linhas = DADOS.get(form.get("inputS3"), [])
        if form["cmd"] == "getPage":   # a primeira página tem só 2 linhas; a navegação traz todas
            return grade(linhas[:2], len(linhas))
        if form["cmd"] == "navegacao":
            return grade(linhas, len(linhas))
        return "\r\n"


class TestAraraquara(unittest.TestCase):
    def test_eleitos_pelo_nome_uma_linha_por_mes(self):
        s = SessaoFalsa()
        with mock.patch.object(aq, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = aq.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2026-09", "prefeito", "Luis Claudio Lapena Barreto", 29325.0, 21609.42),
                          ("2026-10", "prefeito", "Luis Claudio Lapena Barreto", 29325.0, 21609.42),
                          ("2026-10", "vice-prefeito", "Lucimeire de Fatima Laurindo", 14662.5, 11031.24)])
        self.assertEqual({x.cargo for x in linhas},
                         {"PREFEITO (pelo nome, TSE 2024)", "VICE-PREFEITO (pelo nome, TSE 2024)"})
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # escolhe a visão, depois busca cada eleito da prefeitura (o vereador não) em todos os meses de 2024 a 2026
        self.assertEqual(s.pedidos[1]["tag"], "cbSelView")
        buscas = [p for p in s.pedidos if p.get("tag") == "ibPesquisar"]
        self.assertEqual([(p["inputS3"], p["inputI11"], p["inputI12"], p["inputI21"], p["inputI22"]) for p in buscas],
                         [("LUCIMEIRE DE", "1", "12", "2024", "2026"),
                          ("LUIS CLAUDIO LAPENA BARRETO", "1", "12", "2024", "2026")])
        self.assertTrue(all(p.get("obj") == "EPFGLJBIUL" for p in s.pedidos[1:]))

    def test_termo_de_busca_sem_acento(self):
        self.assertEqual(aq.termo("LUCIMEIRE DE FÁTIMA LAURINDO"), "LUCIMEIRE DE")
        self.assertEqual(aq.termo("JOSÉ"), "JOSÉ")

    def test_sem_eleitos_do_tse(self):
        with mock.patch.object(aq, "eleitos_2024", return_value=[]):
            with self.assertRaises(SemConsulta):
                aq.coletar(ORGAO, 12, SessaoFalsa(), hoje=HOJE)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            aq.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
