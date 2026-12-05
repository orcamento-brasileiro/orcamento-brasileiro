"""Testes do robô do w3dTransparencia, sem rede: uma grade falsa que responde como o ScriptCase de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_w3d
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import w3d

URL = "https://w3d.app.br/transparencia/camteste/Consulta_Folha_Servidor_Remuneracao/"
NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
             "Novembro", "Dezembro"]

# (ano, mês, nome, cargo, vínculo, bruto, líquido, tipos de folha dos lançamentos)
FOLHA = [
    (2026, 10, "ANA", "VEREADOR", "5 - Eletivo", "R$10.432,39", "R$5.150,01", ["NORMAL"]),
    (2026, 10, "BIA", "PRESIDENTE", "5 - Eletivo", "R$20.864,78", "R$14.068,39", ["NORMAL"]),
    (2026, 10, "CAIO", "ASSESSOR PARLAMENTAR", "6 - Cargo Comissionado", "R$3.242,00", "R$3.000,00", ["NORMAL"]),
    (2026, 9, "ANA", "VEREADOR", "5 - Eletivo", "R$10.432,39", "R$5.150,01", ["NORMAL"]),
    (2026, 9, "ANA", "VEREADOR", "5 - Eletivo", "R$0,00", "-R$2.597,96", ["EXTRA"]),
    (2026, 9, "BIA", "PRESIDENTE", "5 - Eletivo", "R$20.864,78", "R$14.068,39", ["NORMAL"]),
    (2025, 12, "ANA", "VEREADOR", "5 - Eletivo", "R$10.000,00", "R$5.000,00", ["NORMAL"]),
    (2025, 12, "ANA", "VEREADOR", "5 - Eletivo", "R$1.000,00", "R$900,00", ["NORMAL"]),
    (2025, 11, "DUDA", "VEREADOR", "5 - Eletivo", "R$10.000,00", "R$5.000,00", []),
    (2024, 12, "DUDA", "VEREADOR", "5 - Eletivo", "R$9.000,00", "R$4.000,00", ["NORMAL"]),
]
CARGOS = ["ASSESSOR PARLAMENTAR", "IDENTIFICAR", "PRESIDENTE", "VEREADOR"]
ANOS = ["2026", "2025", "2024"]


BR = ["<br>"]   # Lagoa do Ouro tem `<br>` depois do rótulo; Águas Belas, não


def _span(campo, n, valor, rotulo=None):
    r = f'<span class="scGridLabelOddFont css_{campo}_label">{rotulo}: </span>{BR[0]}' if rotulo else ""
    return f'<span id="id_sc_field_{campo}_{n}">{r}{valor}</span>'


def _grade(regs, primeiro=1):
    """O HTML da grade como o ScriptCase manda: cada registro e, embaixo, a subgrade de lançamentos, que tem um
    `anofolha` com numeração própria (colide com o da grade principal)."""
    partes, sub = [], 0
    for i, (ano, mes, nome, cargo, vinc, bruto, liq, tipos) in enumerate(regs, primeiro):
        partes.append(
            f'<TR id="SC_ancor{i}"><TD class="scInheritBg   css_anofolha_grid_line  sc-col-fld sc-col-fld-1" NOWRAP>'
            + _span("anofolha", i, ano, "ANO") + "</TD><TD>" + _span("mesdescricao", i, NOMES_MES[mes - 1], "MES")
            + _span("servidor", i, nome, "SERVIDOR") + _span("cpf_mascarado", i, "***.111.222-**", "CPF")
            + _span("dataadmissao", i, "01/01/2025", "ADMISSÃO") + _span("vinculo", i, vinc, "VÍNCULO")
            + _span("cargo", i, cargo, "CARGO") + "</TD><TD>" + _span("totalvantagens", i, bruto)
            + _span("totaldescontos", i, "R$1,00") + _span("valorliquido", i, liq) + "</TD></TR>"
            + f'<table id="apl_SubConsulta_Detalhe_Vantagens#?#{i}">')
        for t in tipos:
            sub += 1
            partes.append(
                f'<TD class="scInheritBg SubConsulta_Detalhe_Vantagens_css_anofolha_grid_line ">'
                f'<span id="id_sc_field_anofolha_{sub}">1999</span></TD>'
                f'<span id="id_sc_field_tipofolha_{sub}">{t}</span><span id="id_sc_field_descvantdesc_{sub}">SUBSIDIO</span>')
        partes.append("</table>")
    return "".join(partes)


def _pagina_inicial():
    return """<html><form name="F4"><input type="hidden" name="script_case_init" value="4321"/></form>
