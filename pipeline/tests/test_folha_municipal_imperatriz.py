"""Robô do portal da Prefeitura de Imperatriz, sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import imperatriz as im

ORGAO = {"uf": "MA", "municipio": "Imperatriz", "orgao": "prefeitura", "ibge": "2105302",
         "link": "https://sti.imperatriz.ma.gov.br/remuneracao/?q=&mes_ano=todos"}
ELEITOS = [("PREFEITO", "RILDO DE OLIVEIRA AMARAL"), ("VICE-PREFEITO", "MARIA CAROLINE DUAILIBE BARROS GOMES"),
           ("VEREADOR", "FULANO VEREADOR")]
SELECT = """<select id="mes_ano" name="mes_ano" class="form-control"><option value="todos">Todos</option>
<option value="102026" >Outubro/2026</option><option value="092026" >Setembro/2026</option></select>"""


def cartao(nome, cargo, sit, bruto, liq):
    return f"""<article class="payroll-public-item"><a href="/remuneracao/1/" class="payroll-public-item__link">
<div class="payroll-public-item__cpf">MATRÍCULA: **139*-*</div>
<span class="payroll-public-item__name">NOME: {nome}</span>
<div class="payroll-public-item__role">CARGO: {cargo}</div>
<span class="payroll-public-item__meta-label">CPF</span><div class="payroll-public-item__meta-value">***.143.203-**</div>
<span class="payroll-public-item__meta-label">Situação</span><span class="payroll-public-status">
   {sit}
</span>
<div class="payroll-public-money__box"><span class="payroll-public-money__label">Bruto</span>
<div class="payroll-public-money__value">
  {bruto}
</div></div>
<div class="payroll-public-money__box"><span class="payroll-public-money__label">Desconto</span>
<div class="payroll-public-money__value">1,00</div></div>
<div class="payroll-public-money__box"><span class="payroll-public-money__label">L&iacute;quido</span>
<div class="payroll-public-money__value">{liq}</div></div>
</a></article>"""


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        if q.get("mes_ano") == "todos":
            return SELECT
        corpo = ""
        if q["q"] == "RILDO DE OLIVEIRA AMARAL":
            corpo = (cartao(q["q"], "PROF. ED. FISICA", "LICENCA PARA CARGO ELETIVO", "2.009,43", "1.328,88") +
                     cartao(q["q"], "PREFEITO", "Lotado", "22.000,00" if q["mes_ano"] == "102026" else "31.000,00",
                            "16.142,38"))
        elif q["q"] == "MARIA CAROLINE DUAILIBE BARROS GOMES" and q["mes_ano"] == "102026":
            corpo = cartao(q["q"], "VICE-PREFEITO", "Lotado", "16.500,00", "12.154,88")
        return SELECT + corpo


class TestImperatriz(unittest.TestCase):
    def test_busca_pelo_nome_dos_eleitos(self):
        s = SessaoFalsa()
        linhas, resumo = im.coletar(ORGAO, 12, s, hoje=date(2026, 12, 5), eleitos=ELEITOS)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas],
                         [("2026-10", "vice-prefeito", "MARIA CAROLINE DUAILIBE BARROS GOMES", 16500.0, 12154.88,
                           "Lotado"),
                          ("2026-10", "prefeito", "RILDO DE OLIVEIRA AMARAL", 22000.0, 16142.38, "Lotado"),
                          ("2026-09", "prefeito", "RILDO DE OLIVEIRA AMARAL", 31000.0, 16142.38, "Lotado")])
        self.assertEqual(resumo["meses_publicados"], 2)
        buscas = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query, keep_blank_values=True))["q"]
                  for u in s.urls}
        self.assertNotIn("FULANO VEREADOR", buscas)   # vereador não é buscado na prefeitura
        self.assertFalse(any("mes_ano=122026" in u or "mes_ano=112026" in u for u in s.urls))

    def test_sem_eleitos_nao_ha_como_buscar(self):
        with self.assertRaises(SemConsulta):
            im.coletar(ORGAO, 12, SessaoFalsa(), eleitos=[])

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            im.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), eleitos=ELEITOS)


if __name__ == "__main__":
    unittest.main()
