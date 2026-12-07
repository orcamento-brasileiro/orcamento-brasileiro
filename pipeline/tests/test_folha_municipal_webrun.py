"""Testes do robô dos portais Webrun (KBF, Solarinfo, Sistemas Online), sem rede: uma sessão falsa que responde
como o `executeRule.do` e o `navigate.do` de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_webrun
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import webrun

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]

# A tela do KBF (sistema FOL, formulário 278), resumida: o botão de relatório vem antes do de consulta.
PAGINA_KBF = """
var anonymousAuthentication = true;
d.c_820323 = new HTMLLabel('FOL', 278, 820323, 1213, 141, 54, 58, '<img src=\\"x.do\\">');
d.c_820323.onclick =  function() { return executeRule('FOL', 278, 'Transparência - Remuneração - Gerar Relatório', [819877, 819878, 819879, 'Transparência - Remuneração.jrxml', 'PDF', 819895], [828123], arguments);  };
d.c_819892 = new HTMLButton('FOL', 278, 819892, 1065, 148, 133, 48, 'Consultar', 'x.do');
d.c_819892.onclick =  function() { return executeRule('FOL', 278, 'Transparência - Remuneração - Atualiza grade', [819877, 819878, 819879, 819893, 819894, 819895, 827559], [828123, 819875], arguments);  };
d.c_819893 = new HTMLEdit('FOL', 278, 819893, 12, 165, 73, 21, 'Matrícula', '');
d.c_819894 = new HTMLEdit('FOL', 278, 819894, 98, 165, 163, 21, 'Nome do funcionário', '');
d.c_819895 = new HTMLEdit('FOL', 278, 819895, 277, 165, 162, 21, 'Cargo/Função', '');
d.c_827559 = new HTMLEdit('FOL', 278, 827559, 453, 165, 162, 21, 'Local de Trabalho', '');
d.c_819877 = new HTMLLookup('FOL', 278, 819877, 630, 165, 116, 21, 'Mês', '11', '11 - Novembro');
d.c_819878 = new HTMLLookup('FOL', 278, 819878, 763, 165, 81, 21, 'Ano', '2026', '2026');
d.c_819879 = new HTMLLookup('FOL', 278, 819879, 861, 165, 186, 21, 'Tipo de Cálculo', '', '');
d.c_819879.setValue('4', true);
d.c_819875 = new HTMLGrid('FOL', 278, 819875, 12, 231, 1329, 477, 279);
"""
COLS_KBF = ("[{'name':'field1','title':'Matrícula','type':'integer'}, {'name':'field2','title':'Nome','type':'text'}, "
            "{'name':'field3','title':'Cargo/Função','type':'text'}, {'name':'field4','title':'Mês de referência'}, "
            "{'name':'field5','title':'Tipo de Cálculo'}, {'name':'field6','title':'Vencimento','type':'double'}, "
            "{'name':'field7','title':'Desconto'}, {'name':'field8','title':'Líquido','type':'double'}]")

# A tela do PTP (Solarinfo e Sistemas Online, formulário 464568161), resumida.
PAGINA_PTP = """
var anonymousAuthentication = true;
d.c_1089270 = new HTMLLookup('PTP', 464568161, 1089270, 8, 17, 58, 21, 'Ano', '', '');
d.c_1089290 = new HTMLLookup('PTP', 464568161, 1089290, 94, 17, 83, 21, 'Mês', '', '');
d.c_1089494 = new HTMLComboBox('PTP', 464568161, 1089494, 187, 17, 247, 21, 'Órgão', '', '');
d.c_1135781 = new HTMLButton('PTP', 464568161, 1135781, 520, 32, 81, 21, '<i class=\\"fa fa-search\\"></i> Aplicar Filtro', '');
d.c_1135781.onclick =  function() { return executeRule('PTP', 464568161, 'Portal Remuneração Servidores - Consultar Servidores', [1089295, 1089495, 1089290, 1089270, 1089494], [1143590], arguments);  };
d.c_1089295 = new HTMLEdit('PTP', 464568161, 1089295, 243, 118, 510, 21, 'Funcionário', '');
d.c_1089495 = new HTMLComboBox('PTP', 464568161, 1089495, 245, 118, 482, 21, 'Cargo', '', '');
d.c_1089268 = new HTMLGrid('PTP', 464568161, 1089268, 0, 8, 939, 465, 464568162);
"""
COLS_PTP = ("[{'name':'f1','title':'Matrícula'}, {'name':'f2','title':'Nome'}, {'name':'f3','title':'Descrição do Cargo'}, "
            "{'name':'f4','title':'Vínculo'}, {'name':'f5','title':'Nome da Unidade'}, "
            "{'name':'f6','title':'Total de Proventos'}, {'name':'f7','title':'Total de Descontos'}, "
            "{'name':'f8','title':'Líquido'}, {'name':'f9','title':'Previdência Social'}, {'name':'f10','title':'Ano'}, "
            "{'name':'f11','title':'Mês'}]")


def _js(s):
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _grade(gid, cols, linhas):
    if not linhas:   # a grade vazia do Webrun: uma linha sem nome
        linhas = [{"field1": "0", "field2": "&nbsp;", "f2": "&nbsp;"}]
    dados = ",\n".join("{" + ",".join(f"'{k}':'{_js(v)}'" for k, v in ln.items()) + f",row:{i}}}"
                       for i, ln in enumerate(linhas))
    return f"cols_{gid} = {cols};\nd.c_{gid}.bind = [];\ndata_{gid} = [\n{dados}\n];\nd.c_{gid}.keys = [];"


# KBF, prefeitura: (ano, mês) -> [(matrícula, nome, cargo, tipo, vencimento, líquido)]
KBF = {
    (2026, 10): [("1", "ANA", "PREFEITO", "1 - Pagamento Mensal", "26.000,00", "19.042,38"),
                 ("2", "BETO", "VICE-PREFEITO", "1 - Pagamento Mensal", "19.000,00", "9.073,54"),
                 ("3", "CAIO D'ÁVILA", "ASSESSOR DE GABINETE DO PREFEITO CC1", "1 - Pagamento Mensal", "17.000,00",
                  "12.517,38"),
                 ("4", "DUDA", "AGENTE POLITICO - SECRETARIO", "1 - Pagamento Mensal", "9.000,00", "7.000,00")],
    # setembro sem folha
    (2026, 8): [("1", "ANA", "PREFEITO", "1 - Pagamento Mensal", ",00", ",00")],
}


class SessaoKbf:
    """Guarda o último filtro da regra, como a sessão do Webrun, e devolve a grade filtrada no navigate.do."""

    def __init__(self, folhas=KBF, pagina=PAGINA_KBF):
        self.folhas, self.pagina, self.filtro, self.pedidos = folhas, pagina, None, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        base = "https://folhadepagamento.kbfsistemas.com.br/pmteste/"
        assert url.startswith(base), url
        if url.startswith(base + "form.jsp"):
            return 200, "<iframe src='openform.do'>"
        if url.startswith(base + "openform.do"):
            return 200, self.pagina
        if url.startswith(base + "executeRule.do"):
            assert form["ruleName"] == "Transparência - Remuneração - Atualiza grade", form["ruleName"]
            # ordem dos parâmetros da regra: mês, ano, tipo de cálculo, matrícula, nome, cargo, local
            assert form["P_2"] == "1"   # sempre o Pagamento Mensal, mesmo com outro padrão na tela
            self.filtro = (int(form["P_1"]), int(form["P_0"]), form["P_5"])
            return 200, "<script>parent.doEval('')</script>"
        q = dict(urllib.parse.parse_qsl(url.split("?", 1)[1]))
        assert url.startswith(base + "navigate.do") and q["componentID"] == "819875", url
        ano, mes, termo = self.filtro
        linhas = [{"field1": m, "field2": n, "field3": c, "field4": f"{MESES[mes - 1]}/{ano}", "field5": t,
                   "field6": v, "field7": "0,00", "field8": liq}
                  for m, n, c, t, v, liq in self.folhas.get((ano, mes), []) if termo.upper() in c.upper()]
        return 200, _grade("819875", COLS_KBF, linhas)


# PTP: (ano, mês) -> [(nome, cargo, vínculo, proventos, líquido)], a folha inteira do órgão
PTP_CAMARA = {
    (2026, 10): [("EVA", "VEREADOR", "Agente Político", "6.000,00", "4.800,00"),
                 ("FABIO", "PRESIDENTE", "Agente Político", "9.000,00", "7.000,00"),
                 ("GIL", "ASSESSOR PARLAMENTAR", "Cargo Comissionado", "2.000,00", "1.800,00")],
    (2026, 9): [("EVA", "VEREADOR", "Agente Político", "6.000,00", "4.800,00")],
}
PTP_PREFEITURA = {
    (2026, 10): [("HUGO", "88 - PREFEITO(A)", "Agente Político", "19.500,00", "14.329,88"),
                 ("LIA", "VICE-PREFEIRO", "Agente Político", "9.750,00", "7.000,00"),
                 ("MANU", "31 - VICE-DIRETOR(A)", "Cargo Comissionado", "3.000,00", "2.700,00"),
                 ("IARA", "SECRETARIO MUNICIPAL", "Agente Político", "8.000,00", "6.500,00"),
                 ("JOAO", "MOTORISTA CLASSE D", "Cargo Efetivo", "2.311,25", "1.581,77")],
}


class SessaoPtp:
    def __init__(self, folhas, pagina=PAGINA_PTP, entrar_ok=True):
        self.folhas, self.pagina, self.entrar_ok = folhas, pagina, entrar_ok
        self.numerotc, self.filtro, self.pedidos = None, None, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        base = "https://portaldatransparencia.solarinfo.com.br/webrun5/"
        assert url.startswith(base), url
        if url.startswith(base + "form.jsp"):
            assert "formID=464568161" in url and "dataConnection=PM_Teste" in url, url
            return 200, "<iframe src='openform.do'>"
        if url.startswith(base + "openform.do"):
            return 200, self.pagina
        if url.startswith(base + "executeRule.do"):
            if form["ruleName"] == webrun.REGRA_PTP_ENTRAR:
                self.numerotc = form["P_11"]
                return 200, "try { runPtpDefinirCssNosForms(null, 'PTP', 464568161, []); } catch(e) {}"
            assert form["ruleName"] == "Portal Remuneração Servidores - Consultar Servidores"
            if not self.numerotc:   # sem a regra de entrada, o portal não sabe qual banco abrir
                return 200, "<script>parent.interactionError('null (No such file or directory)', null);</script>"
            self.filtro = (int(form["P_3"]), int(form["P_2"]))
            n = len(self.folhas.get(self.filtro, []))
            return 200, f"<script>try {{ $c('RemuneracaoServidor').setTotalRows({n}); }} catch(e) {{}}</script>"
        ano, mes = self.filtro
        linhas = [{"f1": "1", "f2": n, "f3": c, "f4": v, "f5": "GABINETE", "f6": p, "f7": "1,00", "f8": liq,
                   "f9": "183.69", "f10": str(ano), "f11": MESES[mes - 1]}
                  for n, c, v, p, liq in self.folhas.get((ano, mes), [])]
        return 200, _grade("1089268", COLS_PTP, linhas)


KBF_ORGAO = {"uf": "BA", "municipio": "Teste", "orgao": "prefeitura", "ibge": "2910727",
             "empresa": "outra:kbfsistemas.com.br",
             "link": "https://folhadepagamento.kbfsistemas.com.br/pmteste/form.jsp?sys=FOL&action=openform&formID=278&popup=true"}
PTP_LINK = ("https://portaldatransparencia.solarinfo.com.br/webrun5/form.jsp?sys=PTP&action=openform&formID=20"
            "&dataConnection=PM_Teste&numerotc=638")
HOJE = date(2026, 12, 5)


class TestLink(unittest.TestCase):
    def test_kbf(self):
        org = webrun.ler_link(KBF_ORGAO["link"])
        self.assertEqual((org["base"], org["sys"], org["form"]),
                         ("https://folhadepagamento.kbfsistemas.com.br/pmteste", "FOL", "278"))
        self.assertEqual(webrun.endereco(org), KBF_ORGAO["link"])

    def test_esocial_e_o_mesmo_fol(self):
        org = webrun.ler_link("https://folha.esocialconsultoria.com/pmantas/form.jsp?sys=FOL&action=openform&formID=278")
        self.assertEqual((org["base"], org["sys"], org["form"]),
                         ("https://folha.esocialconsultoria.com/pmantas", "FOL", "278"))
        self.assertIn("outra:esocialconsultoria.com", webrun.EMPRESAS)

    def test_ptp_usa_a_tela_de_remuneracao(self):
        org = webrun.ler_link(PTP_LINK)
        self.assertEqual(org["form"], "464568161")   # o link aponta a tela 20 (início do portal)
        self.assertEqual(org["extra"], {"dataConnection": "PM_Teste", "numerotc": "638"})
        self.assertIn("formID=464568161&dataConnection=PM_Teste&numerotc=638", webrun.endereco(org))

    def test_links_ruins(self):
        for link in ("https://outro.com.br/form.jsp?sys=FOL", "https://folha.kbfsistemas.com.br/pm/inicio.jsp",
                     "https://portaldatransparencia.solarinfo.com.br/webrun5/form.jsp?sys=PTP&formID=20",
                     "https://folha.kbfsistemas.com.br/pm/form.jsp?sys=XYZ"):
            with self.assertRaises(SemConsulta, msg=link):
                webrun.ler_link(link)


class TestLeitura(unittest.TestCase):
    def test_componentes_e_regra(self):
        comp = webrun.componentes(PAGINA_KBF)
        self.assertEqual(comp["819877"], {"tipo": "Lookup", "rotulo": "Mês", "valor": "11"})
        self.assertEqual(comp["819879"]["valor"], "4")   # o setValue(..., true) da tela
        self.assertEqual(webrun.grade(PAGINA_KBF), "819875")
        nomes = [n for n, _ in webrun.regras(PAGINA_KBF)]
        self.assertEqual(nomes, ["Transparência - Remuneração - Gerar Relatório",
                                 "Transparência - Remuneração - Atualiza grade"])

    def test_grade_com_aspas_e_vazios(self):
        texto = _grade("9", "[{'name':'a','title':'Nome'}, {'name':'b','title':'Líquido'}]",
                       [{"a": "JOANA D'ARC", "b": ",00"}, {"a": "&nbsp;", "b": "1.234,56"}])
        self.assertEqual(webrun.ler_grade(texto, "9"), [{"Nome": "JOANA D'ARC", "Líquido": ",00"},
                                                        {"Nome": "", "Líquido": "1.234,56"}])

    def test_numeros(self):
        self.assertEqual(webrun._num("19.000,00"), 19000.0)
        self.assertEqual(webrun._num(",00"), 0.0)
        self.assertEqual(webrun._num("183.69"), 183.69)
        self.assertIsNone(webrun._num("&nbsp;"))

    def test_competencia(self):
        self.assertEqual(webrun.competencia({"Mês de referência": "Março/2026"}), (2026, 3))
        self.assertEqual(webrun.competencia({"Ano": "2026", "Mês": "Outubro"}), (2026, 10))
        self.assertIsNone(webrun.competencia({"Nome": "X"}))


class TestKbf(unittest.TestCase):
    def test_coleta_prefeito_e_vice_pelo_filtro_de_cargo(self):
        s = SessaoKbf()
        linhas, resumo = webrun.coletar(KBF_ORGAO, 2, webrun.Portal(webrun.ler_link(KBF_ORGAO["link"]), s), HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)   # 10 e 08/2026; 12, 11 e 09 sem folha
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome) for x in linhas),
                         [("2026-08", "prefeito", "ANA"), ("2026-10", "prefeito", "ANA"),
                          ("2026-10", "vice-prefeito", "BETO")])
        ana = next(x for x in linhas if x.competencia == "2026-10" and x.nome == "ANA")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa, ana.ibge),
                         (26000.0, 19042.38, "1 - Pagamento Mensal", "webrun", 2910727))
        self.assertEqual(ana.fonte, KBF_ORGAO["link"])
        zero = next(x for x in linhas if x.competencia == "2026-08")
        self.assertEqual((zero.bruto, zero.liquido), (0.0, 0.0))
        # um pedido por termo de busca de cargo em cada mês
        termos = {f["P_5"] for _, f in s.pedidos if f and "ruleName" in f}
        self.assertEqual(termos, set(webrun.BUSCA_CARGOS))

    def test_sem_grade_e_sem_consulta(self):
        sem_grade = PAGINA_KBF.replace("new HTMLGrid", "new HTMLMemo")
        with self.assertRaises(SemConsulta):
            webrun.Portal(webrun.ler_link(KBF_ORGAO["link"]), SessaoKbf(pagina=sem_grade))
        login = PAGINA_KBF.replace("anonymousAuthentication = true", "anonymousAuthentication = false")
        with self.assertRaises(SemConsulta):
            webrun.Portal(webrun.ler_link(KBF_ORGAO["link"]), SessaoKbf(pagina=login))

    def test_orgao_sem_folha_vira_sem_consulta(self):
        s = SessaoKbf(folhas={})
        with self.assertRaises(SemConsulta):
            webrun.coletar(KBF_ORGAO, 3, webrun.Portal(webrun.ler_link(KBF_ORGAO["link"]), s), HOJE)
        meses = {(f["P_1"], f["P_0"]) for _, f in s.pedidos if f and "ruleName" in f}
        self.assertEqual(len(meses), webrun.MESES_VAZIOS + 6)   # desiste depois de um ano sem folha


class TestPtp(unittest.TestCase):
    def _coletar(self, orgao, folhas, meses=3):
        s = SessaoPtp(folhas)
        o = {"uf": "BA", "municipio": "Teste", "orgao": orgao, "ibge": "", "link": PTP_LINK,
             "empresa": "outra:solarinfo.com.br"}
        return (*webrun.coletar(o, meses, webrun.Portal(webrun.ler_link(PTP_LINK), s), HOJE), s)

    def test_camara_vereadores_e_mesa_pelo_vinculo(self):
        linhas, resumo, s = self._coletar("camara", PTP_CAMARA)
        self.assertEqual(s.numerotc, "638")   # a regra de entrada recebeu o órgão
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        self.assertEqual(sorted((x.competencia, x.nome, x.mandato) for x in linhas),
                         [("2026-09", "EVA", "vereador"), ("2026-10", "EVA", "vereador"),
                          ("2026-10", "FABIO", "vereador")])
        fabio = next(x for x in linhas if x.nome == "FABIO")
        self.assertEqual((fabio.bruto, fabio.liquido, fabio.situacao, fabio.ibge), (9000.0, 7000.0, "Agente Político", None))
        # sem filtro de cargo no PTP: um pedido por mês, com o funcionário vazio
        consultas = [f for _, f in s.pedidos if f and f.get("ruleName", "").endswith("Consultar Servidores")]
        self.assertTrue(all(f["P_0"] == "" for f in consultas))

    def test_prefeitura_nao_conta_secretario_agente_politico(self):
        linhas, resumo, _ = self._coletar("prefeitura", PTP_PREFEITURA)
        # o código antes do cargo (Nazaré) e o "VICE-PREFEIRO" (Lagoa Real); o cargo fica como está no portal
        self.assertEqual([(x.nome, x.mandato, x.cargo) for x in linhas],
                         [("HUGO", "prefeito", "88 - PREFEITO(A)"), ("LIA", "vice-prefeito", "VICE-PREFEIRO")])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_orgao_desligado_no_portal(self):
        """Câmaras de Milagres e Lagoa Real: a regra de entrada liga a SIS_VALIDACAO e não diz desde quando há dados."""
        s = SessaoPtp(PTP_CAMARA)
        pedir = s.pedir

        def desligado(url, form=None):
            st, r = pedir(url, form)
            if form and form.get("ruleName") == webrun.REGRA_PTP_ENTRAR:
                r = "try { $mainform().ebfFormChangeComponentValue('{D7}','SIS_VALIDACAO',true); } catch(e) {}"
            return st, r
        s.pedir = desligado
        with self.assertRaises(SemConsulta):
            webrun.Portal(webrun.ler_link(PTP_LINK), s)

    def test_erro_do_portal_vira_excecao(self):
        s = SessaoPtp(PTP_CAMARA)
        p = webrun.Portal(webrun.ler_link(PTP_LINK), s)
        s.numerotc = None   # como se a regra de entrada não tivesse ligado o banco
        with self.assertRaises(ConnectionError):
            p.consultar(2026, 10)


if __name__ == "__main__":
    unittest.main()