<table><tr><td>Registros não encontrados</td></tr></table></html>"""


def _add(opcoes):
    ops = '<OPTION value="##@@Todos">Todos</OPTION>' + "".join(
        f'<OPTION value="{o}##@@{o}">{o}</OPTION>' for o in opcoes)
    return json.dumps({"grid_add": [f"<div><SELECT id='x'>{ops}</SELECT></div>"]})


class SessaoFalsa:
    """Guarda os filtros e o tamanho da página, como a sessão do ScriptCase."""

    def __init__(self, folha=FOLHA, cargos=CARGOS, anos=ANOS, pagina=None):
        self.folha, self.cargos, self.anos = folha, cargos, anos
        self.pagina = pagina if pagina is not None else _pagina_inicial()
        self.filtros, self.qt, self.pedidos = {}, 10, []

    def _filtrados(self):
        out = []
        for r in self.folha:
            if "anofolha" in self.filtros and str(r[0]) != self.filtros["anofolha"]:
                continue
            if "cargo" in self.filtros and r[3] != self.filtros["cargo"]:
                continue
            out.append(r)
        return out

    def _resposta(self, primeiro):
        regs = self._filtrados()
        pagina = regs[primeiro - 1:primeiro - 1 + self.qt]
        corpo = _grade(pagina, primeiro) if pagina else "Registros não encontrados"
        barra = f"[{primeiro} a {primeiro + len(pagina) - 1} de {len(regs)} ]" if pagina else ""
        return 200, json.dumps({"setVar": [], "setValue": [{"field": "sc_grid_body", "value": corpo},
                                                           {"field": "sc_grid_toobar_bot", "value": barra}]})

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            assert url == URL
            return 200, self.pagina
        assert url == URL + "index.php" and form["script_case_init"] == "4321"
        if form["nmgp_opcao"] == "ajax_add_grid_search":
            return 200, _add(self.cargos if form["parm"] == "cargo" else self.anos)
        assert form["nmgp_opcao"] == "ajax_navigate"
        opc, parm = form["opc"], form["parm"]
        if opc == "grid_search":
            campo, resto = parm.split("_DYN_", 1)
            cond, valor = resto.split("_DYN_")
            assert cond == "eq"
            a, b = valor.split("##@@")
            assert a == b
            self.filtros[campo] = a
            return self._resposta(1)
        if opc == "muda_qt_linhas":
            self.qt = int(parm)
            return self._resposta(1)
        if opc == "rec":
            return self._resposta(int(parm))
        raise AssertionError(opc)


ORGAO = {"ibge": "2608602", "uf": "PE", "municipio": "Teste", "orgao": "camara",
         "link": "https://w3d.app.br/camteste/recursos-humanos/servidores-e-remuneracoes/"}


class TestW3d(unittest.TestCase):
    def test_consulta(self):
        self.assertEqual(w3d.consulta(ORGAO["link"]), URL)
        self.assertEqual(w3d.consulta(URL), URL)
        self.assertEqual(w3d.consulta("https://w3d.app.br/manari/"),
                         "https://w3d.app.br/transparencia/manari/Consulta_Folha_Servidor_Remuneracao/")
        with self.assertRaises(SemConsulta):
            w3d.consulta("https://outro.com.br/camteste/")
        with self.assertRaises(SemConsulta):
            w3d.consulta("https://w3d.app.br/")

    def test_num(self):
        self.assertEqual(w3d._num("R$10.432,39"), 10432.39)
        self.assertEqual(w3d._num("-R$2.597,96"), -2597.96)
        self.assertIsNone(w3d._num(""))

    def test_mandato_do_cargo(self):
        self.assertEqual(w3d.mandato_do_cargo("PRESIDENTE", True), "vereador")
        self.assertIsNone(w3d.mandato_do_cargo("PRESIDENTE", False))
        self.assertEqual(w3d.mandato_do_cargo("VICE PREFEITO", False), "vice-prefeito")
        self.assertEqual(w3d.mandato_do_cargo("PREFEITO", False), "prefeito")
        self.assertIsNone(w3d.mandato_do_cargo("ASSESSOR DO PREFEITO", False))
        self.assertIsNone(w3d.mandato_do_cargo("IDENTIFICAR", True))

    def test_ler_grade_nao_le_cpf_e_pega_o_ano_certo(self):
        regs = w3d.ler_grade(_grade(FOLHA[:3]))
        self.assertEqual([r["nome"] for r in regs], ["ANA", "BIA", "CAIO"])
        self.assertEqual(regs[0]["ano"], 2026)   # não o 1999 dos lançamentos
        self.assertEqual(regs[0]["mes"], 10)
        self.assertEqual(regs[1]["bruto"], 20864.78)
        self.assertEqual(regs[0]["tipos"], ["NORMAL"])
        for r in regs:
            self.assertNotIn("111.222", json.dumps(r))
            self.assertNotIn("01/01/2025", json.dumps(r))

    def test_rotulo_sem_br(self):
        BR[0] = ""
        try:
            regs = w3d.ler_grade(_grade(FOLHA[:2]))
        finally:
            BR[0] = "<br>"
        self.assertEqual([(r["ano"], r["mes"], r["nome"], r["cargo"]) for r in regs],
                         [(2026, 10, "ANA", "VEREADOR"), (2026, 10, "BIA", "PRESIDENTE")])

    def test_formato_desconhecido_vira_erro(self):
        s = SessaoFalsa()
        s.pagina = _pagina_inicial()
        antes = w3d.ler_grade
        w3d.ler_grade = lambda corpo: [r | {"mes": None} for r in antes(corpo)]
        try:
            with self.assertRaises(ValueError):
                w3d.coletar(ORGAO, 12, portal=w3d.Portal(URL, s))
        finally:
            w3d.ler_grade = antes

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = w3d.coletar(ORGAO, 4, portal=w3d.Portal(URL, s))
        por = {(l.nome, l.competencia): l for l in linhas}
        # 4 meses: out/26, set/26, dez/25 e nov/25 (dez/24 fica de fora)
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(set(por), {("ANA", "2026-10"), ("BIA", "2026-10"), ("ANA", "2026-09"), ("BIA", "2026-09"),
                                    ("ANA", "2025-12"), ("DUDA", "2025-11")})
        self.assertEqual(por[("BIA", "2026-10")].mandato, "vereador")
        self.assertEqual(por[("BIA", "2026-10")].bruto, 20864.78)
        # a folha EXTRA de set/26 não entra
        self.assertEqual(por[("ANA", "2026-09")].liquido, 5150.01)
        self.assertEqual(por[("ANA", "2026-09")].situacao, "NORMAL")
        # dois registros NORMAL no mesmo mês são somados
        self.assertEqual(por[("ANA", "2025-12")].bruto, 11000.0)
        self.assertEqual(por[("ANA", "2025-12")].situacao, "NORMAL (2 registros)")
        self.assertEqual(por[("DUDA", "2025-11")].situacao, "")
        self.assertTrue(all(l.empresa == "w3d" and l.fonte == URL and l.uf == "PE" for l in linhas))
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        # o assessor não é pedido; 2024 não é aberto (já havia 4 meses)
        cargos = [f["parm"] for _, f in s.pedidos if f and f.get("opc") == "grid_search"]
        self.assertNotIn("cargo_DYN_eq_DYN_ASSESSOR PARLAMENTAR##@@ASSESSOR PARLAMENTAR", cargos)
        self.assertNotIn("anofolha_DYN_eq_DYN_2024##@@2024", cargos)

    def test_paginacao(self):
        folha = [(2026, m, f"V{i}", "VEREADOR", "5 - Eletivo", "R$1.000,00", "R$900,00", ["NORMAL"])
                 for m in range(1, 11) for i in range(60)]
        s = SessaoFalsa(folha=folha)
        w3d.POR_PAGINA, antes = 100, w3d.POR_PAGINA
        try:
            linhas, resumo = w3d.coletar(ORGAO, 12, portal=w3d.Portal(URL, s))
        finally:
            w3d.POR_PAGINA = antes
        self.assertEqual(len(linhas), 600)
        self.assertEqual(resumo["meses_publicados"], 10)
        self.assertTrue(any(f and f.get("opc") == "rec" for _, f in s.pedidos))

    def test_sem_eleitos(self):
        s = SessaoFalsa(cargos=["ASSESSOR PARLAMENTAR"])
        linhas, resumo = w3d.coletar(ORGAO, 12, portal=w3d.Portal(URL, s))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 0)

    def test_pagina_sem_grade(self):
        with self.assertRaises(SemConsulta):
            w3d.Portal(URL, SessaoFalsa(pagina="<html>Página não encontrada</html>"))


if __name__ == "__main__":
    unittest.main()
