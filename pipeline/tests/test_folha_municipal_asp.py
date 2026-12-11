"""Robô da ASP (e-transparência) sem rede: portais GeneXus falsos que respondem aos eventos como os de verdade."""

import html
import json
import re
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import asp

HOJE = date(2026, 12, 5)


def _pagina(estado: dict, corpo: str = "", acao: str = "pagina") -> str:
    gx = html.escape(json.dumps(estado, ensure_ascii=False), quote=False).replace("'", "&#039;")
    return (f'<html><form id="MAINFORM" method="post" action="{acao}">{corpo}'
            f"<input type=\"hidden\" name=\"GXState\" value='{gx}'/></form></html>")


def _valores(pares, sel="0"):
    return json.dumps({"isset": True, "s": sel, "v": [list(p) for p in pares]}, ensure_ascii=False)


# --- versão antiga ---

COLS = ["CARGAID", "UNIDADEGESTORARHEXERCICIO", "SERVIDORMES", "SERVIDORNOME", "SERVIDORCARGODESC",
        "FOLHADESCRICAO", "CALCULOSALARIOBRUTO", "CALCULOVENCIMENTO", "CALCULOSALARIOLIQUIDO"]
CARGOS_PM = [("0", "TODOS"), ("2", "PREFEITO MUNICIPAL"), ("3", "VICE-PREFEITO"), ("7", "SECRETARIO DO PREFEITO"),
             ("9", "VEREADOR")]
# (ano, mês) -> cargo -> linhas (nome, folha, bruto, vencimento, líquido)
FOLHA_ANTIGA = {
    (2026, 12): {"2": [("JOAO", "AUXÍLIO TRANSPORTE", "0,00", "18766,80", "0,00")]},  # dezembro ainda vazio
    (2026, 11): {"2": [("JOAO", "FOLHA NORMAL", "18766,80", "18766,80", "14000,00"),
                       ("JOAO", "AUXÍLIO TRANSPORTE", "0,00", "18766,80", "0,00"),
                       ("JOAO", "13º SALÁRIO", "9383,40", "18766,80", "9000,00")],
                 "3": [("MARIA", "FOLHA NORMAL", "13032,50", "13032,50", "9640,94")]},
    (2026, 10): {"2": [("JOAO", "FOLHA NORMAL", "18766,80", "18766,80", "14000,00")]},
    (2025, 12): {"2": [("JOAO", "FOLHA NORMAL", "18000,00", "18000,00", "13500,00")]},
}
POR_PAGINA = 2


