"""Testes do robô do Transparência Cidadão, sem rede: um portal falso que responde como o JSF/PrimeFaces de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_tcidadao
"""

from __future__ import annotations

import html
import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tcidadao

T = tcidadao.TABELA
P = tcidadao.P
TIPO, ANO, MES = P + "j_idt111", P + "j_idt114", P + "j_idt117"
FILTROS = [T + ":j_idt126:filter", T + ":j_idt132:filter", T + ":j_idt136:filter"]  # nome, contrato, função
DETALHE = "j_idt139"

# (ano, mês) -> [(nome, contrato, função, proventos, líquido)]
CAMARA = {
    (2026, 11): [("ANA", "ELETIVO", "VEREADOR(A)", "3.000,00", "2.751,42"),
                 ("BIA", "ELETIVO", "PRESIDENTE", "5.000,00", "3.537,51"),
                 ("CAIO", "COMISSIONADO", "ASSESSOR DE VEREADOR", "2.000,00", "1.800,00"),
                 ("DUDA", "ELETIVO", "VEREADOR(A)", "0,00", "0,00")],
    (2026, 10): [("ANA", "ELETIVO", "VEREADOR(A)", "3.000,00", "2.700,00")],
    # setembro sem folha; agosto com folha
    (2026, 8): [("ANA", "ELETIVO", "VEREADOR(A)", "2.900,00", "2.600,00")],
}
PREFEITURA = {
    (2026, 11): [("EVA", "ELETIVO", "PREFEITO MUNICIPAL", "17.964,00", "13.792,01"),
                 ("FABIO", "ELETIVO", "VICE- PREFEITO", "6.500,00", "5.218,57"),
                 ("GIL", "ELETIVO", "CONSELHEIRO TUTELAR", "3.000,00", "2.700,00"),
                 ("HUGO", "PRAZO INDETERMINADO", "SECRETARIO DO PREFEITO", "4.000,00", "3.500,00")]
    + [(f"SERV{i:02d}", "PRAZO INDETERMINADO", "AUXILIAR", "1.000,00", "900,00") for i in range(30)],
}


def _select(cid, opcoes):
    ops = "".join(f'<option value="{v}">{t}</option>' for v, t in opcoes)
    return f'<select id="{cid}_input" name="{cid}_input">{ops}</select>'


def _pagina(tipos=True, erro=False, tabela=True):
    tipos_ops = [("0", "Todas"), ("1", "Folha Mensal"), ("2", "Folha 13º Salário 1ª Parcela")] if tipos else []
    filtros = "".join(f'<input id="{f}" name="{f}" class="ui-column-filter" />' for f in FILTROS)
    aviso = "<label>Erro na conexão! Não foi possível conectar com Câmara para buscar os dados.</label>" if erro else ""
    return f"""<html><form id="formRh" name="formRh" method="post"
action="/faces/paginas/rh_novo.xhtml;jsessionid=ABC?idCidade=78">{aviso}
{_select(TIPO, tipos_ops)}{_select(ANO, [("2026", "2026"), ("2025", "2025")])}
{_select(MES, [(str(i), m) for i, m in enumerate(["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
          "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"])])}
{_select(P + "j_idt173", [("2026", "2026")])}
<div id="{T if tabela else "outra"}">{filtros}</div>
<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="vs0" />
</form></html>"""


