"""Testes do robô da BSIT/SIGEP, sem rede: um portal falso que responde como o JSF/RichFaces de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_bsit
"""

from __future__ import annotations

import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import bsit

F = bsit.F
T = bsit.TABELA
CAB_COMPLETO = ["N.", "Matrícula", "Nome", "Cargo/Função", "Lotação", "Folha", "Dt. Admissão", "Dt. Exoneração",
                "Carga Horária", "Proventos", "Detalhes"]
CAB_BASE = ["N.", "Matrícula", "Nome", "Cargo/Função", "Lotação", "Folha", "Dt. Admissão", "Dt. Exoneração",
            "Carga Horária", "Vencimento Base"]

INSTITUICOES = [("", "SELECIONE"), ("1", "1 - PREFEITURA MUNICIPAL DE X"), ("2", "2 - CAMARA MUNICIPAL DE X"),
                ("3", "3 - FUNDO MUNICIPAL DE SAUDE")]
CARGOS = [("", "SELECIONE"), ("10", "998 - PREFEITO MUNICIPAL"), ("11", "999 - VICE-PREFEITO MUNIC."),
          ("12", "4 - VEREADOR"), ("13", "30 - PRESIDENTE DA CÂMARA"), ("14", "50 - SECRETARIO DO PREFEITO"),
          ("15", "60 - 1º SECRETARIO"), ("16", "70 - AUXILIAR")]
ADMISSOES = [("", "SELECIONE"), ("9", "Prefeito"), ("7", "Presidente da Câmara"), ("6", "Vereador"),
             ("8", "Vice-Prefeito"), ("2", "COMISSIONADO")]
FOLHAS = [("", "SELECIONE"), ("1", "FOLHA MENSAL"), ("2", "13º SALARIO"), ("4", "FOLHA COMPLEMENTAR")]

# (instituição, ano, mês) -> [(matrícula, nome, cargo id, admissão id, proventos, líquido)]
FOLHA = {
    ("2", 2026, 9): [(f"V{i}", f"VEREADOR {i:02d}", "12", "6", "6.988,59", "6.019,94") for i in range(12)]
    + [("P1", "PRESIDENTA", "13", "7", "9.000,00", "7.000,00"),
       ("S1", "SECRETARIO DA MESA", "15", "6", "6.988,59", "6.000,00"),    # vereador com cargo de outro nome
       ("A1", "ASSESSORA", "16", "2", "2.000,00", "1.800,00")],
    ("2", 2026, 8): [("V0", "VEREADOR 00", "12", "6", "6.900,00", "6.000,00")],
    # julho sem folha; junho com folha
    ("2", 2026, 6): [("V0", "VEREADOR 00", "12", "6", "6.800,00", "5.900,00")],
    ("1", 2026, 9): [("PR", "PREFEITA", "10", "9", "31.278,00", "22.000,00"),
                     ("VP", "VICE", "11", "8", "15.000,00", "11.000,00"),
                     ("SP", "SECRETARIO", "14", "2", "8.000,00", "6.000,00")]
    + [(f"X{i}", f"SERVIDOR {i}", "16", "2", "1.000,00", "900,00") for i in range(25)],
}
ROTULO_CARGO = dict(CARGOS)


def _select(nome, opcoes):
    ops = "".join(f'<option value="{v}">{t}</option>' for v, t in opcoes)
    return f'<select id="{F}:{nome}" name="{F}:{nome}" class="form-control" size="1">{ops}</select>'


def _tabela(linhas, cab, pagina, total, primeiro):
    ths = "".join(f'<th class="rich-table-subheadercell"><div>{c}</div></th>' for c in cab)
    trs = ""
    for i, (mat, nome, cargo, _, prov, _, *tipo) in enumerate(linhas):
        n = primeiro + i
        cel = {"N.": str(n + 1), "Matrícula": mat, "Nome": nome,
               "Cargo/Função": _rotulo(cargo) + " /", "Lotação": "GABINETE", "Folha": (tipo or ["FOLHA MENSAL"])[0],
               "Dt. Admissão": "01/01/2025", "Dt. Exoneração": "", "Carga Horária": "40 HORAS",
               "Proventos": "R$ " + prov, "Vencimento Base": "R$ " + prov, "Detalhes": ""}
        tds = "".join(f'<td class="rich-table-cell" id="{T}:{n}:j_id{179 + k}">{cel[c]}</td>'
                      if c != "Detalhes" else
                      f'<td class="rich-table-cell"><a href="#" id="{T}:{n}:j_id214" onclick="A4J.AJAX.Submit('
                      f"'{F}',event,{{'parameters':{{'{T}:{n}:j_id214':'{T}:{n}:j_id214'}} }} );return false;\">"
                      f"<img/></a></td>"
                      for k, c in enumerate(cab))
        trs += f'<tr class="rich-table-row rich-table-firstrow">{tds}</tr>'
    rol = (f'<div id="{bsit.ROLAGEM}"><table><tr><td>1</td><td>2</td></tr></table></div>' if total > 10 else "")
    return (f'<table id="{T}" class="rich-table"><thead class="rich-table-thead"><tr>{ths}</tr></thead>'
            f'<tbody id="{T}:tb">{trs}</tbody></table>{rol}')


