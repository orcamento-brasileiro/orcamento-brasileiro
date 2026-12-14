"""Testes do robô do GPMOD (Oracle APEX), sem rede: um portal falso que responde como as páginas 1, 7 e 70.

    uv run -q python -m unittest tests.test_folha_municipal_gpmod
"""

from __future__ import annotations

import re
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gpmod

BASE = "https://gpmodx.presconinformatica.com.br/GPMODX/"
ENTIDADES = {"1": "PREFEITURA MUNICIPAL DE XIS", "2": "CÂMARA MUNICIPAL DE XIS", "3": "PREVIDÊNCIA DE XIS"}
MESES_PT = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
            "Novembro", "Dezembro"]

# entidade -> (ano, mês) -> [(matrícula, nome, cargo, bruto, desconto, líquido)]
FOLHA = {
    "1": {(2026, 10): [("1", "EVA", "9999-PREFEITO MUNICIPAL", "R$31.180,33", "R$10.577,93", "R$20.602,40"),
                       ("2", "FABIO", "99999-VICE-PREFEITO", "R$25.334,02", "R$8.530,25", "R$16.803,77"),
                       ("3", "GIL", "3001-ASSESSOR ESPECIAL DO PREFEITO", "R$15.000,00", "R$5.000,00", "R$10.000,00")]
          + [(str(100 + i), f"SERV{i:02d}", "4020-AUXILIAR", "R$1.000,00", "R$100,00", "R$900,00") for i in range(30)],
          (2026, 9): [("1", "EVA", "9999-PREFEITO MUNICIPAL", "R$31.180,33", "R$10.577,93", "R$20.602,40")],
          (2025, 12): [("1", "EVA", "9999-PREFEITO MUNICIPAL", "R$30.000,00", "R$10.000,00", "R$20.000,00")]},
    "2": {(2026, 11): [("7", "ANA", "43-VEREADOR", "R$16.917,23", "R$5.000,00", "R$11.917,23"),
                       ("8", "BIA", "44-VEREADOR (PRESIDENTE)", "R$20.000,00", "R$6.000,00", "R$14.000,00"),
                       ("9", "CAIO", "12-ASSESSOR DE VEREADOR", "R$5.000,00", "R$500,00", "R$4.500,00"),
                       ("10", "DITO", "50-VEREADOR(A) APOSENTADO(A)", "R$3.409,19", "R$0,00", "R$3.409,19")]},
}


def _ir(regiao, linhas, por_pagina, inicio, colunas):
    cab = "".join(f'<th class="a-IRR-header" id="C{i}"><a class="a-IRR-headerLink" href="#">{c}</a></th>'
                  for i, c in enumerate(colunas))
    corpo = ""
    for ln in linhas[inicio:inicio + por_pagina]:
        corpo += "<tr >" + "".join(f'<td class=" u-tL" headers="C{i}" >{v}</td>' for i, v in enumerate(ln)) + "</tr>"
    corpo += "<tr >" + "".join('<td class=" u-tR" >' + ("Soma : R$1,00" if i > 2 else "") + "</td>"
                               for i in range(len(colunas))) + "</tr>"
    fim = min(inicio + por_pagina, len(linhas))
    botao = ""
    if fim < len(linhas):
        botao = (f'<button class="a-Button a-IRR-button a-IRR-button--pagination" aria-controls="{regiao}" '
                 f'title="Próximo" data-pagination="pgR_min_row={fim + 1}max_rows={por_pagina}rows_fetched={por_pagina}">'
                 "</button>")
    rotulo = f'<span class="a-IRR-pagination-label">   {inicio + 1} -   {fim} de   {len(linhas)}</span>' if linhas else ""
    return (f'<div id="{regiao}_data_panel"><table class="a-IRR-table" id="99"><tr>{cab}</tr>{corpo}</table>'
            f"{rotulo}{botao}</div>")