class SessaoFalsa:
    """Guarda o mês aberto, o filtro e a página da tabela, como a view do JSF, e responde aos pedidos AJAX."""

    def __init__(self, folhas, pagina=None, por_pagina=2):
        self.folhas, self.pagina = folhas, pagina or _pagina()
        self.por_pagina = por_pagina
        self.ano, self.mes, self.filtro, self.primeiro = 2026, 11, ["", "", ""], 0
        self.lista_tela = []
        self.pedidos = []
        self.vs = 0

    def pedir(self, url, form=None, ajax=False):
        self.pedidos.append((url, form))
        if form is None:
            return 200, self.pagina
        assert ajax and form["javax.faces.ViewState"] == f"vs{self.vs}", "ViewState velho"
        assert url.startswith("https://www.transparenciacidadao.com.br/faces/paginas/rh_novo.xhtml;jsessionid=ABC")
        fonte = form["javax.faces.source"]
        if fonte == MES:
            assert ANO in form["javax.faces.partial.execute"]
            self.ano, self.mes = int(form[ANO + "_input"]), int(form[MES + "_input"]) + 1
            assert form[TIPO + "_input"] == "1", "pede a folha mensal"
            # como o portal: depois de um filtro, a tabela redesenhada ainda mostra a lista filtrada velha
            return self._tabela(self.lista_tela)
        if fonte == T and T + "_filtering" in form:
            self.filtro = [form[f] for f in FILTROS]
            self.primeiro = 0
            return self._tabela(self._filtrada())
        if fonte == T and T + "_pagination" in form:
            self.primeiro = int(form[T + "_first"])
            return self._tabela(self._filtrada())
        m = re.fullmatch(re.escape(T) + r":(\d+):" + DETALHE, fonte)
        if m:
            nome, _, _, prov, liq = self._filtrada()[int(m.group(1))]
            return 200, self._resposta("frmdlgDetalhePagamento", f"""<form id="frmdlgDetalhePagamento"><table><tbody>
<tr>
<td><span style="font-weight: bolder;">Seção</span></td>
<td>GABINETE</td>
</tr>
<tr>
<td><span style="font-weight: bolder;">Proventos</span></td>
<td>R$ {prov}</td>
</tr>
<tr>
<td><span style="font-weight: bolder;">INSS/IRRF</span></td>
<td>R$ 1,00</td>
</tr>
<tr>
<td><span style="font-weight: bolder;">Líquido</span></td>
<td>R$ {liq}</td>
</tr>
</tbody></table></form>""")
        raise AssertionError(f"pedido inesperado: {fonte}")

    def _filtrada(self):
        out = self.folhas.get((self.ano, self.mes), [])
        n, c, f = self.filtro
        return [r for r in out if n in r[0] and c in r[1] and f in r[2]]

    def _tabela(self, lista):
        self.lista_tela = lista
        if not lista:
            corpo = '<tr class="ui-datatable-empty-message"><td colspan="9">Não existe folha no período.</td></tr>'
        else:
            corpo = ""
            for i in range(self.primeiro, min(self.primeiro + self.por_pagina, len(lista))):
                nome, contrato, funcao, _, _ = lista[i]
                corpo += (f'<tr data-ri="{i}" class="ui-widget-content" role="row"><td>Folha Mensal</td><td>{100 + i}</td>'
                          f'<td>{nome}</td><td>01/01/2025</td><td></td><td>{contrato}</td><td>ELETIVO</td>'
                          f'<td>{funcao}</td><td><button id="{T}:{i}:{DETALHE}" name="{T}:{i}:{DETALHE}">'
                          f'<span>Detalhes</span></button><script>PrimeFaces.cw("CommandButton")</script></td></tr>')
        r = self._resposta(T, corpo)
        r = r.replace("</changes>", f'</changes><extension ln="primefaces" type="args">'
                                    f'{html.escape(chr(123) + chr(34) + "totalRecords" + chr(34) + ":" + str(len(lista)) + chr(125))}'
                                    f'</extension>')
        return 200, r

    def _resposta(self, alvo, conteudo):
        self.vs += 1
        return (f"<?xml version='1.0' encoding='UTF-8'?>\n<partial-response id=\"j_id1\"><changes>"
                f"<update id=\"{alvo}\"><![CDATA[{conteudo}]]></update>"
                f"<update id=\"j_id1:javax.faces.ViewState:0\"><![CDATA[vs{self.vs}]]></update></changes>"
                f"</partial-response>")


ORGAO_CAMARA = {"ibge": "3503109", "uf": "SP", "municipio": "Arandu", "orgao": "camara",
                "link": "https://www.transparenciacidadao.com.br/faces/paginas/rh.xhtml?idCidade=78"}
ORGAO_PREF = ORGAO_CAMARA | {"orgao": "prefeitura"}


def _coletar(orgao, folhas, meses=12, **kw):
    s = SessaoFalsa(folhas, **kw)
    portal = tcidadao.Portal(tcidadao.ler_link(orgao["link"]), s)
    return tcidadao.coletar(orgao, meses, portal=portal, hoje=date(2026, 12, 5)), s


class TestLink(unittest.TestCase):
    def test_variantes(self):
        url = "https://www.transparenciacidadao.com.br/faces/paginas/rh_novo.xhtml?idCidade="
        self.assertEqual(tcidadao.ler_link("https://transparenciacidadao.com.br/faces/paginas/rh.xhtml?idCidade=17"),
                         url + "17")
        self.assertEqual(tcidadao.ler_link("https://www.transparenciacidadao.com.br/faces/paginas/rh.xhtml?idCidade=75#"),
                         url + "75")
        self.assertEqual(tcidadao.ler_link("https://transparenciacidadao.com.br/?idCidade=51#"), url + "51")
        self.assertEqual(tcidadao.ler_link(
            "https://www.transparenciacidadao.com.br/faces/paginas/receitas.xhtml?idCidade=20"), url + "20")
        self.assertEqual(tcidadao.ler_link(
            "https://transparenciacidadao.com.br/cam-aguas-santa-barbara/faces/paginas/rh.xhtml"), url + "33")

    def test_sem_id(self):
        with self.assertRaises(SemConsulta):
            tcidadao.ler_link("https://www.transparenciacidadao.com.br/faces/paginas/rh.xhtml")
        with self.assertRaises(SemConsulta):
            tcidadao.ler_link("https://outro.com.br/?idCidade=3")


