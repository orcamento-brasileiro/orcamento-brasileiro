"""Robô do GIAP (Oracle APEX) sem rede: um portal falso que responde as páginas do APEX pela URL."""

import json
import re
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import giap

HOJE = date(2026, 12, 5)


def inicio(instituicoes=None, marcada=None, ano=2026, anos=(2024, 2025, 2026), titulo="Portal"):
    inst = ""
    if instituicoes:
        ops = "".join(f'<option value="{v}"{" selected=\"selected\"" if v == marcada else ""}>{x}</option>'
                      for v, x in instituicoes)
        inst = f'<select id="INSTITUICAO" name="INSTITUICAO" class="selectlist">{ops}</select>'
    ops = "".join(f'<option value="{a}"{" selected=\"selected\" " if a == ano else ""} id="ano">{a}</option>'
                  for a in anos)
    return (f'<title>{titulo}</title><form><input type="hidden" name="p_flow_id" value="839" id="pFlowId" />'
            '<input type="hidden" name="p_flow_step_id" value="1" id="pFlowStepId" />'
            '<input type="hidden" name="p_instance" value="777" id="pInstance" />'
            '<input type="hidden" name="p_page_submission_id" value="abc" id="pPageSubmissionId" />'
            '<input type="hidden" value="999" id="pSalt" /><input type="hidden" id="pPageItemsProtected" value="pr" />'
            f'{inst}<select id="GLOBAL_EXERCICIO" name="GLOBAL_EXERCICIO">{ops}</select></form>')


def relatorio(cabecalho, linhas, rodape="", ajax_id="AJ"):
    th = "".join(f'<th class="t-Report-colHead" id="{i}">{x}</th>' for i, x in cabecalho)
    trs = ""
    for ln in linhas:
        trs += "<tr>" + "".join(f'<td class="t-Report-cell" headers="{i}">{v}</td>' for i, v in ln) + "</tr>"
    return (f'<input type="hidden" name="p_flow_id" value="839" /><input type="hidden" name="p_flow_step_id" '
            f'value="8" /><input type="hidden" value="999" id="pSalt" />'
            f'<input type="hidden" id="pPageItemsProtected" value="pr" /><select id="P8_TIPO_INFO"></select>'
            f'<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>{rodape}'
            f'<script>apex.widget.report.init("relatorio_pagina_8","{ajax_id}",{{"pageItems":"#P8_MES"}});</script>')


def proximo(mn, mx=15, lidas=15):
    return (f'<a href="&#x23;action&#x24;paginate&#x3F;min&#x3D;{mn}&#x26;max&#x3D;{mx}&#x26;fetched&#x3D;{lidas}"'
            ' class="t-Report-paginationLink t-Report-paginationLink--next">Próximo</a>')


def cargo(nome, codigo, sessao=""):
    href = (f"f&#x3F;p&#x3D;839&#x3A;8&#x3A;{sessao}&#x3A;PESQUISAR&#x3A;&#x3A;&#x3A;"
            f"P8_PESQUISA,P8_CARGO,P8_UNIDADE,P8_DESCRICAO,P8_ORGAO&#x3A;2,{codigo},1,X,1")
    return [("DESC_CARGO", nome), ("'DETALHAR'", f'<a href="{href}">DETALHAR</a>')]


CAB_SALTO = [("MATRICULA", "Matrícula"), ("NOME", "Nome"), ("LOCAL_TRABALHO", "Local de Trabalho"),
             ("TIPO_FOLHA", "Tipo de Folha"), ("CARGO", "Cargo"), ("REGIME", "Regime"), ("ADMISSAO", "Admissão"),
             ("P8_PARAMETRO_52", "Salário Bruto"), ("DESCONTO", "Descontos"), ("LIQUIDO", "Salário Líquido")]


def pessoa_salto(nome, cargo_, regime, bruto, desc, liq, local="CAMARA MUNICIPAL"):
    return [("MATRICULA", "12"), ("NOME", nome), ("LOCAL_TRABALHO", local), ("TIPO_FOLHA", "Pagamento"),
            ("CARGO", cargo_), ("REGIME", regime), ("ADMISSAO", "01/01/2025"), ("P8_PARAMETRO_52", bruto),
            ("DESCONTO", desc), ("LIQUIDO", liq)]


