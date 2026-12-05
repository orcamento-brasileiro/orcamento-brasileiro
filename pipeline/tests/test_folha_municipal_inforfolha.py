"""Testes do robô da Inforfolha, sem rede: um portal JSF falso no formato do real.

    uv run -q python -m unittest tests.test_folha_municipal_inforfolha
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import inforfolha

F = "formrRemuneraoCaoadastro"
T = f"{F}:j_idt28:dataTableFuncionarioLotacaoLancamento"
A = f"{F}:j_idt28:cargoIdAutoComplete"
B = f"{F}:j_idt28:j_idt66"
COLUNAS = ["Matrícula", "CPF", "Nome", "Admissão", "Demissão", "Cargo", "Função", "CBO", "Lotação", "Vínculo",
           "Carga Horária", "Folha", "Ano", "Período", "Valor Bruto", "Desconto", "Líquido"]
LINK = "http://www.inforfolha.com.br/inforfolha/contracheque/servidornominal.xhtml?token=6be3c3c4-78a6-4230-a240-1f7897930fae"
PERIODOS = ["DEZEMBRO - 2026", "NOVEMBRO - 2026", "OUTUBRO - 2026", "13º SALÁRIO - 2025", "DEZEMBRO - 2025"]


def _linha(nome, cargo, funcao, folha, ano, mes, bruto, liquido, matricula="1-1"):
    return [matricula, "***.123.456.**-**", nome, "01/01/2025", "", cargo, funcao, "111120", "CAMARA", "ELETIVO",
            "40", folha, ano, mes, bruto, "100,00", liquido]


# cargo -> linhas em todos os meses, do mais novo para o mais velho
DADOS = {
    "c-ver": [_linha("ANA LIMA", "VEREADOR", "VEREADOR", "FOLHA DE PAGAMENTO", "2026", "NOVEMBRO", "7.917,30", "5.989,09"),
              _linha("ANA LIMA", "VEREADOR", "VEREADOR", "13° SALÁRIO - 1 PARCELA", "2026", "NOVEMBRO", "3.000,00",
                     "2.900,00"),
              _linha("ANA LIMA", "VEREADOR", "VEREADOR", "FÉRIAS", "2026", "OUTUBRO", "2.639,10", "2.539,10"),
              _linha("ANA LIMA", "VEREADOR", "VEREADOR", "FOLHA DE PAGAMENTO", "2026", "OUTUBRO", "7.917,30",
                     "5.989,09"),
              _linha("ANA LIMA", "VEREADOR", "VEREADOR", "FOLHA DE PAGAMENTO", "2025", "DEZEMBRO", "7.560,01",
                     "6.556,72")],
    "c-vice": [_linha("JOAO REIS", "VICE PREFEITO MUNICIPAL", "VICE-PREFEITO", "FOPAG - COMISSIONADOS", "2026",
                      "NOVEMBRO", "10.000,00", "7.442,38", "6336-1")],
    "c-pol": [_linha("RUI COSTA", "AGENTE POLITICO", "VEREADOR PRESIDENTE", "FOLHA", "2026", "OUTUBRO",
                     "9.000,00", "7.000,00", "9-1")],
}
CARGOS = {"PREFEIT": [("c-vice", "VICE PREFEITO MUNICIPAL"), ("c-sec", "SECRETARIO DO PREFEITO")],
          "VEREAD": [("c-ver", "VEREADOR"), ("c-ass", "ASSESSOR DE VEREADOR")],
          "POLITIC": [("c-pol", "AGENTE POLITICO"), ("c-mulher", "SECRETARIA DE POLITICAS PARA AS MULHERES")]}


def _trs(linhas):
    return "".join(f'<tr data-ri="{i}" class="ui-widget-content" role="row">'
                   + "".join(f'<td role="gridcell" style="font-size:10px;">{c}</td>' for c in r) + "</tr>"
                   for i, r in enumerate(linhas))


def _pagina(periodos=PERIODOS) -> str:
    opcoes = "".join(f'<option value="id-{i}">{p}</option>' for i, p in enumerate(periodos))
    cab = "".join(f'<th id="{T}:c{i}" class="ui-state-default" role="columnheader" aria-label="{c}">'
                  f'<span>{c}</span></th>' for i, c in enumerate(COLUNAS))
    return (f'<form id="{F}" name="{F}" method="post" action="/inforfolha/contracheque/remuneracao.xhtml;'
            f'jsessionid=ABC" enctype="application/x-www-form-urlencoded">'
            f'<td><label style="font-size:20px;font-weight:bold;">Órgão: </label></td>'
            f'<td><label id="{F}:j_idt23">CÂMARA MUNICIPAL DE TESTE</label></td>'
            f'<select id="{F}:periodo_input" name="{F}:periodo_input"><option value="">Selecione o Período</option>'
            f'{opcoes}</select>'
            f'<input id="{A}_input" name="{A}_input" type="text" /><input id="{A}_hinput" type="hidden" />'
            f'<button id="{B}" name="{B}" class="ui-button" onclick="PrimeFaces.ab({{s:&quot;{B}&quot;,'
            f'u:&quot;{T}&quot;}});return false;" type="submit"><span class="ui-button-text ui-c">'
            f'Buscar Servidor no Filtro</span></button>'
            f'<div id="{T}" class="ui-datatable"><table><thead id="{T}_head"><tr>{cab}</tr></thead>'
            f'<tbody id="{T}_data">{_trs([])}</tbody></table></div>'
            f'<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="vs0" />'
            f'</form>')


def _resposta(updates: dict[str, str]) -> bytes:
    ups = "".join(f'<update id="{k}"><![CDATA[{v}]]></update>' for k, v in updates.items())
    return (f"<?xml version='1.0' encoding='UTF-8'?><partial-response id=\"j_id1\"><changes>{ups}"
            f'<update id="j_id1:javax.faces.ViewState:0"><![CDATA[vs1]]></update></changes></partial-response>'
            ).encode()


class PortalFalso:
    def __init__(self, pagina=None):
        self.pagina = pagina or _pagina()
        self.chamadas = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.chamadas.append((url, corpo))
        if corpo is None:
            return 200, self.pagina.encode()
        assert url == "https://www.inforfolha.com.br/inforfolha/contracheque/remuneracao.xhtml;jsessionid=ABC"
        assert corpo["javax.faces.ViewState"] in ("vs0", "vs1")
        assert corpo[f"{F}:periodo_input"] == ""
        src = corpo["javax.faces.source"]
        if src == A:
            itens = "".join(f'<li data-item-value="{v}" data-item-label="{t}">{t}</li>'
                            for v, t in CARGOS.get(corpo[f"{A}_query"], []))
            return 200, _resposta({A: f"<ul>{itens}</ul>"})
        linhas = DADOS.get(corpo.get(f"{A}_hinput"), [])
        if src == B:
            return 200, _resposta({T: f'{_trs(linhas[:10])}<script>PrimeFaces.cw("DataTable","w",'
                                      f'{{id:"{T}",paginator:{{rows:10,rowCount:{len(linhas)},page:0}}}});</script>'})
        if src == T:
            ini, n = int(corpo[f"{T}_first"]), int(corpo[f"{T}_rows"])
            return 200, _resposta({T: _trs(linhas[ini:ini + n])})
        raise AssertionError(f"chamada inesperada: {src}")


ORGAO = {"ibge": "2107308", "uf": "MA", "municipio": "Nova Iorque", "orgao": "camara",
         "empresa": "outra:inforfolha.com.br", "link": LINK}


class TesteInforfolha(unittest.TestCase):
    def coletar(self, meses=12, pagina=None):
        falso = PortalFalso(pagina)
        p = inforfolha.Portal(LINK, falso)
        return falso, inforfolha.coletar(ORGAO, meses, p)

    def test_le_o_token_e_os_periodos(self):
        self.assertEqual(inforfolha.token(LINK), "6be3c3c4-78a6-4230-a240-1f7897930fae")
        with self.assertRaises(SemConsulta):
            inforfolha.token("https://www.inforfolha.com.br/inforfolha/")
        self.assertEqual(inforfolha.mes_do_periodo("MARÇO - 2026"), (2026, 3))
        self.assertIsNone(inforfolha.mes_do_periodo("13º SALÁRIO - 2020"))
        self.assertEqual(inforfolha.mes_do_periodo("Outubro 2026 - 2026"), (2026, 10))
        self.assertEqual(inforfolha.mes_do_periodo("Janeiro-2023 - 2023"), (2023, 1))
        self.assertEqual(inforfolha.mes_do_periodo("agosto - 2023"), (2023, 8))
        self.assertEqual(inforfolha.mes_do_periodo("NOVEMBRO", "2026"), (2026, 11))
        self.assertEqual(inforfolha.mes_do_periodo("Outubro 2026", "2026"), (2026, 10))
        for folha in ("FOLHA DE 13º FECHAMENTO", "13º SALÁRIO - FECHAMENTO", "Folha 13º Salario - Fechamento",
                      "13° SALÁRIO - FOPAG - 1 PARCELA", "DÉCIMO TERCEIRO"):
            self.assertTrue(inforfolha.eh_13(folha), folha)
        for folha in ("FOLHA NORMAL", "FOPAG - COMISSIONADOS 2013", "FÉRIAS"):
            self.assertFalse(inforfolha.eh_13(folha), folha)
        self.assertEqual(inforfolha.periodos(_pagina()), [(2026, 12), (2026, 11), (2026, 10), (2025, 12)])

    def test_coleta_os_eleitos_sem_13_e_sem_cpf(self):
        falso, (linhas, resumo) = self.coletar()
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["cargos"], "AGENTE POLITICO; VEREADOR; VICE PREFEITO MUNICIPAL")
        self.assertTrue(resumo["consulta"].endswith("remuneracao.xhtml?token=6be3c3c4-78a6-4230-a240-1f7897930fae"))
        por = {(x.nome, x.competencia, x.situacao): x for x in linhas}
        self.assertEqual(len(linhas), 6)   # o 13º fica de fora; as férias entram como outra folha
        ana = por[("ANA LIMA", "2026-11", "FOLHA DE PAGAMENTO")]
        self.assertEqual((ana.mandato, ana.cargo, ana.bruto, ana.liquido), ("vereador", "VEREADOR", 7917.3, 5989.09))
        self.assertEqual(ana.empresa, "inforfolha")
        self.assertIn(("ANA LIMA", "2026-10", "FÉRIAS"), por)
        self.assertIn(("ANA LIMA", "2025-12", "FOLHA DE PAGAMENTO"), por)
        vice = por[("JOAO REIS", "2026-11", "FOPAG - COMISSIONADOS")]
        self.assertEqual(vice.mandato, "vice-prefeito")
        rui = por[("RUI COSTA", "2026-10", "FOLHA")]   # cargo genérico: o mandato vem da função
        self.assertEqual((rui.mandato, rui.cargo), ("vereador", "AGENTE POLITICO (VEREADOR PRESIDENTE)"))
        # nunca pede secretário nem assessor; o CPF não passa por nenhuma linha
        pedidos = {c.get(f"{A}_hinput") for _, c in falso.chamadas if c}
        self.assertNotIn("c-sec", pedidos)
        self.assertNotIn("c-ass", pedidos)
        self.assertNotIn("c-mulher", pedidos)
        self.assertFalse(any("123.456" in str(v) for x in linhas for v in vars(x).values()))

    def test_respeita_o_numero_de_meses(self):
        _, (linhas, resumo) = self.coletar(meses=2)   # dezembro (sem folha ainda) e novembro de 2026
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_token_pelo_site_quando_o_link_vem_sem(self):
        class Site:
            def chamar(self, url, corpo=None, cabecalhos=None):
                if url == "https://sucupira.ma.gov.br/transparencia":
                    return 200, (b'<a href="http://www.icontroler.com.br/inforfolha/contracheque/remuneracao.xhtml'
                                 b'?token=6d6146da-e176-46d2-91cd-401b6ffe9f34">Folha</a>')
                return 404, b""
        o = ORGAO | {"link": "http://www.icontroler.com.br/inforfolha/contracheque/remuneracao.xhtml",
                     "site": "https://sucupira.ma.gov.br/"}
        self.assertEqual(inforfolha.link_do_site(o, Site()),
                         "https://www.inforfolha.com.br/inforfolha/contracheque/remuneracao.xhtml"
                         "?token=6d6146da-e176-46d2-91cd-401b6ffe9f34")
        with self.assertRaises(SemConsulta):
            inforfolha.link_do_site(o | {"site": "https://outro.ma.gov.br"}, Site())

    def test_sem_periodos_e_sem_formulario(self):
        with self.assertRaises(SemConsulta):
            self.coletar(pagina=_pagina(periodos=[]))
        with self.assertRaises(SemConsulta):
            inforfolha.Portal(LINK, PortalFalso("<html>token inválido</html>"))

    def test_para_de_paginar_quando_passa_da_janela(self):
        velhas = [_linha("ANA LIMA", "VEREADOR", "VEREADOR", "FOLHA", "2020", "JANEIRO", "1,00", "1,00")] * 500
        antigo = DADOS["c-ver"]
        DADOS["c-ver"] = antigo + velhas
        try:
            falso, (linhas, _) = self.coletar()
        finally:
            DADOS["c-ver"] = antigo
        paginas = [c for _, c in falso.chamadas if c and c["javax.faces.source"] == T and c[f"{A}_hinput"] == "c-ver"]
        self.assertEqual(len(paginas), 2)
        self.assertFalse(any(x.competencia.startswith("2020") for x in linhas))


if __name__ == "__main__":
    unittest.main()