class SessaoFalsa:
    """Responde como o GPMOD: sessão nova na página 1, meses na 7, servidores (com busca e páginas) na 70."""

    def __init__(self, versao_intmes=False, entidades=ENTIDADES, folha=FOLHA, por_pagina=25, identificacao=False):
        self.versao_intmes, self.entidades, self.folha, self.por_pagina = versao_intmes, entidades, folha, por_pagina
        self.identificacao = identificacao
        self.pedidos: list[str] = []
        self.ent = None
        self.itens: dict = {}

    def pedir(self, url, form=None):
        self.pedidos.append(url)
        if form is not None:
            return self._ajax(url, form)
        q = urllib.parse.unquote(urllib.parse.urlsplit(url).query)
        partes = q.split("p=", 1)[1].split(":")
        pagina = partes[1]
        itens = dict(zip(partes[6].split(","), partes[7].split(","))) if len(partes) >= 8 and partes[6] else {}
        if pagina == "1":
            e = itens.get("ID_ENTIDADE")
            self.ent = e if e in self.entidades else None
            campos = ('<input type="hidden" name="p_instance" value="777" id="pInstance" />'
                      '<input type="hidden" value="sal" id="pSalt" />')
            if self.ent:
                campos += (f'<input type="hidden" name="ID_ENTIDADE" id="ID_ENTIDADE" value="{self.ent}">'
                           f'<input type="hidden" name="NOME_ENTIDADE" id="NOME_ENTIDADE" '
                           f'value="{self.entidades[self.ent]}">')
            return 200, url, f"<html>{campos}</html>"
        if "P70_INTMES" in itens and not self.versao_intmes:
            return 200, url, "<html>Erro: item P70_INTMES não encontrado</html>"
        self.itens |= itens
        if pagina == "7":
            ano = int(self.itens["INT_EXERCICIO"])
            folha = self.folha.get(self.ent, {})
            anos = sorted({a for a, _ in folha} | {2024}, reverse=True)
            sel = ('<select id="P7_EXERCICIO" name="P7_EXERCICIO"><option value="">Exercício</option>'
                   + "".join(f'<option value="{a}">{a}</option>' for a in anos) + "</select>")
            links = ""
            for (a, m) in sorted(folha, reverse=True):
                if a != ano:
                    continue
                if self.versao_intmes:
                    links += (f'<tr ><td><a href="f?p=109:70:777::::P70_INTMES,MES_CONSULTA_COMPLETO,MES_CONSULTA:'
                              f'{m},{MESES_PT[m - 1].upper()},{m}" >{MESES_PT[m - 1].upper()}</a></td></tr>')
                else:
                    links += (f'<tr ><td><a href="f?p=109:70:777::NO:RIR::" onclick="javascript:apex.item(&#x27;'
                              f"MES_CONSULTA&#x27;).setValue(&#x27;{m}&#x27;);\" >{MESES_PT[m - 1].upper()}</a></td></tr>")
            return 200, url, f'<html>{sel}<table class="a-IRR-table">{links}</table></html>'
        if pagina == "70":
            if self.identificacao:
                return 200, url, ("<html>Antes de prosseguir, por favor, preencha abaixo os dados pessoais de "
                                  "identificação<input name='P0_NOME'></html>")
            return 200, url, self._p70(0)
        return 404, url, ""

    def _linhas(self):
        ano, mes = int(self.itens["INT_EXERCICIO"]), int(self.itens["MES_CONSULTA"])
        termo = self.itens.get("IR[ir_70_funcionarios]_ROWFILTER", "")
        return [ln for ln in self.folha.get(self.ent, {}).get((ano, mes), []) if termo.upper() in " ".join(ln).upper()]

    def _p70(self, inicio):
        mes = int(self.itens["MES_CONSULTA"])
        init = ('apex.jQuery(\'#ir_70_funcionarios_ir\').interactiveReport({"regionId":"ir_70_funcionarios",'
                '"pageItems":"#INT_EXERCICIO","ajaxIdentifier":"UkVH\\u002Fxyz"});')
        campos = ('<input type="hidden" name="p_instance" value="777" id="pInstance" />'
                  '<input type="hidden" value="sal" id="pSalt" />'
                  f'<input type="hidden" name="INT_EXERCICIO" id="INT_EXERCICIO" value="{self.itens["INT_EXERCICIO"]}">'
                  '<input type="hidden" id="ir_70_funcionarios_worksheet_id" value="11" />'
                  '<input type="hidden" id="ir_70_funcionarios_report_id" value="22" />')
        colunas = ["Matricula", "Servidor", "Cargo Atual", "Remuneração Bruta", "Desconto", "Remuneração Líquida"]
        tabela = _ir("ir_70_funcionarios", self._linhas(), self.por_pagina, inicio, colunas)
        return (f'<html>{campos}<h2>Funcionários do Mês: {MESES_PT[mes - 1]}</h2>'
                f'<div id="ir_70_funcionarios_ir">{tabela}</div><script>{init}</script></html>')

    def _ajax(self, url, form):
        assert "wwv_flow.ajax" in url and form["p_widget_action"] == "PAGE", form
        assert form["p_request"] == "PLUGIN=UkVH/xyz" and form["x01"] == "11" and form["x02"] == "22"
        inicio = int(re.search(r"pgR_min_row=(\d+)", form["p_widget_action_mod"]).group(1)) - 1
        corpo = self._p70(inicio)
        return 200, url, re.search(r'<div id="ir_70_funcionarios_ir">(.*)</div><script>', corpo, re.S).group(1)