class PortalFalso(giap.Apex):
    """Responde pela URL. `meses`: {(ano, mês): {código do cargo: [linhas do detalhe]}} e a lista de cargos."""

    def __init__(self, paginas_inicio, cargos, detalhes, meses, cab=CAB_SALTO, por_pagina=None,
                 base="https://cmsalto.giap.com.br/ords/cmsalto/"):
        super().__init__(base)
        self.paginas_inicio, self.cargos, self.detalhes, self.meses = paginas_inicio, cargos, detalhes, meses
        self.cab, self.por_pagina = cab, por_pagina
        self.ano, self.mes, self.inst, self.pedidos, self.envios = 2026, None, None, [], []
        self.ultima_lista = []

    def _lista(self, linhas, inicio_=0):
        n = self.por_pagina or len(linhas)
        parte = linhas[inicio_:inicio_ + n]
        rod = proximo(inicio_ + n + 1, n, n) if inicio_ + n < len(linhas) else ""
        return parte, rod

    def _pedir(self, url, form=None, ajax=False):
        self.pedidos.append((url, form))
        if form is not None and "wwv_flow.accept" in url:
            itens = {i["n"]: i["v"] for i in json.loads(form["p_json"])["pageItems"]["itemsToSubmit"]}
            self.envios.append((form["p_request"], itens))
            self.inst = itens.get("INSTITUICAO")
            return url, json.dumps({"redirectURL": "f?p=839:1:777:::::"})
        if form is not None and "wwv_flow.ajax" in url:
            assert form["p_widget_action"] == "paginate"
            ini = int(form["p_pg_min_row"]) - 1
            parte, rod = self._lista(self.ultima_lista, ini)
            cab = [("DESC_CARGO", "Cargo"), ("'DETALHAR'", "Detalhar")] if self.ultima_lista and \
                self.ultima_lista[0][0][0] == "DESC_CARGO" else self.cab
            return url, relatorio(cab, parte, rod)
        q = urllib.parse.unquote(url.split("f?p=", 1)[1])
        partes = q.split(":")
        pag = partes[1]
        nomes = partes[6].split(",") if len(partes) > 6 else []
        valores = partes[7].split(",") if len(partes) > 7 else []
        itens = dict(zip(nomes, valores))
        if pag == "1":
            if "GLOBAL_EXERCICIO" in itens and int(itens["GLOBAL_EXERCICIO"]) in (2024, 2025, 2026):
                self.ano = int(itens["GLOBAL_EXERCICIO"])
            return url, self.paginas_inicio(self)
        if itens.get("P8_PESQUISA") == "1":
            self.mes = int(itens["P8_MES"])
            codigos = self.meses.get((self.ano, self.mes), {})
            linhas = [cargo(n, c, sessao="777" if self.por_pagina else "") for n, c in self.cargos if c in codigos]
            self.ultima_lista = linhas
            if not linhas:
                return url, relatorio([], []).replace("<table", "Dados não encontrados<table")
            parte, rod = self._lista(linhas)
            return url, relatorio([("DESC_CARGO", "Cargo"), ("'DETALHAR'", "Detalhar")], parte, rod)
        if itens.get("P8_PESQUISA") == "2":
            assert partes[2] == "777", url   # o link sem sessão ganhou a sessão
            linhas = self.meses[(self.ano, self.mes)][int(itens["P8_CARGO"])]
            self.ultima_lista = linhas
            parte, rod = self._lista(linhas)
            return url, relatorio(self.cab, parte, rod)
        raise AssertionError(url)


SALTO = {"uf": "SP", "municipio": "Salto", "orgao": "camara", "ibge": "3545209", "empresa": "outra:giap.com.br",
         "link": "https://cmsalto.giap.com.br/ords/cmsalto/f?p=839:8::PESQUISAR:::P8_PESQUISA,P8_CARGO:2,,"}