class PortalAntigo:
    """A `wppessoalconsulta` e a `wwpessoalservidor` de um etransparencia, com grade de 2 linhas por página."""

    BASE = "https://s2.asp.srv.br/etransparencia.pm.teste.sp/servlet/"

    def __init__(self, folha=None, lgpd=False, fora=False, cargos=CARGOS_PM, identidade=None, lgpd_enter=0):
        self.folha = FOLHA_ANTIGA if folha is None else folha
        self.cargos = cargos
        self.lgpd, self.fora = lgpd, fora
        self.identidade = identidade   # (nome, CPF, e-mail) que a tela de LGPD aceita
        self.lgpd_enter = lgpd_enter    # quantas buscas ainda reabrem a LGPD (portal instável)
        self.autorizado = False
        self.pedidos = []
        self.url_final = ""

    def _consulta(self):
        corpo = '<input type="text" name="vEXERCICIO" value="2026"/><div id="TXBSERVIDOR">Relação de Servidores</div>'
        return _pagina({"GX_AJAX_KEY": "x"}, corpo, "wppessoalconsulta")

    def _lgpd(self):
        corpo = ('<input type="text" name="vNOME" value=""/><input type="text" name="vCPF" value=""/>'
                 '<input type="email" name="vEMAIL" value=""/>')
        return _pagina({"GX_AJAX_KEY": "x"}, corpo, "wpcontrolelgpd?tok")

    def _servidor(self, ano, linhas=(), inicio=0, mes=11, cargo="0"):
        props = [[f"{c}_0001", ""] for c in COLS]
        props[2] = [{"isset": True}, "SERVIDORMES_0001", 1]  # o mês é uma caixa: o nome vem em segundo
        grade = {"GridName": "Grid1", "0": {"Props": props}} if linhas else {"GridName": "Grid1"}
        trecho = linhas[inicio:inicio + POR_PAGINA]
        dados = [["6009", str(ano), str(mes), n, c, f, b, v, liq] for n, c, f, b, v, liq in trecho]
        estado = {"vSERVIDORCARGOID_Values": _valores(self.cargos), "Grid1ContainerData": json.dumps(grade),
                  "GRID1_Rows": str(POR_PAGINA), "GRID1_nFirstRecordOnPage": str(inicio),
                  "GRID1_nEOF": "1" if inicio + POR_PAGINA >= len(linhas) else "0",
                  "CALCULOSALARIOBRUTO_Visible": "1", "CALCULOVENCIMENTO_Visible": "0",
                  "filtro": [mes, cargo]}
        dv = html.escape(json.dumps(dados, ensure_ascii=False), quote=False).replace("'", "&#039;")
        corpo = (f'<input type="text" name="vUNIDADEGESTORARHEXERCICIO" value="{ano}"/>'
                 f'<select name="vSERVIDORCARGOID"><option value="0" selected>TODOS</option></select>'
                 f'<select name="vMES"><option value="12" selected>DEZEMBRO</option></select>'
                 f"<input type=\"hidden\" name=\"Grid1ContainerDataV\" value='{dv}'/>")
        return _pagina(estado, corpo, f"wwpessoalservidor?ano{ano}")

    def pedir(self, url, form=None, referer=None):
        self.pedidos.append((url, dict(form) if form else None))
        self.url_final = url
        if self.fora:
            return 404, "Not Found"
        if url.endswith("wppessoalconsulta") and form is None:
            if self.lgpd and not self.autorizado:
                self.url_final = self.BASE + "wpcontrolelgpd?abc"
                return 200, self._lgpd()
            return 200, self._consulta()
        if "wpcontrolelgpd" in url and form is not None:
            assert json.loads(form["GXState"])["_EventName"] == "EENTER."
            if (form.get("vNOME"), form.get("vCPF"), form.get("vEMAIL")) == self.identidade:
                self.autorizado = True
                self.url_final = self.BASE + "wppessoalconsulta"
                return 200, self._consulta()
            self.url_final = self.BASE + "wpcontrolelgpd?abc"
            return 200, self._lgpd()
        estado = json.loads(form["GXState"])
        ev = estado["_EventName"]
        if ev == "E'SERVIDOR'.":
            ano = int(form["vUNIDADEGESTORARHEXERCICIO"])
            if ano < 2025:  # o portal volta o ano mais novo que tem
                ano = 2025
            self.url_final = self.BASE + f"wwpessoalservidor?ano{ano}"
            return 200, self._servidor(ano)
        ano = int(re.search(r"ano(\d+)", url).group(1))
        if ev == "EENTER.":
            if self.lgpd_enter > 0:  # portal instável: reabre a LGPD na busca, como o de Tambaú
                self.lgpd_enter -= 1
                self.url_final = self.BASE + "wwpessoalservidor?gated"
                return 200, self._lgpd()
            mes, cargo = int(form["vMES"]), form["vSERVIDORCARGOID"]
            assert form["vSERVIDORREGIMEID"] == "0"
            assert estado["GRID1_nFirstRecordOnPage"] == "0", "a busca parte da página do ano"
            linhas = [(n, nome_cargo, f, b, v, liq) for n, f, b, v, liq in self.folha.get((ano, mes), {}).get(cargo, [])
                      for c, nome_cargo in CARGOS_PM if c == cargo]
            return 200, self._servidor(ano, linhas, 0, mes, cargo)
        if ev == "EGRID1PAGING.":
            assert form["GRID1PAGING"] == "NEXT"
            mes, cargo = estado["filtro"]
            linhas = [(n, nome_cargo, f, b, v, liq) for n, f, b, v, liq in self.folha.get((ano, mes), {}).get(cargo, [])
                      for c, nome_cargo in CARGOS_PM if c == cargo]
            inicio = min(int(estado["GRID1_nFirstRecordOnPage"]) + POR_PAGINA, max(len(linhas) - 1, 0))
            return 200, self._servidor(ano, linhas, inicio, mes, cargo)
        raise AssertionError(ev)