def _orgao(orgao="prefeitura", link=BASE + "f?p=109:7:123456::NO::P7_CONSULTA,MENU:6"):
    return {"uf": "SP", "municipio": "Xis", "orgao": orgao, "ibge": "3500000", "link": link,
            "empresa": "outra:presconinformatica.com.br"}


class TestLeitura(unittest.TestCase):
    def test_ler_link(self):
        self.assertEqual(gpmod.ler_link(BASE + "f?p=109:7:11281367232923::NO:RIR:P7_CONSULTA:6:"), (BASE, None))
        self.assertEqual(gpmod.ler_link(BASE + "f?p=109:1:7244131436758::::id_entidade:21"), (BASE, "21"))
        self.assertEqual(gpmod.ler_link("https://g.citynex.com.br/GPMODILH/f?p=109:7:::NO::READONLY,P7_CONSULTA,"
                                        "INT_EXERCICIO,ID_ENTIDADE:1,6,2026,1"),
                         ("https://g.citynex.com.br/GPMODILH/", "1"))
        self.assertEqual(gpmod.ler_link("https://t.citynex.com.br:8443/ords/gpmodmau/f?p=109:1:1::::ID_ENTIDADE:1"),
                         ("https://t.citynex.com.br:8443/ords/gpmodmau/", "1"))
        self.assertEqual(gpmod.ler_link("https://transparenciaitupeva.presconinformatica.com.br/GPMODITP/f?p=109:7:1::NO::"
                                        "P7_CONSULTA,MENU:6")[0],
                         "https://gpmoditupeva.presconinformatica.com.br/GPMODITP/")
        with self.assertRaises(SemConsulta):
            gpmod.ler_link("https://www.exemplo.sp.gov.br/transparencia")

    def test_empresas(self):
        self.assertEqual(set(gpmod.EMPRESAS), {"outra:presconinformatica.com.br", "outra:citynex.com.br",
                                               "outra:intertecsolucoes.com.br"})
        base, ent = gpmod.ler_link("https://gpmodiracemapolis.intertecsolucoes.com.br/GPMODIRC/f?p=109:70:1492333761417"
                                   "::NO:RIR::")
        self.assertEqual((base, ent), ("https://gpmodiracemapolis.intertecsolucoes.com.br/GPMODIRC/", None))

    def test_entidade_do_orgao(self):
        self.assertTrue(gpmod._e_do_orgao("Câmara Municipal de Hortolândia", "camara"))
        self.assertTrue(gpmod._e_do_orgao("MUNICIPIO DE ITAPECERICA DA SERRA", "prefeitura"))
        self.assertTrue(gpmod._e_do_orgao("PREFEITURA MUNICIPAL DA ESTÂNCIA DE CAMPOS DO JORDÃO", "prefeitura"))
        self.assertFalse(gpmod._e_do_orgao("Previdência de Hortolândia", "prefeitura"))
        self.assertFalse(gpmod._e_do_orgao("CÂMARA MUNICIPAL DE SUMARÉ", "prefeitura"))

    def test_campo_em_qualquer_ordem(self):
        pag = '<input type="hidden" value="abc" id="pSalt" /><input type="hidden" name="X" id="X" value="1&amp;2">'
        self.assertEqual(gpmod._campo(pag, "pSalt"), "abc")
        self.assertEqual(gpmod._campo(pag, "X"), "1&2")
        self.assertIsNone(gpmod._campo(pag, "Y"))

    def test_cargo_sem_codigo(self):
        self.assertEqual(gpmod._sem_codigo("9999-PREFEITO MUNICIPAL"), "PREFEITO MUNICIPAL")
        self.assertEqual(gpmod._sem_codigo("150-Z - PREFEITO MUNICIPAL"), "PREFEITO MUNICIPAL")
        self.assertEqual(gpmod._sem_codigo("99999-VICE-PREFEITO"), "VICE-PREFEITO")
        self.assertEqual(gpmod._sem_codigo("44-VEREADOR (PRESIDENTE)"), "VEREADOR (PRESIDENTE)")
        self.assertEqual(gpmod._sem_codigo("99-VEREADOR1"), "VEREADOR")

    def test_bruto_de_fixa_e_eventual(self):
        pag = ('<table class="a-IRR-table"><tr><th>Matricula</th><th>Servidor</th><th>Cargo Atual</th>'
               "<th>Remuneração Fixa</th><th>Remuneração Eventual</th><th>Desconto</th><th>Remuneração Líquida</th>"
               "<th>Tipo Folha</th></tr><tr ><td>1</td><td>ANA</td><td>99-VEREADOR1</td><td>R$8.899,46</td>"
               "<td>R$3.039,92</td><td>R$6.971,19</td><td>R$4.968,19</td><td>Pagamento</td></tr></table>")
        ln = gpmod._tabela(pag)[0]
        self.assertEqual((gpmod._bruto(ln), ln["liquido"], ln["tipo"]), (11939.38, "R$4.968,19", "Pagamento"))
        self.assertNotIn("desconto", ln)

    def test_bruto_chamado_proventos(self):
        pag = ('<table class="a-IRR-table"><tr><th>Matricula</th><th>Servidor</th><th>Cargo Atual</th>'
               "<th>Proventos</th><th>Desconto</th><th>Remuneração Líquida</th></tr><tr ><td>1</td><td>ANA</td>"
               "<td>998-PREFEITO</td><td>R$22.000,00</td><td>R$5.857,62</td><td>R$16.142,38</td></tr></table>")
        ln = gpmod._tabela(pag)[0]
        self.assertEqual((gpmod._bruto(ln), ln["liquido"]), (22000.0, "R$16.142,38"))

    def test_titulo_de_coluna_ordenada(self):
        pag = ('<table class="a-IRR-table"><tr><th>Matricula Crescente</th><th>Servidor</th><th>Cargo Atual</th>'
               "<th>Remuneração Bruta</th><th>Remuneração Líquida</th></tr><tr ><td>1</td><td>ANA</td>"
               "<td>7-VEREADOR</td><td>R$1,00</td><td>R$0,50</td></tr></table>")
        self.assertEqual(gpmod._tabela(pag), [{"nome": "ANA", "cargo": "7-VEREADOR", "matricula": "1",
                                               "bruto": "R$1,00", "fixa": "", "eventual": "", "liquido": "R$0,50",
                                               "tipo": "", "base": ""}])

    def test_so_salario_base(self):
        # Prefeitura de Francisco Morato (Intertec), novembro de 2026: a tela só tem "Salário Base".
        pag = ('<table aria-label="x" class="a-IRR-table" id="1">\n<tr><th class="a-IRR-header u-tC" id="C1" '
               'aria-sort="ascending"><a class="a-IRR-headerLink" href="#">Matricula<span aria-hidden="true">'
               '</span></a></th><th id="C2"><a href="#">Servidor</a></th><th id="C3"><a href="#">Cargo Atual</a></th>'
               '<th id="C4"><a href="#">Salário Base</a></th></tr>\n<tr ><td class=" u-tR" headers="C1" >24400</td>'
               '<td class=" u-tL" headers="C2" >ILDO DA SILVA GUSMAO</td><td class=" u-tL" headers="C3" >'
               '139-PREFEITO MUNICIPAL</td><td class=" u-tR" headers="C4" >R$26.421,73</td></tr><tr ><td>24401</td>'
               "<td>FRANCISCO BERNABE DA SILVA</td><td>173-VICE - PREFEITO</td><td>R$13.210,86</td></tr></table>")
        pref, vice = gpmod._tabela(pag)
        self.assertEqual((gpmod._bruto(pref), gpmod._num(pref["liquido"]), gpmod._situacao(pref)),
                         (26421.73, None, "só salário base"))
        self.assertEqual(gpmod._sem_codigo(vice["cargo"]), "VICE - PREFEITO")
        self.assertEqual(gpmod._bruto(vice), 13210.86)