def _rotulo(cargo_id):
    return re.sub(r"^\d+ - ", "", ROTULO_CARGO[cargo_id])


def _pagina(cab=CAB_COMPLETO, referencia="09/2026", instituicoes=INSTITUICOES, form=True, folhas=FOLHAS):
    corpo = (f'<form id="{F}" name="{F}" method="post" action="/portal/employee-transparency.jsf;jsessionid=ABC">'
             f'<input type="hidden" name="{F}" value="{F}" />{_select("institutions", instituicoes)}'
             f'<input id="{F}:reference" type="text" name="{F}:reference" value="{referencia}" class="form-control" />'
             f'{_select("position", CARGOS)}{_select("admissionTypeInput", ADMISSOES)}{_select("payrollTypeId", folhas)}'
             f'{_tabela([], cab, 1, 0, 0)}'
             f'<input type="hidden" name="javax.faces.ViewState" id="javax.faces.ViewState" value="j_id1" /></form>'
             if form else "<p>nada</p>")
    modal = (f'<form id="{bsit.MODAL}"><input id="{bsit.MODAL}:name" type="text" value="" disabled="disabled" />'
             f'<input id="{bsit.MODAL}:reference" type="text" value="11/2026" disabled="disabled" /></form>')
    return f"<html><a href='/portal/employee-login.jsf'>Login</a>{corpo}{modal}</html>"


