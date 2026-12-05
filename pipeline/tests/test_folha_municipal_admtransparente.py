"""Robô da administracaotransparente.com.br, sem rede: páginas falsas no formato do portal (JSF/PrimeFaces).

    uv run python -m unittest tests.test_folha_municipal_admtransparente
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from dataclasses import asdict

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import admtransparente as at

CPF = "***.***.**3-30"
MATRICULA = "****0550093"
LINK = ("https://administracaotransparente.com.br:8443/portaltransparencia/faces/v2/recursos_humanos/"
        "servidor_pensionista_listar.xhtml?p=GUARIBAS")
FINAL = "https://administracaotransparente.com.br" + at.CAMINHO + "?p=GUARIBAS"
ORGAO = {"ibge": "2204550", "uf": "PI", "municipio": "Guaribas", "orgao": "prefeitura",
         "empresa": "outra:administracaotransparente.com.br", "link": LINK}


def _br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _celula(v) -> str:
    return (f'<td role="gridcell" style="width: 8%"><table class="semBorda"> <tbody> <tr> <td>'
            f'<span class="textoTabela acessibilidade">{v}</span></td> </tr> </tbody> </table> </td>')


def _linhas(pessoas) -> str:
    """pessoas: (rk, ano, mês, nome, cargo, bruto, líquido)."""
    out = ""
    for i, (rk, ano, mes, nome, cargo, bruto, liq) in enumerate(pessoas):
        out += (f'<tr data-ri="{i}" data-rk="{rk}" class="ui-widget-content ui-datatable-even" role="row" '
                f'aria-selected="false">' + "".join(_celula(v) for v in (
                    ano, mes, nome, CPF, MATRICULA, cargo, "0,00", _br(bruto), _br(liq))) +
                f'<td role="gridcell" style="width: 4%"><table class="acessibilidade semBorda"><tbody><tr><td>'
                f'<button id="tbPrincipal:tabela:{i}:j_idt181" title="detalhes" type="submit"></button>'
                f'</td></tr></tbody></table> </td></tr>')
    return out


CABECALHO = "".join(f'<th id="tbPrincipal:tabela:h{i}" class="ui-state-default" role="columnheader"><span>{t}'
                    f'<input id="x{i}" type="text" /></span></th>'
                    for i, t in enumerate(["Ano", "Mês", "Servidor", "CPF", "Matrícula", "Cargo", "Venc. Base",
                                           "Venc. Total", "Venc. Líquido", ""]))


def _tabela(pessoas, total) -> str:
    return (f'<form id="tbPrincipal" name="tbPrincipal" method="post" action="{at.CAMINHO};jsessionid=ABC">'
            f'<div id="tbPrincipal:tabela" class="ui-datatable"><table role="grid"><thead>{CABECALHO}</thead>'
            f'<tbody id="tbPrincipal:tabela_data">{_linhas(pessoas)}</tbody></table>'
            f'<span class="ui-paginator-current">Exibindo de 1 a 15 no total de {total} - Página: 1/1</span>'
            f'</div></form>')


def _pagina(pessoas, total=None) -> str:
    filtros = "".join(f'<div><label id="filtrosLL:l{i}" class="ui-outputlabel ui-widget">{r}</label>'
                      f'<input id="filtrosLL:j_idt{i}" name="filtrosLL:j_idt{i}" type="text" /><script></script></div>'
                      for i, r in [(107, "Servidor"), (110, "Cargo Código"), (113, "Cargo Descrição"), (116, "Mês"),
                                   (119, "Ano")])
    return (f'<html><form id="filtrosLL" name="filtrosLL" method="post" action="{at.CAMINHO};jsessionid=ABC">'
            f'<input type="hidden" name="filtrosLL" value="filtrosLL" />{filtros}'
            f'<button id="filtrosLL:j_idt121" name="filtrosLL:j_idt121" type="submit"><span class="ui-button-text">'
            f'Buscar</span></button><button id="filtrosLL:j_idt122" type="submit">Limpar</button>'
            f'<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="VS-1" />'
            f'</form>{_tabela(pessoas, total if total is not None else len(pessoas))}</html>')


def _parcial(corpo: str, total: int, vs="VS-2") -> str:
    return ("<?xml version='1.0' encoding='UTF-8'?><partial-response id=\"j_id1\"><changes>"
            f'<update id="tbPrincipal"><![CDATA[{corpo}]]></update>'
            f'<update id="j_id1:javax.faces.ViewState:0"><![CDATA[{vs}]]></update>'
            f'<extension ln="primefaces" type="args">{{"totalRecords":{total}}}</extension></changes>'
            f'</partial-response>')


# A folha de todos os meses, só os eleitos (o resto da folha nunca chega ao robô pela busca por cargo).
ELEITOS = [
    (300, 2026, 10, "JOERCIO MATIAS", "PREFEITO", 16540.0, 5940.76),
    (301, 2026, 10, "JENILCA DIAS", "VICE-PREFEITO", 8270.0, 6208.99),
    (200, 2026, 9, "JOERCIO MATIAS", "PREFEITO", 16540.0, 5940.76),
    (201, 2026, 9, "JENILCA DIAS", "VICE-PREFEITO", 8270.0, 6208.99),
    (250, 2026, 9, "JENILCA DIAS", "VICE-PREFEITO", 4135.0, 4135.0),       # adiantamento do 13º (folha posterior)
    (100, 2026, 8, "JOERCIO MATIAS", "PREFEITO", 16540.0, 5940.76),
    (90, 2026, 8, "JOERCIO MATIAS", "PREFEITO", 0.01, 0.01),            # linha de centavo gerada antes da mensal
    (10, 2025, 1, "JOERCIO MATIAS", "PREFEITO", 14040.0, 5000.0),          # fora da janela de meses
    (11, 2026, 8, "MARIA SECRETARIA", "SECRETARIO DO PREFEITO", 5000.0, 4000.0),
]


class Falso:
    """Faz o papel da Sessao: guarda os pedidos e responde como o portal."""

    def __init__(self, eleitos=ELEITOS, primeira=None):
        self.eleitos = eleitos
        self.primeira = primeira if primeira is not None else [
            (999, 2026, 10, "ABIDAIL PEREIRA", "PROFESSOR", 2565.32, 2358.77)]
        self.pedidos = []
        self.filtro = None

    def get(self, url):
        self.pedidos.append(("GET", url, None))
        return FINAL, _pagina(self.primeira, 21050)

    def _achadas(self):
        return [p for p in self.eleitos if self.filtro and self.filtro in p[4]]

    def post(self, url, campos):
        self.pedidos.append(("POST", url, campos))
        if campos.get("javax.faces.source") == "filtrosLL:j_idt121":
            self.filtro = campos["filtrosLL:j_idt113"]
            ach = self._achadas()
            return _parcial(_tabela(ach[:15], len(ach)), len(ach))
        ach = self._achadas()
        ini, n = int(campos["tbPrincipal:tabela_first"]), int(campos["tbPrincipal:tabela_rows"])
        return _parcial(_linhas(ach[ini:ini + n]), len(ach), vs="VS-3")


class TesteLeitura(unittest.TestCase):
    def test_link(self):
        # o link fica como está (com a porta); quem leva ao endereço sem porta é o redirecionamento do portal
        self.assertEqual(at.ler_link(LINK), (FINAL.replace(".com.br/", ".com.br:8443/"), "GUARIBAS"))
        with self.assertRaises(SemConsulta):
            at.ler_link("https://administracaopublica.com.br/v2/folhadopiaui?token=1")

    def test_formulario_e_colunas(self):
        f = at.ler_formulario(_pagina([]))
        self.assertEqual(f["cargo"], "filtrosLL:j_idt113")
        self.assertEqual(f["buscar"], "filtrosLL:j_idt121")
        self.assertEqual(f["viewstate"], "VS-1")
        self.assertEqual(at._indices(f["colunas"]),
                         {"ano": 0, "mes": 1, "nome": 2, "cargo": 5, "bruto": 7, "liquido": 8})

    def test_linhas_sem_cpf(self):
        ls = at.ler_linhas(_linhas(ELEITOS[:1]), at._indices([]))
        self.assertEqual(ls, [{"rk": 300, "ano": 2026, "mes": 10, "nome": "JOERCIO MATIAS", "cargo": "PREFEITO",
                               "bruto": 16540.0, "liquido": 5940.76}])
        self.assertNotIn(CPF, json.dumps(ls))
        self.assertNotIn(MATRICULA, json.dumps(ls))

    def test_total(self):
        self.assertEqual(at.total(_parcial("", 117)), 117)
        self.assertEqual(at.total("Exibindo de 1 a 15 no total de 21050 - Página"), 21050)


class TesteColeta(unittest.TestCase):
    def test_coleta(self):
        s = Falso()
        linhas, resumo = at.coletar(ORGAO, 3, s)
        got = sorted((l.competencia, l.mandato, l.nome, l.bruto, l.liquido) for l in linhas)
        self.assertEqual(got, [
            ("2026-08", "prefeito", "JOERCIO MATIAS", 16540.0, 5940.76),
            ("2026-09", "prefeito", "JOERCIO MATIAS", 16540.0, 5940.76),
            ("2026-09", "vice-prefeito", "JENILCA DIAS", 8270.0, 6208.99),   # a linha do 13º ficou de fora
            ("2026-10", "prefeito", "JOERCIO MATIAS", 16540.0, 5940.76),
            ("2026-10", "vice-prefeito", "JENILCA DIAS", 8270.0, 6208.99),
        ])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertIn("2 linhas a mais", resumo["consulta"])
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertTrue(all(l.fonte == FINAL and l.empresa == "administracaotransparente" for l in linhas))
        self.assertNotIn(CPF, json.dumps([asdict(l) for l in linhas]))
        # os POSTs vão para o endereço depois do redirecionamento (sem a porta 8443), com o ViewState da página
        posts = [p for p in s.pedidos if p[0] == "POST"]
        self.assertTrue(posts)
        for _, url, campos in posts:
            self.assertTrue(url.startswith("https://administracaotransparente.com.br/portaltransparencia/"), url)
            self.assertNotIn(":8443", url)
        self.assertEqual(posts[0][2]["javax.faces.ViewState"], "VS-1")
        self.assertEqual(posts[0][2]["filtrosLL:j_idt113"], "PREFEIT")

    def test_paginacao(self):
        muitos = [(1000 + i, 2026, 10, f"VEREADOR {i:02d}", "VEREADOR(A)", 4236.0, 3839.1) for i in range(40)]
        s = Falso(eleitos=muitos)
        linhas, _ = at.coletar({**ORGAO, "orgao": "camara"}, 12, s)
        self.assertEqual(len(linhas), 40)
        pags = [c for m, _, c in s.pedidos if m == "POST" and c.get("tbPrincipal:tabela_pagination")]
        self.assertEqual([p["tbPrincipal:tabela_first"] for p in pags], ["0"])
        self.assertEqual(pags[0]["tbPrincipal:tabela_rows"], str(at.POR_PAGINA))
        self.assertEqual(pags[0]["javax.faces.ViewState"], "VS-2")

    def test_folha_vazia(self):
        with self.assertRaises(SemConsulta):
            at.coletar(ORGAO, 12, Falso(primeira=[]))

    def test_sem_filtro_de_cargo(self):
        class SemFiltro(Falso):
            def get(self, url):
                return FINAL, _pagina(self.primeira).replace("Cargo Descrição", "Lotação")
        with self.assertRaises(SemConsulta):
            at.coletar(ORGAO, 12, SemFiltro())


if __name__ == "__main__":
    unittest.main()