ORGAO_PM = {"uf": "SP", "municipio": "Teste", "orgao": "prefeitura", "ibge": "3500000",
            "empresa": "outra:asp.srv.br", "link": PortalAntigo.BASE + "wwpessoalservidor?rXGyD5hur9q"}


class Antigo(unittest.TestCase):
    def test_coleta_prefeito_e_vice_mes_a_mes(self):
        s = PortalAntigo()
        linhas, resumo = asp.coletar(ORGAO_PM, 3, s, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)  # de set/2026 para trás, 6 meses vazios: para
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE-PREFEITO")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-10", "2026-11"])
        nov = sorted((x.nome, x.mandato, x.situacao, x.bruto, x.liquido) for x in linhas if x.competencia == "2026-11")
        self.assertEqual(nov, [("JOAO", "prefeito", "13º SALÁRIO", 9383.4, 9000.0),
                               ("JOAO", "prefeito", "AUXÍLIO TRANSPORTE", 0.0, 0.0),  # 3 folhas: duas páginas
                               ("JOAO", "prefeito", "FOLHA NORMAL", 18766.8, 14000.0),
                               ("MARIA", "vice-prefeito", "FOLHA NORMAL", 13032.5, 9640.94)])
        self.assertTrue(all(x.empresa == "outra:asp.srv.br" for x in linhas))
        self.assertEqual(linhas[0].fonte, PortalAntigo.BASE + "wwpessoalservidor?ano2026")

    def test_vira_o_ano_pela_pagina_de_consulta(self):
        s = PortalAntigo()
        linhas, resumo = asp.coletar(ORGAO_PM, 1, s, date(2026, 1, 10))
        self.assertEqual(resumo["ultimo_mes"], "2025-12")
        self.assertEqual([(x.nome, x.bruto, x.fonte[-7:]) for x in linhas], [("JOAO", 18000.0, "ano2025")])
        anos = [f["vUNIDADEGESTORARHEXERCICIO"] for _, f in s.pedidos
                if f and json.loads(f["GXState"])["_EventName"] == "E'SERVIDOR'."]
        self.assertEqual(anos, ["2026", "2025"])

    def test_so_pede_os_cargos_do_mandato_da_prefeitura(self):
        s = PortalAntigo()
        asp.coletar(ORGAO_PM, 1, s, HOJE)
        cargos = {f["vSERVIDORCARGOID"] for _, f in s.pedidos if f and json.loads(f["GXState"])["_EventName"] == "EENTER."}
        self.assertEqual(cargos, {"2", "3"})  # nem o secretário do prefeito, nem o vereador

    def test_dezembro_so_com_auxilio_zerado_nao_conta(self):
        linhas, resumo = asp.coletar(ORGAO_PM, 1, PortalAntigo(), HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertNotIn("2026-12", {x.competencia for x in linhas})

    def test_portal_que_pede_cpf_sem_identidade_fica_sem_consulta(self):
        with mock.patch.dict("os.environ", {}, clear=True), self.assertRaisesRegex(asp.SemConsulta, "CPF"):
            asp.coletar(ORGAO_PM, 2, PortalAntigo(lgpd=True), HOJE)

    def test_preenche_lgpd_com_a_identidade_do_ambiente(self):
        ident = {"REQUERENTE_NOME": "Fulano de Teste", "REQUERENTE_CPF": "00000000000",
                 "REQUERENTE_EMAIL": "fulano@example.com"}
        s = PortalAntigo(lgpd=True, identidade=(ident["REQUERENTE_NOME"], ident["REQUERENTE_CPF"],
                                                ident["REQUERENTE_EMAIL"]))
        with mock.patch.dict("os.environ", ident):
            linhas, resumo = asp.coletar(ORGAO_PM, 2, s, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertTrue(any(x.nome == "JOAO" for x in linhas))
        lgpd = [f for u, f in s.pedidos if f and "wpcontrolelgpd" in u]
        self.assertEqual(len(lgpd), 1)
        self.assertEqual((lgpd[0]["vNOME"], lgpd[0]["vCPF"]), (ident["REQUERENTE_NOME"], ident["REQUERENTE_CPF"]))
        self.assertNotIn(ident["REQUERENTE_CPF"], str(linhas))  # o CPF não vaza para as linhas

    def test_lgpd_recusado_fica_sem_consulta(self):
        ident = {"REQUERENTE_NOME": "Fulano", "REQUERENTE_CPF": "00000000000", "REQUERENTE_EMAIL": "f@example.com"}
        with mock.patch.dict("os.environ", ident), self.assertRaisesRegex(asp.SemConsulta, "LGPD"):
            asp.coletar(ORGAO_PM, 2, PortalAntigo(lgpd=True, identidade=("Outro", "111", "o@example.com")), HOJE)

    def test_portal_instavel_que_reabre_lgpd_na_busca_ainda_coleta(self):
        ident = {"REQUERENTE_NOME": "Fulano de Teste", "REQUERENTE_CPF": "00000000000",
                 "REQUERENTE_EMAIL": "fulano@example.com"}
        s = PortalAntigo(lgpd=True, identidade=(ident["REQUERENTE_NOME"], ident["REQUERENTE_CPF"],
                                                ident["REQUERENTE_EMAIL"]), lgpd_enter=3)
        with mock.patch.dict("os.environ", ident):
            linhas, resumo = asp.coletar(ORGAO_PM, 1, s, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertTrue(linhas)

    def test_portal_fora_do_ar(self):
        with self.assertRaisesRegex(asp.SemConsulta, "404"):
            asp.coletar(ORGAO_PM, 2, PortalAntigo(fora=True), HOJE)

    def test_folha_vazia_fica_sem_consulta(self):
        with self.assertRaisesRegex(asp.SemConsulta, "vazia"):  # a lista de cargos só tem "TODOS"
            asp.coletar(ORGAO_PM, 2, PortalAntigo(folha={}, cargos=[("0", "TODOS")]), HOJE)

    def test_sem_cargo_de_mandato_volta_vazio(self):
        linhas, resumo = asp.coletar(ORGAO_PM, 2, PortalAntigo(cargos=[("0", "TODOS"), ("7", "MOTORISTA")]), HOJE)
        self.assertEqual((linhas, resumo["cargos"], resumo["meses_publicados"]), ([], "", 0))

    def test_camara_sem_vereador_na_lista_da_prefeitura(self):
        camara = ORGAO_PM | {"orgao": "camara", "link": PortalAntigo.BASE.replace(".pm.", ".cm.") + "portal"}
        s = PortalAntigo(folha={(2026, 11): {"9": [("ANA", "FOLHA NORMAL", "5000,00", "5000,00", "4000,00")]}})
        linhas, resumo = asp.coletar(camara, 1, s, HOJE)
        self.assertEqual([(x.nome, x.mandato, x.cargo) for x in linhas], [("ANA", "vereador", "VEREADOR")])


# --- versão nova ---

FOLHA_NOVA = {  # mês -> cargo -> linhas (nome, bruto, líquido)
    11: {"1": [(f"VEREADOR {i:02d}", "3500.00", "3191.42") for i in range(1, 12)],  # 11: duas páginas de 10
         "3": [("PRESIDENTE", "4900.00", "4412.50")]},
    10: {"1": [(f"VEREADOR {i:02d}", "3500.00", "3191.42") for i in range(1, 12)]},
}


class PortalNovo:
    """`wpconsultafuncionario` da versão nova; guarda a página da grade na sessão, como o de verdade."""

    BASE = "https://s52.asp.srv.br/adm.teste.sp/"

    def __init__(self, folha=None):
        self.folha = FOLHA_NOVA if folha is None else folha
        self.pagina_sessao = 1
        self.pedidos = []
        self.url_final = ""

    def _tela(self, ano, mes=0, cargos=(), funcionarios=(), paginas=0, atual=0):
        estado = {"vEXERCICIO": str(ano), "vCARGO_Values": _valores([("0", "Todos")] + list(cargos)),
                  "vGRIDPAGECOUNT": str(paginas), "vGRIDCURRENTPAGE": str(atual), "mes": mes,
                  "vSDSAIDAFUNCIONARIOS": json.dumps({"Sucesso": True, "Funcionario": list(funcionarios)})}
        corpo = '<select name="vCARGO"><option value="0" selected>Todos</option></select>' \
                '<select name="vMES"><option value="0" selected>(Selecione)</option></select>'
        return _pagina(estado, corpo, f"com.asp.transparencia.wpconsultafuncionario?ano{ano}")

    def _func(self, mes, cargo):
        nome_cargo = {"1": "VEREADOR", "3": "PRESIDENTE DA CAMARA"}[cargo]
        return [{"FuncionarioNome": n, "FuncionarioCPF": "***.123.456-**", "FuncionarioCargoDesc": nome_cargo,
                 "FuncionarioFolhaDesc": "Folha Normal", "FuncionarioTotalBruto": b, "FuncionarioTotalLiquido": liq}
                for n, b, liq in self.folha.get(mes, {}).get(cargo, [])]

    def pedir(self, url, form=None, referer=None):
        self.pedidos.append((url, dict(form) if form else None))
        self.url_final = url
        if form is None:
            extra = asp._extra(url)
            assert extra["50"] == 46 and extra["Mes"] == 0
            return 200, self._tela(extra["2"])
        estado = json.loads(form["GXState"])
        ev, ano = estado["_EventName"], int(estado["vEXERCICIO"])
        if ano != 2026:
            return 200, self._tela(ano)
        if ev == "EVMES.CONTROLVALUECHANGED.":
            mes = int(form["vMES"])
            cargos = [("6", "ASSESSOR DE GABINETE"), ("3", "PRESIDENTE DA CAMARA"), ("1", "VEREADOR")] \
                if mes in self.folha else []
            return 200, self._tela(ano, mes, cargos)
        mes, cargo = int(form["vMES"]), form["vCARGO"]
        assert cargo in ("1", "3"), "só cargos de vereador"
        func = self._func(mes, cargo)
        paginas = -(-len(func) // 10)
        if ev == "E'DOSEARCH'.":
            pag = min(self.pagina_sessao, max(paginas, 1))  # a busca volta na página que a sessão guardou
        else:
            assert ev == "EGRIDPAGINATIONBAR.CHANGEPAGE."
            pag = int(estado["GRIDPAGINATIONBAR_Selectedpage"])
        self.pagina_sessao = pag
        return 200, self._tela(ano, mes, (), func[(pag - 1) * 10:pag * 10], paginas, pag)


EXTRA = {"1": "0035", "2": 2026, "3": 3, "Mes": 0, "50": 46, "124": 1, "131": 2, "188": ""}
ORGAO_CM = {"uf": "SP", "municipio": "Teste", "orgao": "camara", "ibge": "3500000", "empresa": "outra:asp.srv.br",
            "link": asp._url_extra(PortalNovo.BASE, EXTRA)}


class Novo(unittest.TestCase):
    def test_extra_parm_vai_e_volta(self):
        self.assertEqual(asp._extra(ORGAO_CM["link"]), EXTRA)
        self.assertIn("ExtraParm=%257B%25221%2522%253A%25220035%2522", ORGAO_CM["link"])  # como no portal

    def test_coleta_vereadores_com_duas_paginas(self):
        s = PortalNovo()
        linhas, resumo = asp.coletar(ORGAO_CM, 12, s, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")
        por_mes = {m: sorted(x.nome for x in linhas if x.competencia == m) for m in ("2026-11", "2026-10")}
        self.assertEqual(len(por_mes["2026-11"]), 12)
        # a sessão ficou na página 2 depois de novembro; outubro ainda vem inteiro, sem repetir ninguém
        self.assertEqual(por_mes["2026-10"], [f"VEREADOR {i:02d}" for i in range(1, 12)])
        self.assertTrue(all(x.mandato == "vereador" and x.situacao == "Folha Normal" for x in linhas))
        self.assertEqual([x.bruto for x in linhas if x.nome == "PRESIDENTE"], [4900.0])
        self.assertNotIn("123.456", str(linhas))

    def test_portal_inicial_que_aponta_para_a_versao_antiga(self):
        grade = [["<i class='x'></i>", "Receitas", "0001", "1"],
                 ["<i class='y'></i>", "Gestão de Pessoas", "0003", PortalAntigo.BASE + "wppessoalconsulta", "4"]]
        dv = html.escape(json.dumps(grade, ensure_ascii=False), quote=False).replace("'", "&#039;")
        inicio = _pagina({"vSDCONFIGTRANSPARENCIA": json.dumps({"ConfigTransparenciaId": 1})},
                         f"<input type=\"hidden\" name=\"GridmoduloContainerDataV\" value='{dv}'/>", "portal")

        class Inicio(PortalAntigo):
            def pedir(self, url, form=None, referer=None):
                if url.endswith("portal?1"):
                    self.url_final = url
                    return 200, inicio
                return super().pedir(url, form, referer)
        orgao = ORGAO_PM | {"link": "https://s143.asp.srv.br/admweb.teste.sp/com.asp.transparencia.portal?1"}
        linhas, resumo = asp.coletar(orgao, 1, Inicio(), HOJE)
        self.assertEqual(resumo["consulta"], PortalAntigo.BASE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_link_de_outro_tipo(self):
        with self.assertRaises(asp.SemConsulta):
            asp.coletar(ORGAO_PM | {"link": "https://www.teste.sp.gov.br/"}, 1, PortalNovo(), HOJE)


class Partes(unittest.TestCase):
    def test_numero(self):
        self.assertEqual(asp._num("13032,50"), 13032.5)
        self.assertEqual(asp._num("13.032,50"), 13032.5)
        self.assertEqual(asp._num("3500.00"), 3500.0)
        self.assertIsNone(asp._num(""))

    def test_cargos_por_orgao(self):
        ops = [("0", "TODOS"), ("1", "VEREADOR"), ("2", "PREFEITO(A)"), ("3", "VICE PREFEITO"),
               ("4", "ASSESSOR DE VEREADOR"), ("5", "CHEFE DE GABINETE DO PREFEITO"), ("6", "PRESIDENTE DA CÂMARA")]
        self.assertEqual(asp._cargos(ops, "prefeitura"), [("2", "PREFEITO(A)"), ("3", "VICE PREFEITO")])
        self.assertEqual(asp._cargos(ops, "camara"), [("1", "VEREADOR"), ("6", "PRESIDENTE DA CÂMARA")])

    def test_campos_do_formulario(self):
        p = asp.Pagina(_pagina({"a": 1}, '<input name="x" value="1"/><input type="button" name="b" value="B"/>'
                                         '<select name="s"><option value="1">um</option>'
                                         '<option selected value="2">dois</option></select>'), "https://h/p")
        self.assertEqual(p.campos(), {"x": "1", "s": "2", "GXState": json.dumps({"a": 1})})
        self.assertEqual(p.acao, "https://h/pagina")
        self.assertEqual(urllib.parse.urlparse(p.acao).netloc, "h")


if __name__ == "__main__":
    unittest.main()