class SessaoFalsa:
    """Guarda a última consulta e a página, como a view do JSF, e responde aos POSTs A4J."""

    def __init__(self, folha=FOLHA, pagina=None, cab=CAB_COMPLETO, folhas=FOLHAS, folha_id="1"):
        self.folha, self.cab, self.folha_id = folha, cab, folha_id
        self.pagina = pagina or _pagina(cab, folhas=folhas)
        self.lista, self.primeiro, self.ref = [], 0, None
        self.pedidos = []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            return 200, self.pagina
        assert url == "https://x.sigep.com.br/portal/employee-transparency.jsf;jsessionid=ABC", url
        assert form["AJAXREQUEST"] == "_viewRoot" and form["javax.faces.ViewState"] == "j_id1"
        assert form[f"{F}:payrollTypeId"] in (self.folha_id, "")   # "" = todas as folhas
        if f"{F}:employeeTransparencyFind" in form:
            mes, ano = form[f"{F}:reference"].split("/")
            self.ref = form[f"{F}:reference"]
            todos = self.folha.get((form[f"{F}:institutions"], int(ano), int(mes)), [])
            cargo, adm = form[f"{F}:position"], form[f"{F}:admissionTypeInput"]
            mensal = form[f"{F}:payrollTypeId"] != ""
            self.lista = [x for x in todos if (not cargo or x[2] == cargo) and (not adm or x[3] == adm)
                          and (not mensal or (x[6:] or ["FOLHA MENSAL"])[0] == "FOLHA MENSAL")]
            # Como o RichFaces: a página da consulta anterior fica (se a lista nova tiver essa página).
            self.primeiro = self.primeiro if self.primeiro < len(self.lista) else 0
        elif bsit.ROLAGEM in form:
            self.primeiro = min((int(form[bsit.ROLAGEM]) - 1) * 10, max(len(self.lista) - 1, 0) // 10 * 10)
        else:
            botao = next(k for k in form if k.startswith(T + ":"))
            n = int(botao.split(":")[2])
            mat, nome, _, _, prov, liq = self.lista[n][:6]
            return 200, (f'<?xml version="1.0"?><html><form id="{bsit.MODAL}">'
                         f'<input id="{bsit.MODAL}:name" type="text" value="{nome}" disabled="disabled" />'
                         f'<input id="{bsit.MODAL}:reference" type="text" value="{self.ref}" disabled="disabled" />'
                         f'<input id="{bsit.MODAL}:occupation" type="text" value="X" disabled="disabled" />'
                         f'<input id="{bsit.MODAL}:salaryValue" type="text" value="{prov}" disabled="disabled" />'
                         f'<input id="{bsit.MODAL}:salaryLiquidValue" type="text" value="{liq}" disabled="disabled" />'
                         f'<input type="hidden" name="javax.faces.ViewState" value="j_id1" /></form></html>')
        pag = self.lista[self.primeiro:self.primeiro + 10]
        return 200, (f'<?xml version="1.0"?><html>{_tabela(pag, self.cab, 1, len(self.lista), self.primeiro)}'
                     f'<input type="hidden" name="javax.faces.ViewState" value="j_id1" /></html>')


def _orgao(tipo):
    return {"uf": "GO", "municipio": "X", "orgao": tipo, "ibge": "5200000", "empresa": "outra:sigep.com.br",
            "link": "https://x.sigep.com.br/portal/employee-transparency.jsf"}


def _portal(**kw):
    return bsit.Portal("https://x.sigep.com.br/portal/employee-transparency.jsf", SessaoFalsa(**kw))


class TestLink(unittest.TestCase):
    def test_link(self):
        self.assertEqual(bsit.ler_link("http://gestaopublica.camara.damolandia.bsit-br.com.br/portal/"
                                       "employee-transparency.jsf"),
                         "http://gestaopublica.camara.damolandia.bsit-br.com.br/portal/employee-transparency.jsf")
        self.assertEqual(bsit.ler_link("https://goiania.bsit-br.com.br/portal/employee-transparency-simplified.jsf"),
                         "https://goiania.bsit-br.com.br/portal/employee-transparency.jsf")
        with self.assertRaises(SemConsulta):
            bsit.ler_link("https://bsit-br.com.br.exemplo.com/portal/employee-transparency.jsf")

    def test_instituicoes(self):
        self.assertEqual([v for v, _ in bsit._instituicoes(INSTITUICOES, "camara")], ["2"])
        self.assertEqual([v for v, _ in bsit._instituicoes(INSTITUICOES, "prefeitura")], ["1"])
        ops = [("2", "3 - MUNICIPIO DE INDIARA"), ("9", "9 - FUNPRESI - INDIARA"),
               ("4", "4 - FUNPRESP DE PALMINOPOLIS")]
        self.assertEqual([v for v, _ in bsit._instituicoes(ops, "prefeitura")], ["2"])
        # Goiânia: uma instituição por secretaria; prefeito e vice estão na Secretaria de Governo
        goiania = [("1", "01 - SECRETARIA MUNICIPAL DE GOVERNO"), ("2", "02 - PROCURADORIA GERAL DO MUNICIPIO"),
                   ("13", "13 - CONTROLADORIA GERAL DO MUNICIPIO"), ("90", "51 - SECRETARIA MUNICIPAL DA CASA CIVIL"),
                   ("97", "91 - COMPANHIA DE ILUMINACAO DO MUNICIPIO DE GOIANIA"),
                   ("36", "110 - CIA DE PROCESSAMENTO DE DADOS DO MUNICIPIO DE GOIANIA"),
                   ("100", "130 - CAMARA MUNICIPAL DE GOIANIA"), ("19", "36 - INSTITUTO DE PREVIDÊNCIA DOS "
                                                                       "SERVIDORES DO MUNICÍPIO DE GOIÂNIA"),
                   ("8", "10 - SECRETARIA MUNICIPAL DE SAUDE"), ("66", "1000 - PREFEITURA DE GOIÂNIA")]
        self.assertEqual([v for v, _ in bsit._instituicoes(goiania, "prefeitura")], ["1", "90", "66"])
        self.assertEqual([v for v, _ in bsit._instituicoes(goiania, "camara")], ["100"])


class TestColeta(unittest.TestCase):
    def test_camara(self):
        linhas, resumo = bsit.coletar(_orgao("camara"), 3, portal=_portal(), hoje=date(2026, 12, 5))
        set9 = [x for x in linhas if x.competencia == "2026-09"]
        # 12 vereadores (duas páginas), a presidenta e o secretário da Mesa (achado pelo tipo de admissão);
        # a assessora não.
        self.assertEqual(len(set9), 14)
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertNotIn("ASSESSORA", {x.nome for x in linhas})
        pres = next(x for x in set9 if x.nome == "PRESIDENTA")
        self.assertEqual((pres.cargo, pres.bruto, pres.liquido), ("PRESIDENTE DA CÂMARA", 9000.0, 7000.0))
        mesa = next(x for x in set9 if x.nome == "SECRETARIO DA MESA")
        self.assertEqual((mesa.mandato, mesa.cargo, mesa.liquido), ("vereador", "1º SECRETARIO", 6000.0))
        v11 = next(x for x in set9 if x.nome == "VEREADOR 11")
        self.assertEqual((v11.bruto, v11.liquido, v11.situacao), (6988.59, 6019.94, "FOLHA MENSAL"))
        # julho sem folha é pulado; a partir da referência (09/2026), não de dezembro
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-06", "2026-08", "2026-09"])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-09", 3))
        self.assertEqual(resumo["cargos"], "1º SECRETARIO; PRESIDENTE DA CÂMARA; VEREADOR")

    def test_prefeitura(self):
        linhas, resumo = bsit.coletar(_orgao("prefeitura"), 1, portal=_portal(), hoje=date(2026, 12, 5))
        self.assertEqual({(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas},
                         {("PREFEITA", "prefeito", 31278.0, 22000.0), ("VICE", "vice-prefeito", 15000.0, 11000.0)})
        self.assertEqual(linhas[0].empresa, "bsit")

    def test_so_vencimento_base(self):
        p = _portal(cab=CAB_BASE)
        linhas, _ = bsit.coletar(_orgao("prefeitura"), 1, portal=p, hoje=date(2026, 12, 5))
        pref = next(x for x in linhas if x.mandato == "prefeito")
        self.assertEqual((pref.bruto, pref.liquido, pref.situacao), (31278.0, None, "FOLHA MENSAL (só vencimento base)"))
        # sem botão de detalhe, nenhum pedido de detalhe
        self.assertFalse(any(f and any(k.startswith(T + ":") for k in f) for _, f in p.s.pedidos))

    def test_pagina_guardada(self):
        # Depois de ir à página 2 de uma consulta, a consulta seguinte abre na página 2: o robô volta à 1.
        p = _portal()
        self.assertEqual(len(p.consultar("2", 2026, 9, cargo="12")), 12)
        self.assertEqual(p.s.primeiro, 10)
        self.assertEqual(len(p.consultar("2", 2026, 9, admissao="6")), 13)

    def test_subsidio_na_folha_de_ferias(self):
        # Julho: a Câmara pagou os vereadores só na folha de "Férias" (e o 13º de um deles); a mensal tem só
        # a assessora. O robô procura nas outras folhas e deixa de fora o 13º.
        folha = {("2", 2026, 7): [("V0", "VEREADOR 00", "12", "6", "6.988,59", "6.000,00", "Férias"),
                                  ("V0", "VEREADOR 00", "12", "6", "3.000,00", "2.900,00", "Folha Décimo Terceiro"),
                                  ("V1", "VEREADOR 01", "12", "6", "3.000,00", "2.900,00", "Folha Décimo Terceiro"),
                                  ("A1", "ASSESSORA", "16", "2", "2.000,00", "1.800,00", "FOLHA MENSAL")]}
        p = bsit.Portal("https://x.sigep.com.br/portal/employee-transparency.jsf",
                        SessaoFalsa(folha=folha, pagina=_pagina(referencia="07/2026")))
        linhas, resumo = bsit.coletar(_orgao("camara"), 1, portal=p, hoje=date(2026, 12, 5))
        self.assertEqual([(x.nome, x.bruto, x.liquido, x.situacao) for x in linhas],
                         [("VEREADOR 00", 6988.59, 6000.0, "Férias")])
        self.assertEqual(resumo["ultimo_mes"], "2026-07")

    def test_tipo_de_folha(self):
        for folhas, esperado in [([("", "SELECIONE"), ("2", "Vencimento Mensal"), ("3", "13ºSalario")], "2"),
                                 ([("", "SELECIONE"), ("2", "13º Salario"), ("1", "Salarios")], "1"),
                                 ([("", "SELECIONE"), ("2", "13º Salario")], "")]:
            p = bsit.Portal("https://x.sigep.com.br/portal/employee-transparency.jsf",
                            SessaoFalsa(folhas=folhas, folha_id=esperado))
            self.assertEqual(p.folha, esperado)

    def test_sem_folha(self):
        linhas, resumo = bsit.coletar(_orgao("camara"), 12, portal=_portal(folha={}), hoje=date(2026, 12, 5))
        self.assertEqual((linhas, resumo["meses_publicados"]), ([], 0))

    def test_sem_formulario(self):
        with self.assertRaises(SemConsulta):
            bsit.Portal("https://x.sigep.com.br/portal/employee-transparency.jsf",
                        SessaoFalsa(pagina=_pagina(form=False)))

    def test_sem_instituicao(self):
        p = bsit.Portal("https://x.sigep.com.br/portal/employee-transparency.jsf",
                        SessaoFalsa(pagina=_pagina(instituicoes=[("", "SELECIONE"), ("3", "3 - FUNDEB")])))
        with self.assertRaises(SemConsulta):
            bsit.coletar(_orgao("camara"), 1, portal=p, hoje=date(2026, 12, 5))


if __name__ == "__main__":
    unittest.main()
