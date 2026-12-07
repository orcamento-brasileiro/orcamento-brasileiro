"""Robô da consulta de salários de São José dos Campos (só nome; cargo pelo TSE), sem rede."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import saojosedoscampos as sj
from orcamento_pipeline.folha_municipal.robos._mensal import antes

ORGAO = {"uf": "SP", "municipio": "São José dos Campos", "orgao": "prefeitura", "ibge": "3549904"}
A1, M1 = antes(date.today().year, date.today().month)
A2, M2 = antes(A1, M1)
ELEITOS = [("PREFEITO", "ANDERSON FARIAS FERREIRA"), ("VICE-PREFEITO", "WILKER DOS SANTOS LOPES"),
           ("VEREADOR", "FULANO VEREADOR")]
OCULTOS = ('<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="vs&amp;1" />'
           '<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="ev" />')
FORM = (OCULTOS + f'<select name="ctl00$cphConteudo$cmbPeriodo" id="ctl00_cphConteudo_cmbPeriodo">'
        f'<option value="{A1}{M1:02d}">a</option><option value="{A2}{M2:02d}">b</option></select>')


def tabela(per, *linhas):
    ano, mes = int(per[:4]), int(per[4:])
    t = OCULTOS + f"Sal&#225;rios de {sj._MES[mes]}/{ano} (filtrado)<table>"
    t += ('<tr align="center"><td align="left">Nome</td><td align="center">Tempo de Serviço (anos)</td>'
          '<td align="center">Remuneração do Mês (R$)</td><td align="center">Verba Eventual (R$)</td></tr>')
    for n, sal, ev in linhas:
        t += f'<tr><td align="left">{n}</td><td align="center">4</td><td align="right">{sal}</td>' \
             f'<td align="right">{ev}</td></tr>'
    return t + "</table>"


class SessaoFalsa:
    def __init__(self):
        self.filtros, self.per = [], None

    def texto(self, url, form=None):
        if form is None:
            return FORM
        assert form["__VIEWSTATE"] == "vs&1"
        if form["__EVENTTARGET"].endswith("btn_Pesquisar"):
            self.per = form["ctl00$cphConteudo$cmbPeriodo"]
            return tabela(self.per).replace(" (filtrado)", "")
        nome = form[sj.CAMPO_NOME]
        self.filtros.append(nome)
        if nome.startswith("ANDERSON"):   # o filtro é por trecho: vem também um homônimo mais longo
            ev = "3.000,00" if self.per == f"{A2}{M2:02d}" else "0,00"
            return tabela(self.per, ("ANDERSON FARIAS FERREIRA", "23.575,03", ev),
                          ("ANDERSON FARIAS FERREIRA JUNIOR", "5.000,00", "0,00"))
        return tabela(self.per, ("WILKER DOS SANTOS LOPES", "15.716,67", "0,00"))


class TestSaoJoseDosCampos(unittest.TestCase):
    def test_coleta_pelo_nome_do_tse(self):
        s = SessaoFalsa()
        with mock.patch.object(sj, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = sj.coletar(ORGAO, 12, s)
        c1, c2 = f"{A1}-{M1:02d}", f"{A2}-{M2:02d}"
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas),
                         sorted([(c1, "prefeito", "ANDERSON FARIAS FERREIRA", "PREFEITO (pelo nome, TSE 2024)",
                                  23575.03, None),
                                 (c1, "vice-prefeito", "WILKER DOS SANTOS LOPES",
                                  "VICE-PREFEITO (pelo nome, TSE 2024)", 15716.67, None),
                                 (c2, "prefeito", "ANDERSON FARIAS FERREIRA", "PREFEITO (pelo nome, TSE 2024)",
                                  23575.03, None),
                                 (c2, "vice-prefeito", "WILKER DOS SANTOS LOPES",
                                  "VICE-PREFEITO (pelo nome, TSE 2024)", 15716.67, None)]))
        self.assertIn("verba eventual", [x for x in linhas if x.competencia == c2 and x.mandato == "prefeito"][0]
                      .situacao)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), (c1, 2))
        self.assertNotIn("FULANO VEREADOR", s.filtros)   # vereador não é da prefeitura

    def test_sem_lista_do_tse(self):
        with mock.patch.object(sj, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            sj.coletar(ORGAO, 12, SessaoFalsa())

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            sj.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
