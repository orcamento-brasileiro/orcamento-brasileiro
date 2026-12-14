"""Testes do robô do WebFolha Transparência (Prefeitura de Paragominas/PA), sem rede.

As grades são as respostas reais de navigate.do de novembro de 2026 (cargo "PREFEITO"), sem mudança; a grade não tem CPF.

    uv run -q python -m unittest tests.test_folha_municipal_webfolha
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import webfolha as wf

ORGAO = {"ibge": "1505502", "uf": "PA", "municipio": "Paragominas", "orgao": "prefeitura", "empresa": "webfolha",
         "link": "http://app.paragominas.pa.gov.br:8088/TFO001/open.do?sys=TFO"}

FUNCIONAL = "cols_1036700 = [{'name':'field1030653','title':'Matrícula','type':'text','component':'HTMLEdit','width':'100','visible':true,'comp':'MakerEdit1','showIf':'true'}, {'name':'field1030654','title':'Nome','type':'text','component':'HTMLEdit','width':'300','visible':true,'comp':'MakerEdit2','showIf':'true'}, {'name':'field1030655','title':'Cargo / Função','type':'text','component':'HTMLEdit','width':'340','visible':true,'comp':'MakerEdit3','showIf':'true'}, {'name':'field1036687','title':'Secretaria','type':'text','component':'HTMLEdit','width':'140','visible':true,'comp':'MakerEdit5','showIf':'true'}, {'name':'field1036688','title':'Setor','type':'text','component':'HTMLEdit','width':'230','visible':true,'comp':'MakerEdit6','showIf':'true'}, {'name':'field1036690','title':'Admissão','type':'datetime','component':'HTMLEdit','format':'dd/MM/yyyy','align':'left','width':'100','visible':true,'comp':'MakerEdit8','showIf':'true'}, {'name':'field1036689','title':'Demissão','type':'datetime','component':'HTMLEdit','format':'dd/MM/yyyy','align':'left','width':'100','visible':true,'comp':'MakerEdit7','showIf':'true'}, {'name':'field1036691','title':'Carga Horária','type':'text','component':'HTMLEdit','width':'90','visible':true,'comp':'MakerEdit9','showIf':'true'}];\ndata_1036700 = [\n{'field1030653':'1128271','field1030654':'ALDO TARTARI','field1030655':'VICEPREFEITO','field1036687':'Governo','field1036688':'SECRETARIA MUNICIPAL DE GOVERNO','field1036690':'01/01/2025','field1036689':'','field1036691':'220,0',row:0},\n{'field1030653':'1128272','field1030654':'SHYDNEY JORGE ROSA','field1030655':'PREFEITO','field1036687':'Governo','field1036688':'SECRETARIA MUNICIPAL DE GOVERNO','field1036690':'01/01/2025','field1036689':'','field1036691':'220,0',row:1}\n];\n"

REMUNERACAO = "cols_1036704 = [{'name':'field1030643','title':'Matrícula','type':'text','component':'HTMLEdit','width':'100','visible':true,'comp':'MakerEdit1','showIf':'true'}, {'name':'field1030632','title':'Nome','type':'text','component':'HTMLEdit','width':'280','visible':true,'comp':'MakerEdit2','showIf':'true'}, {'name':'field1030634','title':'Vencimentos','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'100','visible':true,'comp':'MakerEdit4','showIf':'true'}, {'name':'field1030635','title':'Grat. Comissão','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'110','visible':true,'comp':'MakerEdit6','showIf':'true'}, {'name':'field1030636','title':'Grat. Função','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'110','visible':true,'comp':'MakerEdit7','showIf':'true'}, {'name':'field1030637','title':'Grat. Pessoal','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'110','visible':true,'comp':'MakerEdit8','showIf':'true'}, {'name':'field1030638','title':'Adicionais','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'90','visible':true,'comp':'MakerEdit9','showIf':'true'}, {'name':'field1030639','title':'Abono','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'60','visible':true,'comp':'MakerEdit11','showIf':'true'}, {'name':'field1030640','title':'13º','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'80','visible':true,'comp':'MakerEdit12','showIf':'true'}, {'name':'field1030641','title':'Ded. Legais','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'120','visible':true,'comp':'MakerEdit14','showIf':'true'}, {'name':'field1030642','title':'Líquido','type':'double','component':'HTMLEdit','formatCellValue':function (value) { if(isc.NumberUtil.format(value,'###,##0.00') === '') return value; else return isc.NumberUtil.format(value,'###,##0.00');},'format':'###,##0.00','width':'80','visible':true,'comp':'MakerEdit15','showIf':'true'}];\ndata_1036704 = [\n{'field1030643':'1128271','field1030632':'ALDO TARTARI','field1030634':20639.17,'field1030635':0.00,'field1030636':0.00,'field1030637':0.00,'field1030638':6879.72,'field1030639':0.00,'field1030640':0.00,'field1030641':7375.33,'field1030642':20143.56,row:0},\n{'field1030643':'1128272','field1030632':'SHYDNEY JORGE ROSA','field1030634':27518.90,'field1030635':0.00,'field1030636':0.00,'field1030637':0.00,'field1030638':0.00,'field1030639':0.00,'field1030640':0.00,'field1030641':7375.33,'field1030642':20143.57,row:1}\n];\n"

ENTRAR = ("$mainform().document._ruleReturn = [true, 'N', 'Versão 2.0.77.156 3 04/06/2026', "
          "'PREFEITURA MUNCIPAL DE PARAGOMINAS', 'iVBORw0K\\nGgoAAAA', 'F', 11, 2026, true, true, true, false, false];\n")
ERRO = ("parent.interactionError('ERRO!<br/>Exce&#231;&#227;o: org.postgresql.util.PSQLException: ERROR: syntax "
        "error at or near &quot;AND&quot;', null, null, null, 'Exceção Gerada:');")
OK = "try { $c('gremuneracao').setTotalRows(2); } catch(e) { handleException(e); }\n"
VAZIO = "try { $c('gremuneracao').setTotalRows(0); } catch(e) { handleException(e); }\n"


class SessaoFalsa:
    """Responde como o servidor do WebFolha: a regra guarda o mês pedido; navigate.do devolve a grade."""

    def __init__(self, meses_com_13=(), falha_em=()):
        self.meses_com_13, self.falha_em, self.pedidos, self.pedido = set(meses_com_13), set(falha_em), [], None

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        caminho = urllib.parse.urlsplit(url).path.rsplit("/", 1)[1]
        if caminho == "executeRule.do":
            if form["ruleName"] == wf.REGRA_ENTRAR:
                return 200, "text/javascript", ENTRAR.encode()
            assert form["P_3"] == "PREFEITO" and form["P_2"] == "" and form["P_4"] == ""
            mes = (int(form["P_1"]), int(form["P_0"]))
            if mes in self.falha_em:
                return 200, "text/javascript", ERRO.encode()
            self.pedido = mes
            return 200, "text/javascript", (OK if mes <= (2026, 11) else VAZIO).encode()
        if caminho == "navigate.do":
            gid = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["componentID"][0]
            texto = FUNCIONAL if gid == wf.GRADE_FUNCIONAL else REMUNERACAO
            if gid == wf.GRADE_REMUNERACAO and self.pedido in self.meses_com_13:
                texto = texto.replace("'field1030640':0.00", "'field1030640':20653.33")
            return 200, "text/javascript", texto.encode()
        return 200, "text/html", b"<html>d.c_1036704 = new HTMLGrid('TFO', 500000736, 1036704)</html>"


def roda(meses=2, **kw):
    s = SessaoFalsa(**kw)
    w = wf.WebFolha(wf.base_do_link(ORGAO["link"]), s, pausa_erro=0)
    w.abrir = lambda: None
    return wf.coletar(ORGAO, meses, w, hoje=date(2026, 12, 14)), s


class WebFolha(unittest.TestCase):
    def test_prefeito_e_vice_do_mes(self):
        (linhas, resumo), s = roda(meses=1)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted((x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas), [
            ("prefeito", "SHYDNEY JORGE ROSA", "PREFEITO", 27518.9, 20143.57),
            # vencimentos 20.639,17 + adicionais 6.879,72
            ("vice-prefeito", "ALDO TARTARI", "VICEPREFEITO", 27518.89, 20143.56)])
        # dezembro (depois do último mês publicado) nem foi pedido
        self.assertFalse(any(f and f.get("P_0") == "12" and f.get("P_1") == "2026" for _, f in s.pedidos))

    def test_13o_fica_fora_do_bruto(self):
        (linhas, _), _ = roda(meses=2, meses_com_13={(2026, 10)})
        out = next(x for x in linhas if x.competencia == "2026-10" and x.mandato == "prefeito")
        self.assertEqual((out.bruto, out.liquido, out.situacao), (27518.9, None, "13º pago no mês"))

    def test_falha_no_portal_para_com_o_que_tem(self):
        (linhas, resumo), _ = roda(meses=3, falha_em={(2026, 10)})
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertIn("falhou no portal em 10/2026", resumo["consulta"])

    def test_link_e_camara(self):
        with self.assertRaises(SemConsulta):
            wf.base_do_link("https://www.portalcr2.com.br/relacao-remuneracao/x")
        with self.assertRaises(SemConsulta):
            wf.coletar({**ORGAO, "orgao": "camara"}, 1, wf.WebFolha("http://x", SessaoFalsa()))