def mes_salto(liq_almir):
    return {1: [pessoa_salto("CLAYTON PRESIDENTE", "PRESIDENTE", "VEREADORES", "12.500,00", "3.245,12",
                             "9.254,88", local="VEREADORES"),
                ["NOME", ""] and [("NOME", ""), ("CARGO", ""), ("P8_PARAMETRO_52", "12.500,00")]],
            2: [pessoa_salto("ALMIR VEREADOR", "VEREADOR", "VEREADORES", "10.000,00", "1,00", liq_almir),
                pessoa_salto("JOSE APOSENTADO", "VEREADOR APOSENTADO", "INATIVOS", "5.000,00", "0,00", "5.000,00")],
            3: [pessoa_salto("ANA ASSESSORA", "ASSESSOR PARLAMENTAR", "COMISSAO", "4.000,00", "0,00", "4.000,00")]}


class TestGiap(unittest.TestCase):
    def salto(self):
        return PortalFalso(lambda p: inicio(ano=p.ano),
                           [("ASSESSOR PARLAMENTAR", 3), ("PRESIDENTE", 1), ("VEREADOR", 2)], None,
                           {(2026, 11): mes_salto("9.999,00"), (2026, 10): mes_salto("8.888,00")})

    def test_camara_presidente_pelo_regime_e_sem_aposentado(self):
        p = self.salto()
        linhas, resumo = giap.coletar(SALTO, 2, hoje=HOJE, apex=p)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        self.assertEqual(resumo["consulta"], "https://cmsalto.giap.com.br/ords/cmsalto/f?p=839:8")
        self.assertEqual(sorted((x.competencia, x.nome) for x in linhas),
                         [("2026-10", "ALMIR VEREADOR"), ("2026-10", "CLAYTON PRESIDENTE"),
                          ("2026-11", "ALMIR VEREADOR"), ("2026-11", "CLAYTON PRESIDENTE")])
        clay = next(x for x in linhas if x.nome == "CLAYTON PRESIDENTE" and x.competencia == "2026-11")
        self.assertEqual((clay.mandato, clay.bruto, clay.liquido, clay.situacao, clay.empresa),
                         ("vereador", 12500.0, 9254.88, "Pagamento; VEREADORES", "giap"))
        almir = next(x for x in linhas if x.nome == "ALMIR VEREADOR" and x.competencia == "2026-10")
        self.assertEqual((almir.bruto, almir.liquido, almir.ibge), (10000.0, 8888.0, 3545209))
        # só os cargos de mandato (e os da Mesa) foram abertos: o de assessor não
        abertos = {re.search(r"P8_CARGO[^:]*:2,(\d+)", urllib.parse.unquote(u)).group(1)
                   for u, f in p.pedidos if f is None and ":2," in urllib.parse.unquote(u)}
        self.assertEqual(abertos, {"1", "2"})
        # dezembro ainda vazio: procurou e seguiu para trás
        self.assertTrue(any("P8_MES,P8_TIPO_INFO:1,12,1" in urllib.parse.unquote(u) for u, _ in p.pedidos))

    def test_ano_anterior_pela_pagina_inicial(self):
        p = PortalFalso(lambda p: inicio(ano=p.ano), [("PREFEITO", 1)], None,
                        {(2026, 1): {1: [pessoa_salto("P1", "PREFEITO", "AGENTE POLITICO", "30.000,00", "0", "1")]},
                         (2025, 12): {1: [pessoa_salto("P1", "PREFEITO", "AGENTE POLITICO", "30.000,00", "0", "2")]}})
        org = dict(SALTO, orgao="prefeitura")
        linhas, resumo = giap.coletar(org, 2, hoje=date(2026, 1, 20), apex=p)
        self.assertEqual([(x.competencia, x.liquido, x.mandato) for x in linhas],
                         [("2026-01", 1.0, "prefeito"), ("2025-12", 2.0, "prefeito")])
        self.assertTrue(any("GLOBAL_EXERCICIO:2025" in u for u, _ in p.pedidos))

    def test_instituicao_paginacao_e_bruto_em_partes(self):
        cab = [("NOME", "Nome"), ("DESC_LOCAL", "Local"), ("TIPO_FOLHA", "Tipo de Folha"), ("DESC_CARGO", "Cargo"),
               ("REMUNERACAO", "Remuneração"), ("PLANO_CARREIRA", "Plano"), ("FERIAS", "Férias"),
               ("DESCONTOS", "Descontos"), ("ORGAO", "Orgão")]
        cargos = [(f"CARGO {i:02d}", 100 + i) for i in range(20)] + [("VEREADOR", 1)]
        vereadores = [[("NOME", f"VER {i:02d}"), ("DESC_LOCAL", "CAMARA"), ("TIPO_FOLHA", "Pagamento"),
                       ("DESC_CARGO", "VEREADOR"), ("REMUNERACAO", "10.000,00"), ("PLANO_CARREIRA", "0,00"),
                       ("FERIAS", "1.000,50"), ("DESCONTOS", "2.000,00"), ("ORGAO", "1")] for i in range(17)]
        abril = {c: [] for _, c in cargos} | {1: vereadores}
        p = PortalFalso(lambda p: inicio([("1", "Prefeitura Municipal De Cotia"), ("2", "Câmara Municipal De Cotia"),
                                          ("3", "Inst Prev Serv Publicos"), ("", "Consolidado")], marcada=p.inst,
                                         ano=p.ano),
                        cargos, None, {(2026, 4): abril}, cab=cab, por_pagina=15,
                        base="https://cotia.giap.com.br/ords/cotia/")
        org = {"uf": "SP", "municipio": "Cotia", "orgao": "camara", "ibge": "3513009", "empresa": "outra:giap.com.br",
               "link": "https://cotia.giap.com.br/ords/cotia/f?p=839:8:12::::P8_MES:4:"}
        linhas, resumo = giap.coletar(org, 12, hoje=HOJE, apex=p)
        self.assertEqual(p.envios[0][0], "INSTITUICAO")
        self.assertEqual(p.envios[0][1]["INSTITUICAO"], "2")
        self.assertEqual(len(linhas), 17)   # 15 na primeira página e 2 pelo "Próximo"
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-04", 1))
        v = linhas[0]
        self.assertEqual((v.bruto, v.liquido, v.situacao, v.mandato), (11000.5, 9000.5, "Pagamento", "vereador"))
        # a lista de cargos também veio em páginas (o VEREADOR é o 21º cargo)
        self.assertTrue(any(f and f.get("p_pg_min_row") == "16" for _, f in p.pedidos))

    def test_detalhe_sem_nome_na_camara_e_sem_consulta(self):
        cab = [("MATRICULA", "Matrícula"), ("CARGO", "Cargo"), ("PROVENTO", "Salário Bruto")]
        p = PortalFalso(lambda p: inicio(ano=p.ano), [("ADMINISTRADOR", 9), ("PREFEITO", 1)], None,
                        {(2026, 11): {9: [[("MATRICULA", "1"), ("CARGO", "ADMINISTRADOR"), ("PROVENTO", "1,00")]],
                                      1: [[("MATRICULA", "2"), ("CARGO", "PREFEITO"), ("PROVENTO", "9,00")]]}},
                        cab=cab)
        with self.assertRaisesRegex(SemConsulta, "nome"):
            giap.coletar(SALTO, 2, hoje=HOJE, apex=p)

    def test_prefeitura_sem_nome_usa_os_eleitos_do_tse(self):
        # Prefeitura de Cotia: o detalhe não traz o nome; prefeito e vice saem dos eleitos de 2024
        cab = [("MATRICULA", "Matrícula"), ("CARGO", "Cargo"), ("PROVENTO", "Salário Bruto")]
        p = PortalFalso(lambda p: inicio(ano=p.ano), [("ADMINISTRADOR", 9), ("PREFEITO", 1)], None,
                        {(2026, 11): {9: [[("MATRICULA", "1"), ("CARGO", "ADMINISTRADOR"), ("PROVENTO", "1,00")]],
                                      1: [[("MATRICULA", "2"), ("CARGO", "PREFEITO"), ("PROVENTO", "9,00")]]}},
                        cab=cab)
        org = dict(SALTO, orgao="prefeitura", uf="SP", municipio="Cotia", ibge="3513009")
        with mock.patch.object(giap, "nomes_eleitos", lambda o: {"prefeito": "PREFEITO DO TSE"}):
            linhas, resumo = giap.coletar(org, 2, hoje=HOJE, apex=p)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto) for x in linhas],
                         [("2026-11", "prefeito", "PREFEITO DO TSE", 9.0)])
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertEqual(resumo["cargos"], "PREFEITO")

    def test_siarh_com_captcha(self):
        p = PortalFalso(lambda p: inicio(titulo="Portal Transparência SIARH"), [], None, {})
        org = dict(SALTO, municipio="São Luís", orgao="prefeitura",
                   link="https://saoluis.giap.com.br/ords/saoluis/f?p=1618:1")
        with self.assertRaisesRegex(SemConsulta, "captcha"):
            giap.coletar(org, 2, hoje=HOJE, apex=p)

    def test_aplicativo_nao_disponivel_e_erro(self):
        p = PortalFalso(lambda p: "<title>Aplicativo Não Disponível</title>Aplicativo Não Disponível", [], None, {})
        with self.assertRaisesRegex(ConnectionError, "Não Disponível"):
            giap.coletar(SALTO, 2, hoje=HOJE, apex=p)

    def test_camara_com_link_da_pagina_inicial(self):
        org = dict(SALTO, link="https://capivari.obaratec.com.br/ords/capivari/f?p=839:1:::::P1_MODAL:0")
        with self.assertRaisesRegex(SemConsulta, "página inicial"):
            giap.coletar(org, 2, hoje=HOJE, apex=self.salto())

    def test_prefeito_na_folha_da_camara_e_descartado(self):
        cab = dict(CAB_SALTO)
        linhas = [dict(pessoa_salto("P", "PREFEITO", "AGENTE POLITICO", "1,00", "0", "1,00")),
                  dict(pessoa_salto("V", "VEREADOR", "VEREADORES", "2,00", "0", "2,00"))]
        self.assertEqual([e["nome"] for e in giap.eleitos(cab, linhas, camara=True)[0]], ["V"])
        self.assertEqual([e["nome"] for e in giap.eleitos(cab, linhas, camara=False)[0]], ["P"])

    def test_folha_do_13_fica_de_fora(self):
        linha = dict(pessoa_salto("V", "VEREADOR", "VEREADORES", "2,00", "0", "2,00"))
        linha["TIPO_FOLHA"] = "Segunda Parcela 13"
        self.assertEqual(giap.eleitos(dict(CAB_SALTO), [linha], camara=True), ([], 1))

    def test_mes_so_com_suplementar_nao_conta(self):
        def det(tipo):
            linha = pessoa_salto("ALMIR VEREADOR", "VEREADOR", "VEREADORES", "10.000,00", "0,00", "10.000,00")
            return [[(k, tipo if k == "TIPO_FOLHA" else v) for k, v in linha]]
        p = PortalFalso(lambda p: inicio(ano=p.ano), [("VEREADOR", 2)], None,
                        {(2026, 11): {2: det("Pagamento") + det("Suplementar")}, (2026, 10): {2: det("Suplementar")},
                         (2026, 9): {2: det("Pagamento")}})
        linhas, resumo = giap.coletar(SALTO, 2, hoje=HOJE, apex=p)
        self.assertEqual(sorted((x.competencia, x.situacao) for x in linhas),
                         [("2026-09", "Pagamento; VEREADORES"), ("2026-11", "Pagamento; VEREADORES"),
                          ("2026-11", "Suplementar; VEREADORES")])
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_cargos_de_interesse(self):
        self.assertTrue(giap.cargo_de_interesse("VICE PREFEITO", False))
        self.assertTrue(giap.cargo_de_interesse("PRESIDENTE", True))
        self.assertTrue(giap.cargo_de_interesse("1º SECRETÁRIO", True))
        self.assertFalse(giap.cargo_de_interesse("PRESIDENTE", False))
        self.assertFalse(giap.cargo_de_interesse("CHEFE DE GABINETE PRESIDENCIA", True))
        self.assertFalse(giap.cargo_de_interesse("ASSESSOR DO PREFEITO", False))
        self.assertFalse(giap.cargo_de_interesse("VEREADOR APOSENTADO", True))


if __name__ == "__main__":
    unittest.main()
