"""Robô do NS e-Folha (uniGUI) da Prefeitura de Pilar/AL, sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_nsefolha
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import nsefolha as ns

HOJE = date(2026, 12, 7)
PREF = {"uf": "AL", "municipio": "Pilar", "orgao": "prefeitura", "ibge": "2706901", "link": "http://10.0.0.1:8083/"}


def label(o, texto, x, y, aba=None, clique=False):
    s = (f'{o}=new Ext.form.Label({{id:"{o}_id",text:"{texto}",style:"font-size:13px",x:{x},y:{y}}});{o}.nm="{o}";'
         f'_cdo_("Lbl{o}",{o},null,FormMain);')
    if aba:
        s += f'{o}.Id1="O55_id";{o}.Id2="{aba}_id";'
    if clique:
        s += f'F{o}=(function(P0){{return Ext.xR("this="+P0.nm,{o},"click");}});{o}.on("click",F{o});'
    return s


def combo(o, store, y, aba):
    return (f'{o}=new Ext.form.field.ComboBox({{id:"{o}_id",queryMode:"local",value:"",editable:false,store:{store},'
            f'name:"{o}",displayField:"val",valueField:"val",width:343,height:23,x:88,y:{y}}});{o}.nm="{o}";'
            f'_cdo_("combo{o}",{o},null,FormMain);{o}.Id2="{aba}_id";')


def botao(o, texto, aba):
    return (f'{o}=new Ext.button.Button({{id:"{o}_id",text:"{texto}",width:75,height:25,x:456,y:293}});{o}.nm="{o}";'
            f'{o}.Id2="{aba}_id";G{o}=(function(P0){{return Ext.xR("this="+P0.nm,{o},"click");}});{o}.on("click",G{o});')


# Outra tela com um "Mês/Ano" e um "Consultar" (como a de contracheque) não pode confundir o robô.
PAGINA = ("<script>Ext.onReady(function(){UniSessionId:\"0_SESSAOFALSA\";"
          + label("O10", "Folha Servidor", 2, 30) + label("O11", "Folha Servidor", 2, 155, clique=True)
          + label("O20", "Mês/Ano:", 22, 50, aba="O200") + combo("O21", "O22", 47, "O200") + botao("O23", "Consultar", "O200")
          + label("O30", "Órgãos:", 22, 58, aba="O300") + combo("O31", "O32", 55, "O300")
          + label("O33", "Cargo:", 22, 179, aba="O300") + combo("O34", "O35", 175, "O300")
          + label("O36", "Centro C.:", 22, 149, aba="O300") + combo("O37", "O38", 145, "O300")
          + label("O39", "Mês/Ano:", 22, 209, aba="O300") + combo("O3A", "O3B", 205, "O300")
          + botao("O3C", "Consultar", "O300")
          + "});</script>")


def adds(store, vals):
    return f"{store}.removeAll(false);" + "".join(f'{store}.add({{id:"{i}",val:"{v}"}});' for i, v in enumerate(vals))


COLUNAS = "".join(
    f'O6{i}=new Ext.grid.column.Column({{ogrid:O488,dataIndex:"{i}",renderer:_rndcll_,rdonly:true,text:"{t}",'
    f'menuDisabled:true,width:100}});O6{i}.nm="O6{i}";'
    for i, t in enumerate(["Matricula", "Servidor", "Cargo", "Admissão", "Desconto", "Valor Bruto", "Valor Líquido",
                           "Centro de Custo", "Vínculo"]))
PESSOAS = {("07/2026", "PREFEITO(A)"): ("ANA PREFEITA", 25000, 18316.9, "COMISSAO"),
           ("07/2026", "VICE-PREFEITO"): ("BETO VICE", 23000, 16866.9, "COMISSAO"),
           ("06/2026", "PREFEITO(A)"): ("ANA PREFEITA", 25000, 18000.0, "COMISSAO")}


class SessaoFalsa:
    def __init__(self, orgaos=("PREFEITURA MUNICIPAL DE FELIZ DESERTO", "PREFEITURA MUNICIPAL DO PILAR"),
                 cargos=("Todos", "PREFEITO", "PREFEITO(A)", "SECRETARIO DO PREFEITO", "VICE-PREFEITO")):
        self.orgaos, self.cargos = orgaos, cargos
        self.eventos, self.campos, self.carregou, self.pendente = [], {}, True, None

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        u = urllib.parse.urlsplit(url)
        if u.path == "/":
            return 200, "text/html", PAGINA.encode()
        if form is None:   # GET da tabela
            q = dict(urllib.parse.parse_qsl(u.query))
            assert q["Obj"] == "O48C" and q["Evt"] == "data" and cabecalhos["UniSessionId"] == "0_SESSAOFALSA"
            self.carregou = False
            p = self.pendente
            rows = [] if not p else [{"id": 0, "0": 1, "1": p[0], "2": self.campos["O34"], "3": "01/01/2025", "4": 1.0,
                                      "5": p[1], "6": p[2], "7": "GABINETE", "8": p[3], "_r": 0}]
            return 200, "application/json", json.dumps({"success": True, "results": len(rows), "rows": rows}).encode()
        assert form["_S_ID"] == "0_SESSAOFALSA"
        self.eventos.append((form["Obj"], form["Evt"]))
        for parte in (form.get("_fp_") or "").split("&")[1:]:
            nome, valor = parte.split("=", 1)
            self.campos[nome] = urllib.parse.unquote(valor).split("\x02")[-1]
        obj, evt = form["Obj"], form["Evt"]
        if (obj, evt) == ("O11", "click"):
            r = adds("O32", ["Selecione o órgão...", *self.orgaos]) + adds("O35", ["Todos"])
        elif (obj, evt) == ("O31", "collapse"):
            assert self.campos["O31"] == "PREFEITURA MUNICIPAL DO PILAR"
            r = adds("O3B", ["Referência...", "05/2026", "06/2026", "07/2026", "08/2026"]) + adds("O35", self.cargos)
        elif (obj, evt) == ("O3C", "click"):
            chave = (self.campos["O3A"], self.campos["O34"])
            self.pendente = PESSOAS.get(chave)
            assert self.carregou, "a consulta anterior não mandou o evento load"
            r = COLUNAS + "O48C.loadPage(1,{params:{start:0,limit:25,options:1}});"
            if not self.pendente:
                r += 'Ext.Msg.show({title:"NS e-Folha",msg:"Não existem dados para a folha do servidor!!"});'
        elif (obj, evt) == ("O48C", "load"):
            self.carregou, r = True, "_cgds_(O488,true);"
        else:
            raise AssertionError(f"evento inesperado {obj} {evt}")
        return 200, "text/javascript", r.encode()


class TestNsEFolha(unittest.TestCase):
    def test_acha_os_campos_pelo_rotulo(self):
        f = ns.formulario(ns.componentes(PAGINA))
        self.assertEqual(f, {"menu": "O11", "orgao": "O31", "cargo": "O34", "referencia": "O3A", "consultar": "O3C"})

    def test_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = ns.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas], [
            ("2026-07", "prefeito", "ANA PREFEITA", 25000.0, 18316.9, "COMISSAO"),
            ("2026-07", "vice-prefeito", "BETO VICE", 23000.0, 16866.9, "COMISSAO"),
            ("2026-06", "prefeito", "ANA PREFEITA", 25000.0, 18000.0, "COMISSAO")])
        # 08/2026 está publicado, mas sem prefeito nem vice; o cargo "SECRETARIO DO PREFEITO" nunca é consultado
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-08", 4))
        self.assertEqual(resumo["cargos"], "PREFEITO(A); VICE-PREFEITO")
        consultas = [e for e in s.eventos if e == ("O3C", "click")]
        self.assertEqual(len(consultas), 4 * 3)
        self.assertEqual(s.eventos.count(("O48C", "load")), 12)

    def test_orgao_fora_da_lista(self):
        with self.assertRaisesRegex(SemConsulta, "não tem prefeitura de Pilar"):
            ns.coletar(PREF, 12, SessaoFalsa(orgaos=("PREFEITURA MUNICIPAL DE FELIZ DESERTO",)), hoje=HOJE)

    def test_sem_cargo_de_mandato(self):
        with self.assertRaisesRegex(SemConsulta, "não tem cargo de mandato"):
            ns.coletar(PREF, 12, SessaoFalsa(cargos=("Todos", "PROFESSOR")), hoje=HOJE)

    def test_formulario_mudou(self):
        with self.assertRaisesRegex(SemConsulta, "Folha Servidor"):
            ns.formulario(ns.componentes(PAGINA.replace('O11.on("click"', 'O11.on("dblclick"')))


if __name__ == "__main__":
    unittest.main()
