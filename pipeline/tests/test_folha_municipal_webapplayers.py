"""Robô dos portais "WebApp Layers" do Piauí e do Maranhão, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import webapplayers as wl

HOJE = date(2026, 12, 6)
CAMARA = {"uf": "PI", "municipio": "Bocaina", "orgao": "camara", "ibge": "2201804",
          "link": "https://bocaina.pi.leg.br/transparencia/servidores"}
PREFEITURA = {**CAMARA, "orgao": "prefeitura", "link": "https://exemplo.pi.gov.br/transparencia/folha-pagamento"}

CAB = ("<table class='datatable'><thead><tr><th>Número</th><th>Servidor</th><th>Cargo</th><th>Lotação</th>"
       "<th>Folha</th><th>Remunerção</th><th>R. Líquida</th><th>% Patronal</th></tr></thead><tbody>")


def pagina(mes, ano, regs):
    opts = "".join(f'<option value="{m:02d}" {"selected" if m == mes else ""}>M</option>' for m in range(1, 13))
    anos = "".join(f'<option value="{a}" {"selected" if a == ano else ""}>{a}</option>' for a in (2026, 2025))
    corpo = "".join(f"<tr><td>0001</td><td>{n}</td><td>{c}</td><td>GABINETE DO PREFEITO</td><td>{f}</td>"
                    f"<td>{b}</td><td>{l}</td><td>13,00</td></tr>" for n, c, f, b, l in regs)
    return (f'<form id="frm_search"><select name="mes">{opts}</select><select name="ano">{anos}</select></form>'
            f"{CAB}{corpo}</tbody></table>")


class SessaoFalsa:
    def __init__(self, folhas):
        self.folhas, self.urls = folhas, []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        if "?" not in url:
            return pagina(8, 2026, [])
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        mes, ano = int(q["mes"]), int(q["ano"])
        if ano not in (2026, 2025):
            return pagina(8, 2026, [("OUTRO", "VEREADOR(A)", "Normal", "1,00", "1,00")])   # o portal volta ao padrão
        return pagina(mes, ano, self.folhas.get((ano, mes), []))


class TestWebAppLayers(unittest.TestCase):
    def test_ler_e_folha_mensal(self):
        regs = wl.registros(pagina(9, 2026, [("ANA SOUZA", "VEREADOR(A)", "Normal", "3.800,00", "3.455,42"),
                                             ("ANA SOUZA", "VEREADOR(A)", "13º Salário", "3.800,00", "3.455,42"),
                                             ("BETO LICENCA", "VEREADOR", "Normal", "0,00", "0,00")]))
        self.assertEqual(regs, [{"nome": "ANA SOUZA", "cargo": "VEREADOR(A)", "bruto": "3.800,00",
                                 "liquido": "3.455,42"}])
        self.assertEqual(wl.selecionado(pagina(9, 2025, []), "mes"), "09")
        self.assertEqual(wl.selecionado(pagina(9, 2025, []), "ano"), "2025")

    def test_camara(self):
        s = SessaoFalsa({(2026, 10): [("ANA SOUZA", "VEREADOR(A)", "Normal", "3.800,00", "3.455,42"),
                                      ("JOSE PRESIDENTE", "PRESIDENTE DA CAMARA", "Normal", "5.700,00", "4.930,56"),
                                      ("MARIA ASSESSORA", "ASSESSOR", "Normal", "1.518,00", "1.400,00")]})
        linhas, resumo = wl.coletar(CAMARA, 12, s, hoje=HOJE)
        self.assertEqual(s.urls[0], "https://bocaina.pi.leg.br/transparencia/folha-pagamento")
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ANA SOUZA", 3800.0, 3455.42),
                          ("2026-10", "vereador", "JOSE PRESIDENTE", 5700.0, 4930.56)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 1))

    def test_prefeitura_fica_com_prefeito_e_vice(self):
        s = SessaoFalsa({(2026, 9): [("JOAO", "PREFEITO MUNICIPAL", "Normal", "14.000,00", "10.342,38"),
                                     ("PEDRO", "VICE PREFEITO", "Normal", "7.000,00", "5.463,75"),
                                     ("CHEFE", "CHEFE DE GABINETE", "Normal", "3.000,00", "2.700,00")]})
        linhas, _ = wl.coletar(PREFEITURA, 12, s, hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome) for x in linhas], [("prefeito", "JOAO"), ("vice-prefeito", "PEDRO")])

    def test_sem_formulario(self):
        class Vazia(SessaoFalsa):
            def texto(self, url, form=None, **kw):
                return "<html>Lista de Folha Pagamento</html>"
        with self.assertRaises(SemConsulta):
            wl.coletar(CAMARA, 12, Vazia({}), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
