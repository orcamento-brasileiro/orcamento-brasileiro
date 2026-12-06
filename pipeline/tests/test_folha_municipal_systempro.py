"""Robô do portal da SystemPro (sys523), sem rede: páginas falsas no formato JSF/PrimeFaces do portal de Erechim."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import systempro as sp

LINK = "https://www.cidade.rs.gov.br:8181/sys523/publico/remuneracao.xhtml"
ORGAO = {"uf": "RS", "municipio": "Cidade", "orgao": "prefeitura", "ibge": "4307005", "link": LINK}
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def _select(nome, opcoes):
    ops = "".join(f'<option value="{v}">{t}</option>' for v, t in opcoes)
    return f'<select id="{nome}" name="{nome}" tabindex="-1">{ops}</select>'


PAGINA = ('<html><form id="j_idt13:j_idt14"><input type="hidden" name="javax.faces.ViewState" value="vs1" /></form>'
          '<form id="form1" name="form1">'
          + _select("form1:j_idt109_input", [("0", "PREFEITURA MUNICIPAL DE CIDADE"),
                                             ("1", "CAMARA MUNICIPAL DE VEREADORES DE CIDADE"),
                                             ("3", "ESTAGIÁRIOS - PREFEITURA MUNICIPAL DE CIDADE"),
                                             ("4", "INSTITUTO DE PREVIDÊNCIA - IPC")])
          + _select("form1:j_idt137_input", [(str(i + 1), m) for i, m in enumerate(MESES)])
          + _select("form1:j_idt142_input", [("2026", "2026"), ("2025", "2025")])
          + _select("form1:tipo_proc_input", [("5", "Folha de Pagamento"), ("7", "Férias"), ("10", "13o. Salário")])
          + _select("form1:vinculo_input", [("", "Todos"), ("E", "Efetivos"), ("P", "Agentes Políticos")])
          + '<input type="hidden" name="javax.faces.ViewState" value="vs1" /></form></html>')

CAB = ('<thead id="form1:tbl_head"><tr role="row"><th id="form1:tbl:j_idt176" class="clRowToggler"></th>'
       + "".join(f'<th id="form1:tbl:c{i}" aria-label="{t}"><span class="ui-column-title">{t}</span></th>'
                 for i, t in enumerate(["Nome do Servidor", "Função", "Lotação", "Regime Jurídico", "Admissão",
                                        "Rescisão", "Total de Proventos", "Imprimir"]))
       + "</tr></thead>")


def _linhas(pessoas, inicio=0):
    return "".join(
        f'<tr data-ri="{inicio + i}" class="ui-widget-content" role="row"><td class="clRowToggler"><div></div></td>'
        f"<td>{n}</td><td>{c}</td><td>Gabinete</td><td>Agente Político</td><td>01/01/2025</td><td></td>"
        f'<td class="right">{v}</td><td><button>Imprimir</button></td></tr>' for i, (n, c, v) in enumerate(pessoas))


def _resposta(pessoas, total, com_cabecalho=True):
    tbl = (f'<div id="form1:tbl"><table>{CAB if com_cabecalho else ""}<tbody id="form1:tbl_data">'
           f"{_linhas(pessoas)}</tbody></table></div>"
           f"<script>PrimeFaces.cw('DataTable','w',{{paginator:{{rows:10,rowCount:{total},page:0}}}});</script>")
    return f'<?xml version="1.0"?><partial-response><changes><update id="form1:tabela1"><![CDATA[{tbl}]]></update>' \
           "</changes></partial-response>"


PREFEITURA = {(2026, 11): [("PAULO POLIS", "Prefeito Municipal", "R$ 33.327,50"),
                           ("FLÁVIO TIRELLO", "Vice-Prefeito Municipal", "R$ 22.698,35"),
                           ("ANA SECRETÁRIA", "Secretário(a) Municipal", "R$ 15.518,68")],
              (2026, 10): [("PAULO POLIS", "Prefeito Municipal", "R$ 33.327,50")]}
CAMARA = {(2026, 11): [(f"VEREADOR {i:02d}", "Vereador" if i % 5 else "Vereador Suplente", "R$ 12.387,13")
                       for i in range(17)]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        return PAGINA

    def pedir(self, url, form=None, cabecalhos=None):
        self.pedidos.append(form)
        dados = CAMARA if form["form1:j_idt109_input"] == "1" else PREFEITURA
        pessoas = dados.get((int(form["form1:j_idt142_input"]), int(form["form1:j_idt137_input"])), [])
        if form.get("form1:tbl_pagination"):
            ini, n = int(form["form1:tbl_first"]), int(form["form1:tbl_rows"])
            corpo = _resposta(pessoas[ini:ini + n], len(pessoas), com_cabecalho=False)
        else:
            corpo = _resposta(pessoas[:10], len(pessoas))
        return 200, "text/xml", corpo.encode()


class Partes(unittest.TestCase):
    def test_endereco(self):
        self.assertEqual(sp.endereco("https://portal.x.rs.gov.br:8089/sys523/publico/index.xhtml"),
                         "https://portal.x.rs.gov.br:8089/sys523/publico/remuneracao.xhtml")
        with self.assertRaises(SemConsulta):
            sp.endereco("https://www.x.rs.gov.br/transparencia")

    def test_campos_pelas_opcoes(self):
        c = sp.campos(PAGINA, "camara")
        self.assertEqual(c["entidade"][:2], ("form1:j_idt109_input", "1"))
        self.assertEqual(c["mes"][1][3], "3")
        self.assertEqual(c["ano"][1], {2025, 2026})
        self.assertEqual(c["tipo"], ("form1:tipo_proc_input", "5"))
        self.assertEqual(c["vinculo"], ("form1:vinculo_input", "P"))
        # a prefeitura não pega a Câmara, os estagiários nem o instituto
        self.assertEqual(sp.campos(PAGINA, "prefeitura")["entidade"][1], "0")

    def test_tabela(self):
        regs, total = sp.tabela(_resposta(PREFEITURA[(2026, 11)], 3))
        self.assertEqual(total, 3)
        self.assertEqual(regs[1], {"nome": "FLÁVIO TIRELLO", "cargo": "Vice-Prefeito Municipal",
                                   "regime": "Agente Político", "bruto": "R$ 22.698,35", "liquido": None,
                                   "situacao": ""})


class Coletar(unittest.TestCase):
    def setUp(self):
        hoje = mock.patch("orcamento_pipeline.folha_municipal.robos._mensal.date")
        self.addCleanup(hoje.stop)
        d = hoje.start()
        d.today.return_value = date(2026, 12, 6)

    def test_prefeitura_so_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = sp.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "PAULO POLIS", 33327.5, None),
                          ("2026-11", "vice-prefeito", "FLÁVIO TIRELLO", 22698.35, None),
                          ("2026-10", "prefeito", "PAULO POLIS", 33327.5, None)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # só a folha mensal é pedida, e só dos agentes políticos depois do primeiro mês com eles
        self.assertTrue(all(f["form1:tipo_proc_input"] == "5" for f in s.pedidos))
        regimes = [f["form1:vinculo_input"] for f in s.pedidos]
        self.assertEqual(regimes[:3], ["P", "", "P"])   # 12/2026 vazio: tenta uma vez com todos os regimes
        self.assertEqual(set(regimes[3:]), {"P"})
        self.assertIn("agentes políticos", resumo["consulta"])

    def test_prefeito_fora_dos_agentes_politicos(self):
        class SemRegime(SessaoFalsa):
            def pedir(self, url, form=None, cabecalhos=None):
                if form.get("form1:vinculo_input") == "P" and form["form1:j_idt109_input"] == "0":
                    self.pedidos.append(form)
                    return 200, "text/xml", _resposta([], 0).encode()
                return super().pedir(url, form, cabecalhos)
        s = SemRegime()
        linhas, resumo = sp.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.nome) for x in linhas],
                         [("2026-11", "PAULO POLIS"), ("2026-11", "FLÁVIO TIRELLO"), ("2026-10", "PAULO POLIS")])
        self.assertIn("todos os regimes", resumo["consulta"])

    def test_camara_pagina_a_tabela(self):
        s = SessaoFalsa()
        linhas, resumo = sp.coletar({**ORGAO, "orgao": "camara"}, 12, s)
        self.assertEqual(len(linhas), 17)
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertIn("Vereador Suplente", resumo["cargos"])
        self.assertTrue(any(f.get("form1:tbl_pagination") for f in s.pedidos))

    def test_pagina_sem_formulario(self):
        s = SessaoFalsa()
        s.texto = lambda url, form=None, **kw: "<html>manutenção</html>"
        with self.assertRaises(SemConsulta):
            sp.coletar(ORGAO, 12, s)


if __name__ == "__main__":
    unittest.main()
