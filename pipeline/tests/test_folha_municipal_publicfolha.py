"""Robô da página /public/folha/index.php (Limoeiro de Anadia), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import publicfolha as pf

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "AL", "municipio": "Limoeiro de Anadia", "orgao": "prefeitura", "ibge": "2704609",
         "link": "https://www.limoeirodeanadia.al.gov.br/pagina/5/folha-de-pagamentos"}


def linha(nome, cargo, bruto, liquido, mes, ano):
    return (f'<tr> <td title="{nome}">{nome[:5]}...</td> <td> ***640.294*** </td> <td> AGENTE POLITICO </td>'
            f' <td title="{cargo}">{cargo}</td> <td title="G.P">G.P</td> <td>R$\n {bruto}</td> <td>R$ 1,00</td>'
            f' <td>R$\n {liquido}</td> <td> {mes} </td> <td> {ano} </td> </tr>')


def pagina(ano, corpo):
    return ('<select id="select_pasta" name="select_pasta"><option value="2026" >2026</option>'
            f'<option value="2025" >2025</option></select><table><tbody>{corpo}</tbody></table>')


class SessaoFalsa:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        self.forms.append(form)
        ano = int((form or {}).get("select_pasta", 2026))
        if ano == 2026:
            return pagina(2026, linha("JAMES MARLAN", "PREFEITO", "25.000,00", "18.408,93", "janeiro", 2026)
                          + linha("ANA", "ASSESSOR", "2.000,00", "1.900,00", "janeiro", 2026))
        return pagina(2025, linha("JAMES MARLAN", "PREFEITO", "25.000,00", "18.000,00", "dezembro", 2025)
                      + linha("FELIPE", "VICE- PREFEITO", "20.000,00", "7.682,65", "dezembro", 2025))


class TestPublicFolha(unittest.TestCase):
    def test_ler(self):
        p = pagina(2026, linha("JAMES MARLAN", "PREFEITO", "25.000,00", "18.408,93", "janeiro", 2026))
        self.assertEqual(pf.anos(p), [2026, 2025])
        self.assertEqual(pf.ler(p), {(2026, 1): [{"nome": "JAMES MARLAN", "cargo": "PREFEITO", "bruto": "R$ 25.000,00",
                                                  "liquido": "R$ 18.408,93", "situacao": "AGENTE POLITICO"}]})

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = pf.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-01", "prefeito", "JAMES MARLAN", 25000.0, 18408.93),
                          ("2025-12", "prefeito", "JAMES MARLAN", 25000.0, 18000.0),
                          ("2025-12", "vice-prefeito", "FELIPE", 20000.0, 7682.65)])
        self.assertEqual(resumo["ultimo_mes"], "2026-01")


if __name__ == "__main__":
    unittest.main()
