"""Robô da Seticons sem rede: respostas falsas da página JSF (PrimeFaces) do portal."""

import base64
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import seticons

F = "form_listagem_servidores"
T = F + ":listagem_servidores"
CNPJ = "01234567000189"
COD = base64.b64encode(CNPJ.encode()).decode()


def select(campo, opcoes):
    ops = "".join(f'<option value="{v}">{t}</option>' for v, t in [("", "Selecione")] + opcoes)
    return f'<select id="{F}:{campo}_input" name="{F}:{campo}_input">{ops}</select>'


PAGINA = (f'<form id="{F}" name="{F}" method="post">'
          + select("exercicios", [("2026", "2026"), ("2025", "2025")])
          + f'<button id="{F}:j_idt78" name="{F}:j_idt78" type="submit"><span>Aplicar Filtro</span></button>'
          + '<input type="hidden" name="javax.faces.ViewState" value="vs-1" /></form>')

CABECALHO = "".join(f'<th id="{T}:j{i}" class="ui-state-default" aria-label="{t}"><span>{t}</span></th>'
                    for i, t in enumerate(["Matrícula", "Nome", "CPF", "Cargo", "Vínculo", "Lotação/Secretaria",
                                           "Data Admissão", "Vantagens R$", "Descontos R$", "Líquido R$"]))


def tr(nome, cargo, bruto, liquido):
    cels = ["7", nome, "***.123.456-**", cargo, "Eletivo", "1001 - GABINETE", "01/01/2025", bruto, "100,00", liquido]
    return '<tr class="ui-widget-content">' + "".join(f"<td>{c}</td>" for c in cels) + "</tr>"


def parcial(miolo, vs="vs-2"):
    return ("<?xml version='1.0' encoding='UTF-8'?><partial-response id=\"j_id1\"><changes>"
            f"{miolo}<update id=\"j_id1:javax.faces.ViewState:0\"><![CDATA[{vs}]]></update></changes></partial-response>")


