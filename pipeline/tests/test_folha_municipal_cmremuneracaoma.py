"""Robô da remuneração nominal (/portal/portal-remuneracao-servidores) de Câmaras do Maranhão, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cmremuneracaoma as pr

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "MA", "municipio": "São João do Carú", "orgao": "camara", "ibge": "2111029",
         "link": "https://cmsaojoaodocaru.ma.gov.br/portal/portal-remuneracao-servidores"}
FORM = ('<form action="portal-remuneracao-servidores" method="POST"><select name="pesquisaMes"><option value="01">'
        'Janeiro</option></select><select class="custom-select" name="pesquisaAno" id="pesquisaAno">'
        '<option value="2026">2026</option><option value="2025">2025</option></select></form>')
CAB = ("<table><thead><tr><th>Período</th><th>Matrícula</th><th>Servidor</th><th>CPF</th><th>Cargo</th>"
       "<th>Lotação</th><th>CH</th><th>Admissão</th><th>Vl. Bruto</th><th>Desconto</th><th>Vl. Líquido</th></tr>"
       "</thead><tbody>")


def linha(periodo, nome, cargo, bruto, liq):
    return (f"<tr><td>{periodo}</td><td>51</td><td>{nome}</td><td>695******91</td><td>{cargo}</td><td>CAMARA</td>"
            f"<td>20</td><td>01/01/2025</td><td>{bruto}</td><td>1,00</td><td>{liq}</td></tr>")


class SessaoFalsa:
    def __init__(self, por_mes):
        self.por_mes, self.pedidos = por_mes, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((form, kw.get("cabecalhos")))
        if not form:
            return FORM
        chave = (int(form["pesquisaAno"]), int(form["pesquisaMes"]))
        return FORM + CAB + "".join(self.por_mes.get(chave, [])) + "</tbody></table>"


class TestPortalRemuneracao(unittest.TestCase):
    def test_ler_so_o_mes_pedido_e_sem_cpf(self):
        pagina = CAB + linha("Setembro/2026", "ALEX CAVALCANTE LIMA", "VEREADOR", "7.500,00", "3.105,68") + \
            linha("Agosto/2026", "OUTRO MES", "VEREADOR", "7.500,00", "3.000,00") + "</tbody></table>"
        self.assertEqual(pr.ler(pagina, 2026, 9), [
            {"nome": "ALEX CAVALCANTE LIMA", "cargo": "VEREADOR", "bruto": "7.500,00", "liquido": "3.105,68"}])
        self.assertEqual(pr.anos(FORM), {2026, 2025})
        self.assertEqual(pr.endereco("https://cmfernandofalcao.ma.gov.br/"),
                         "https://cmfernandofalcao.ma.gov.br/portal/portal-remuneracao-servidores")

    def test_coletar(self):
        s = SessaoFalsa({(2026, 10): [linha("Outubro/2026", "ALEX CAVALCANTE LIMA", "VEREADOR", "7.500,00",
                                            "3.105,68"),
                                      linha("Outubro/2026", "JOSE VIGIA", "VIGIA", "1.621,00", "1.499,43")]})
        linhas, resumo = pr.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ALEX CAVALCANTE LIMA", 7500.0, 3105.68)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertIsNone(s.pedidos[0][0])   # a primeira visita abre a sessão
        self.assertEqual(s.pedidos[1][1], {"Referer": ORGAO["link"]})

    def test_sem_formulario(self):
        class S:
            def texto(self, url, form=None, **kw):
                return "<html>manutenção</html>"
        with self.assertRaises(SemConsulta):
            pr.coletar(ORGAO, 12, S(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