class TestColeta(unittest.TestCase):
    def test_prefeitura_com_paginas_e_meses(self):
        s = SessaoFalsa()
        linhas, resumo = gpmod.coletar(_orgao(), 3, gpmod.Portal(BASE, s), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["entidade"], "PREFEITURA MUNICIPAL DE XIS")
        por = {(ln.competencia, ln.mandato): ln for ln in linhas}
        self.assertEqual(set(por), {("2026-10", "prefeito"), ("2026-10", "vice-prefeito"), ("2026-09", "prefeito"),
                                    ("2025-12", "prefeito")})
        p = por[("2026-10", "prefeito")]
        self.assertEqual((p.nome, p.cargo, p.bruto, p.liquido), ("EVA", "9999-PREFEITO MUNICIPAL", 31180.33, 20602.4))
        self.assertEqual(p.empresa, "gpmod")
        self.assertNotIn("GIL", {ln.nome for ln in linhas})   # assessor do prefeito não é mandato
        self.assertIn("ID_ENTIDADE:6,1", resumo["consulta"])
        # a sessão do link (123456) não é usada: o robô abre uma nova na página 1
        self.assertFalse(any("123456" in u for u in s.pedidos))
        self.assertTrue(all(":777:" in u for u in s.pedidos if "f?p=109:7" in u or "f?p=109:70" in u))

    def test_paginacao_do_relatorio(self):
        # "AUXILIAR" pega 30 linhas: 25 na página e 5 pelo AJAX do botão "Próximo"
        s = SessaoFalsa()
        p = gpmod.Portal(BASE, s)
        p.abrir("1")
        p.folha_do_ano(2026)
        achadas = p.buscar(2026, 10, "AUXILIAR")
        self.assertEqual(len(achadas), 30)
        self.assertEqual(len({a["matricula"] for a in achadas}), 30)
        self.assertTrue(any("wwv_flow.ajax" in u for u in s.pedidos))
        self.assertEqual(set(achadas[0]), {"nome", "cargo", "matricula", "bruto", "fixa", "eventual", "liquido", "tipo",
                                            "base"})

    def test_paginacao_em_varias_respostas_ajax(self):
        # 10 por página: 4 pedidos; a resposta AJAX só traz a tabela, a configuração vem da primeira página
        s = SessaoFalsa(por_pagina=10)
        p = gpmod.Portal(BASE, s)
        p.abrir("1")
        p.folha_do_ano(2026)
        achadas = p.buscar(2026, 10, "AUXILIAR")
        self.assertEqual(len({a["matricula"] for a in achadas}), 30)
        self.assertEqual(sum("wwv_flow.ajax" in u for u in s.pedidos), 2)

    def test_identificacao_pede_codigo_e_mostra_a_folha(self):
        s = SessaoFalsa()
        p = gpmod.Portal(BASE, s)
        p.abrir("1")
        pagina_identificacao = ('<html>preencha abaixo os dados pessoais de identificação'
                                '<input id="P70_STRNOME" name="P70_STRNOME">'
                                '<input id="P70_INTCPF" name="P70_INTCPF"></html>')
        otp = '<html><input id="P70_INTCODIGOVALIDACAORETORNO" name="P70_INTCODIGOVALIDACAORETORNO"></html>'
        relatorio = '<html><div id="ir_70_funcionarios_ir"></div></html>'
        with mock.patch.object(gpmod, "_uids_antes", return_value=set()), \
             mock.patch.object(gpmod, "_identidade", return_value={"P70_STRNOME": "X"}), \
             mock.patch.object(gpmod, "_apex", side_effect=[(200, "", otp), (200, "", relatorio)]) as apex, \
             mock.patch.object(gpmod, "_codigo", return_value="123456") as codigo:
            self.assertEqual(p.identificar(pagina_identificacao), relatorio)
        self.assertEqual(apex.call_count, 2)
        self.assertEqual(apex.call_args_list[1].args[3], "BTN_VALIDAR")
        self.assertEqual(apex.call_args_list[1].args[4], {"P70_INTCODIGOVALIDACAORETORNO": "123456"})
        codigo.assert_called_once()

    def test_camara_achada_pelo_nome(self):
        s = SessaoFalsa()
        linhas, resumo = gpmod.coletar(_orgao("camara"), 12, gpmod.Portal(BASE, s), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["entidade"], "CÂMARA MUNICIPAL DE XIS")
        self.assertEqual(sorted((ln.nome, ln.mandato) for ln in linhas), [("ANA", "vereador"), ("BIA", "vereador")])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_entidade_do_link(self):
        s = SessaoFalsa()
        gpmod.coletar(_orgao("camara", BASE + "f?p=109:1:5::::id_entidade:2"), 1, gpmod.Portal(BASE, s),
                      hoje=date(2026, 12, 5))
        self.assertIn("ID_ENTIDADE:2", s.pedidos[0])
        self.assertEqual(sum("f?p=109:1:" in u for u in s.pedidos), 1)

    def test_versao_com_p70_intmes(self):
        s = SessaoFalsa(versao_intmes=True)
        linhas, resumo = gpmod.coletar(_orgao(), 1, gpmod.Portal(BASE, s), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual({ln.mandato for ln in linhas}, {"prefeito", "vice-prefeito"})

    def test_sem_entidade_do_orgao(self):
        s = SessaoFalsa(entidades={"1": "PREFEITURA MUNICIPAL DE XIS"})
        with self.assertRaises(SemConsulta):
            gpmod.coletar(_orgao("camara"), 1, gpmod.Portal(BASE, s), hoje=date(2026, 12, 5))

    def test_sem_meses(self):
        s = SessaoFalsa(folha={})
        linhas, resumo = gpmod.coletar(_orgao(), 12, gpmod.Portal(BASE, s), hoje=date(2026, 12, 5))
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))


if __name__ == "__main__":
    unittest.main()