class TestColetar(unittest.TestCase):
    def test_camara(self):
        (linhas, resumo), _ = _coletar(ORGAO_CAMARA, CAMARA)
        nov = {(l.nome, l.cargo): l for l in linhas if l.competencia == "2026-11"}
        self.assertEqual(set(nov), {("ANA", "VEREADOR(A)"), ("BIA", "PRESIDENTE"), ("DUDA", "VEREADOR(A)")})
        self.assertEqual(nov[("ANA", "VEREADOR(A)")].bruto, 3000.0)
        self.assertEqual(nov[("ANA", "VEREADOR(A)")].liquido, 2751.42)
        self.assertEqual(nov[("BIA", "PRESIDENTE")].mandato, "vereador")   # contrato eletivo na Câmara
        self.assertEqual(nov[("DUDA", "VEREADOR(A)")].bruto, 0.0)
        out = sorted((l.competencia, l.nome, l.bruto) for l in linhas if l.competencia != "2026-11")
        # outubro e agosto: os valores são do mês aberto, não do anterior (setembro não tem folha)
        self.assertEqual(out, [("2026-08", "ANA", 2900.0), ("2026-10", "ANA", 3000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR(A)")
        self.assertTrue(all(l.empresa == "tcidadao" and l.situacao == "Folha Mensal" for l in linhas))

    def test_prefeitura_pagina_e_so_mandato(self):
        (linhas, _), s = _coletar(ORGAO_PREF, PREFEITURA, meses=1, por_pagina=20)
        self.assertEqual(sorted((l.mandato, l.nome, l.bruto) for l in linhas),
                         [("prefeito", "EVA", 17964.0), ("vice-prefeito", "FABIO", 6500.0)])
        # o conselheiro tutelar (eletivo) e o secretário do prefeito não entram; na prefeitura não se busca "ELETIV"
        self.assertFalse(any(f and f[FILTROS[1]] for _, f in s.pedidos if f))
        detalhes = [f for _, f in s.pedidos if f and f["javax.faces.source"].endswith(DETALHE)]
        self.assertEqual(len(detalhes), 2)

    def test_paginacao_do_filtro(self):
        folha = {(2026, 11): [(f"VER{i}", "ELETIVO", "VEREADOR", f"{1000 + i},00", "900,00") for i in range(5)]}
        (linhas, _), _ = _coletar(ORGAO_CAMARA, folha, meses=1, por_pagina=2)
        self.assertEqual(sorted((l.nome, l.bruto) for l in linhas), [(f"VER{i}", 1000.0 + i) for i in range(5)])

    def test_sem_folha_publicada(self):
        (linhas, resumo), s = _coletar(ORGAO_CAMARA, {})
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))
        self.assertLess(len(s.pedidos), 2 * tcidadao.MESES_VAZIOS + 2)   # desiste depois de meses vazios

    def test_sem_tipos_de_folha(self):
        with self.assertRaises(SemConsulta):
            tcidadao.Portal("https://x/rh_novo.xhtml", SessaoFalsa({}, pagina=_pagina(tipos=False)))

    def test_sem_tabela(self):
        with self.assertRaises(SemConsulta):
            tcidadao.Portal("https://x/rh_novo.xhtml", SessaoFalsa({}, pagina=_pagina(tabela=False)))

    def test_erro_de_conexao_do_portal(self):
        with self.assertRaises(ConnectionError):
            tcidadao.Portal("https://x/rh_novo.xhtml", SessaoFalsa({}, pagina=_pagina(erro=True)))


class TestLer(unittest.TestCase):
    def test_num(self):
        self.assertEqual(tcidadao._num("R$ 17.964,00"), 17964.0)
        self.assertEqual(tcidadao._num("R$ 0,00"), 0.0)
        self.assertIsNone(tcidadao._num(""))
        self.assertIsNone(tcidadao._num("30 Dia(s)"))


if __name__ == "__main__":
    unittest.main()