class PortalFalso(seticons.Seticons):
    """Uma prefeitura: 2026 com os meses 2 e 1 (e o 13º), 2025 com 12 e 11; prefeito, vice e um secretário."""

    def __init__(self, linhas_por_mes=None, cargos=None):
        super().__init__(sessao=object())
        self.pedidos = []
        self.cargos = cargos or [("1", "1 - 40 Hrs PREFEITO"), ("4", "4 - 40 HrsVICE-PREFEITO"),
                                 ("4", "4 - 40 Hrs VICE-PREFEITO"), ("9", "9 - 40 Hrs SECRETARIO DO PREFEITO")]
        self.linhas_por_mes = linhas_por_mes
        self.meses = {"2026": [("13", "Décimo Terceiro"), ("2", "Fevereiro"), ("1", "Janeiro")],
                      "2025": [("12", "Dezembro"), ("11", "Novembro")]}

    def linhas(self, ano, mes, cargo):
        if self.linhas_por_mes:
            return self.linhas_por_mes(ano, mes, cargo)
        if cargo == "1":
            return [tr("FULANO DE TAL", "40 Hrs PREFEITO", "20.000,00", f"15.{mes:03d},50")]
        if cargo == "4":
            return [tr("BELTRANA", "40 Hrs VICE-PREFEITO", "10.000,00", "8.000,00")]
        return [tr("SICRANO", "40 Hrs SECRETARIO DO PREFEITO", "9.000,00", "7.000,00")]

    def pedir(self, url, form=None, ajax=False):
        self.pedidos.append((url, form))
        if url == seticons.SERVIDORES.format(codigo=COD):
            return 200, PAGINA
        if url == seticons.INICIO:
            return 401, '<form id="form_inicial"><input name="javax.faces.ViewState" value="vs-0" /></form>'
        if url == seticons.INICIO_ACAO:
            itens = [("99999999000199", "Fundo Municipal de Saúde de Cidade Teste - PB"),
                     ("11111111000111", "Prefeitura Municipal de Cidade Teste de Cima - PB"),
                     (CNPJ, "Prefeitura Municipal de Cidade Teste - PB")]
            lis = "".join(f'<li data-item-value="{v}" data-item-label="{t}">{t}</li>' for v, t in itens)
            return 200, parcial(f'<update id="form_inicial:empresa"><![CDATA[<ul>{lis}</ul>]]></update>')
        assert url == seticons.ACAO and ajax
        assert form["javax.faces.ViewState"] in ("vs-1", "vs-2")
        ano = form[f"{F}:exercicios_input"]
        if form["javax.faces.source"] == f"{F}:exercicios":
            return 200, parcial(f'<update id="{F}:meses"><![CDATA[{select("meses", self.meses[ano])}]]></update>'
                                f'<update id="{F}:cargos"><![CDATA[{select("cargos", self.cargos)}]]></update>')
        mes, cargo = int(form[f"{F}:meses_input"]), form[f"{F}:cargos_input"]
        todas = self.linhas(ano, mes, cargo)
        if form["javax.faces.source"] == T:  # paginação
            ini, n = int(form[f"{T}_first"]), int(form[f"{T}_rows"])
            return 200, parcial(f'<update id="{T}"><![CDATA[{"".join(todas[ini:ini + n])}]]></update>')
        pags = max(1, -(-len(todas) // 20))
        corpo = "".join(todas[:20]) or '<tr class="ui-datatable-empty-message"><td colspan="10">Nenhum</td></tr>'
        tabela = (f'<div id="{F}:servidores"><table><thead id="{T}_head"><tr>{CABECALHO}</tr></thead>'
                  f'<tbody id="{T}_data" class="ui-datatable-data">{corpo}</tbody></table>'
                  f'<span class="ui-paginator-current">Páginas 1 de {pags}</span></div>')
        return 200, parcial(f'<update id="{F}:servidores"><![CDATA[{tabela}]]></update>')


ORGAO = {"uf": "PB", "municipio": "Cidade Teste", "orgao": "prefeitura", "ibge": "2599999", "site": "",
         "link": f"https://siteseticons.com.br/api/portal/{COD}/servidores"}


class TestSeticons(unittest.TestCase):
    def test_coleta_prefeito_e_vice_nos_ultimos_meses(self):
        p = PortalFalso()
        linhas, resumo = seticons.coletar(ORGAO, 3, p)
        self.assertEqual(resumo["consulta"], CNPJ)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(len(linhas), 6)  # prefeito e vice, 3 meses; o 13º e o secretário ficam de fora
        pref = [x for x in linhas if x.mandato == "prefeito" and x.competencia == "2026-02"][0]
        self.assertEqual((pref.nome, pref.cargo, pref.bruto, pref.liquido, pref.situacao),
                         ("FULANO DE TAL", "PREFEITO", 20000.0, 15002.5, "Eletivo"))
        self.assertEqual({x.mandato for x in linhas}, {"prefeito", "vice-prefeito"})
        self.assertEqual(pref.empresa, "seticons")
        self.assertNotIn("123.456", repr(linhas))  # o CPF mascarado não é guardado
        # o cargo 9 (secretário) nunca é pedido, e o código 4 repetido é pedido uma vez só
        pedidos = [f[f"{F}:cargos_input"] for _, f in p.pedidos if f and f.get("javax.faces.source", "").endswith("j_idt78")]
        self.assertEqual(sorted(set(pedidos)), ["1", "4"])
        self.assertEqual(len(pedidos), 6)

    def test_pagina_quando_passa_de_20(self):
        def muitos(ano, mes, cargo):
            return [tr(f"VEREADOR {i:02d}", "40 Hrs VEREADOR", "5.000,00", "4.000,00") for i in range(23)]
        p = PortalFalso(linhas_por_mes=muitos, cargos=[("2", "2 - 40 Hrs VEREADOR")])
        linhas, resumo = seticons.coletar(dict(ORGAO, orgao="camara"), 1, p)
        self.assertEqual(len(linhas), 23)
        self.assertEqual(len({x.nome for x in linhas}), 23)
        self.assertEqual(resumo["cargos"], "VEREADOR")

    def test_link_sem_codigo_usa_a_busca_de_instituicao(self):
        p = PortalFalso()
        orgao = dict(ORGAO, link="https://siteseticons.com.br/portal/faces/pages/despesa/servidor/inicio.xhtml")
        linhas, resumo = seticons.coletar(orgao, 1, p)
        self.assertEqual(resumo["consulta"], CNPJ)  # não pega o Fundo nem "Cidade Teste de Cima"
        self.assertEqual(len(linhas), 2)

    def test_sem_codigo_vira_sem_consulta(self):
        p = PortalFalso()
        orgao = dict(ORGAO, municipio="Outra Cidade",
                     link="https://siteseticons.com.br/portal/faces/pages/despesa/pessoal.xhtml")
        with self.assertRaises(SemConsulta):
            seticons.coletar(orgao, 1, p)

    def test_pagina_vazia_vira_sem_consulta(self):
        p = PortalFalso()
        p.pedir_original = p.pedir
        p.pedir = lambda url, form=None, ajax=False: (
            (200, PAGINA.replace(select("exercicios", [("2026", "2026"), ("2025", "2025")]), select("exercicios", [])))
            if url == seticons.SERVIDORES.format(codigo=COD) else p.pedir_original(url, form, ajax))
        with self.assertRaisesRegex(SemConsulta, "vazia"):
            seticons.coletar(ORGAO, 1, p)

    def test_lista_sem_valores_vira_sem_consulta(self):
        global CABECALHO
        antes = CABECALHO
        CABECALHO = CABECALHO.split('<th id="' + T + ':j7"')[0]  # sem vantagens, descontos e líquido
        try:
            with self.assertRaisesRegex(SemConsulta, "não mostra valores"):
                seticons.coletar(ORGAO, 1, PortalFalso())
        finally:
            CABECALHO = antes

    def test_limpar_cargo(self):
        self.assertEqual(seticons.limpar_cargo("2 - 40 Hrs VEREADOR(A)"), "VEREADOR(A)")
        self.assertEqual(seticons.limpar_cargo("40 HrsVEREADOR PRESIDENTE"), "VEREADOR PRESIDENTE")
        self.assertEqual(seticons.limpar_cargo("PREFEITO"), "PREFEITO")


if __name__ == "__main__":
    unittest.main()
