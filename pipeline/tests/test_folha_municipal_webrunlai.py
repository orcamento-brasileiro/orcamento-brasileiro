"""Robô dos portais "?serv=" do RJ (Webrun, sistema LAI), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import webrunlai as w

LINK = "https://transparencia.exemplo.rj.gov.br/webrun/form.jsp?sys=LAI&action=openform&formID=464569513"
GUID = "{2D26C838-1230-445D-8DFC-60F4ACBE1E1E}"
OPENFORM = (
    "d.c_905595 = new HTMLGrid('LAI', 464569513, 905595, 10, 183, 1156, 370, 464569514);\n"
    "d.c_905545.onclick =  function() { return executeJSRule('LAI', 464569513, "
    "'PesquisarInicioClienteServidoresxbrutoxliquidoCompleto', [905543, 905544, 905565, 905560, '1', 905546, 905567, "
    f"'{GUID}', 905686, 998112, 1052171, 1060220], false, arguments);  }};\n"
    "d.c_905549.onclick =  function() { return executeJSRule('LAI', 464569513, "
    "'AbrirRelatorioPorTipoServidoresxbrutoxliquidoCompleto', [905543, 905544, 905565, 1043384, 905560, 905546, "
    f"905567, '{GUID}', 905686, 998112, 1052171, 1060220], false, arguments);  }};\n")
COLS = ("cols_905595 = [{'name':'field1','title':'Matr&iacute;cula'},{'name':'field2','title':'Nome'},"
        "{'name':'field3','title':'CPF'},{'name':'field4','title':'Cargo'},{'name':'field5','title':'Regime'},"
        "{'name':'field6','title':'Entidade'},{'name':'field7','title':'Valor Bruto'},"
        "{'name':'field8','title':'L&iacute;quido'},{'name':'field9','title':'Tipo'},{'name':'field10','title':'ANO'},"
        "{'name':'field11','title':'M&ecirc;s'}];\n")


def reg(mat, nome, cargo, bruto, liquido, ano, mes, tipo="1 - Normal", regime="Agente Politico",
        entidade="PREFEITURA MUNICIPAL DE EXEMPLO"):
    return (f"{{'field1':'{mat}','field2':'{nome}','field3':'***.077.197-**','field4':'{cargo}',"
            f"'field5':'{regime}','field6':'{entidade}','field7':{bruto:.2f},'field8':{liquido:.2f},'field9':'{tipo}',"
            f"'field10':'{ano}','field11':'{mes}',row:0}}")


class SessaoFalsa:
    """O portal: folha de 2026-10 e 2026-09; 2026-12 só tem o 13º; 2026-11 vazio; antes de 09 nada."""

    def __init__(self, folhas=None, cargos=None, por_pagina=100):
        self.pedidos = []
        self.final = None
        self.ultima = []
        self.pagina = 0
        self.por_pagina = por_pagina
        self.cargos = cargos or {"PREF": ["CHEFE DE GABINETE DO PREFEITO", "PREFEITO", "VICE-PREF.MUNICIPAL"],
                                 "": ["00 - TODOS OS TIPOS", "1 - Normal", "4 - D&#233;cimo Terceiro"]}
        self.folhas = folhas if folhas is not None else {
            ("2026", "10", "PREFEITO"): [reg(1, "ANA PREFEITA", "PREFEITO", 24500.00, 17954.88, 2026, 10),
                                         reg(1, "ANA PREFEITA", "PREFEITO", 24500.00, 20000.00, 2026, 10,
                                             tipo="4 - D&#233;cimo Terceiro")],
            ("2026", "10", "VICE-PREF.MUNICIPAL"): [reg(2, "BETO VICE", "VICE-PREF.MUNICIPAL", 20000.00,
                                                        14692.38, 2026, 10)],
            ("2026", "09", "PREFEITO"): [reg(1, "ANA PREFEITA", "PREFEITO", 24500.00, 17954.88, 2026, 9)],
            ("2026", "12", "PREFEITO"): [reg(1, "ANA PREFEITA", "PREFEITO", 24500.00, 20000.00, 2026, 12,
                                             tipo="4 - D&#233;cimo Terceiro")],
        }
        # totais da folha normal do mês inteiro (cargo '')
        self.totais = {("2026", "10"): 900, ("2026", "09"): 880}

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if "form.jsp" in url:
            self.final = url.replace("/webrun/", "/ver20230623/")
            return 200, "<html></html>"
        if "openform.do" in url:
            assert "/ver20230623/" in url
            return 200, OPENFORM
        if "search.do" in url:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)
            lista = self.cargos.get(q["q"][0], [])
            return 200, "<r><d v=\"\"></d>" + "".join(f'<d v="{c}">{c}</d>' for c in lista) + "</r>"
        if "executeRule.do" in url:
            assert form["ruleName"] == "Atualizar GRID Captcha Correto - ServidoresxBrutoxLiquido(Completo)"
            assert form["P_7"] == GUID and form["P_11"] == w.LISTAGEM
            ano, mes, cargo = form["P_0"], form["P_1"].zfill(2), form["P_2"]
            if cargo:
                self.ultima = self.folhas.get((ano, mes, cargo), [])
                n = len(self.ultima)
            else:
                self.ultima = []
                n = self.totais.get((ano, mes), 0) if form["P_8"] == "1 - Normal" else 999
            self.pagina = 0
            return 200, f"try {{ $c('TMAKERGRID1').setTotalRows({n}); }} catch(e) {{}}"
        if "navigate.do" in url:
            self.pagina = 0 if "param=first" in url else self.pagina + 1
            fatia = self.ultima[self.pagina * self.por_pagina:(self.pagina + 1) * self.por_pagina]
            return 200, COLS + "data_905595 = [\r\n" + ",\r\n".join(fatia) + "\n];\n"
        raise AssertionError(url)


ORGAO = {"uf": "RJ", "municipio": "Exemplo", "orgao": "prefeitura", "ibge": "3301702", "link": LINK}


class TestWebrunLai(unittest.TestCase):
    def coletar(self, s, orgao=ORGAO, meses=12):
        return w.coletar(orgao, meses, w.Portal(orgao["link"], s), hoje=date(2026, 12, 5))

    def test_prefeito_e_vice_so_folha_normal(self):
        s = SessaoFalsa()
        linhas, resumo = self.coletar(s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "ANA PREFEITA", 24500.0, 17954.88),
                          ("2026-10", "vice-prefeito", "BETO VICE", 20000.0, 14692.38),
                          ("2026-09", "prefeito", "ANA PREFEITA", 24500.0, 17954.88)])
        # dezembro só com 13º e novembro vazio não contam como meses publicados
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(linhas[0].situacao, "Agente Politico")
        # só os cargos de mandato foram pedidos (nunca o chefe de gabinete)
        pedidos = {f["P_2"] for u, f in s.pedidos if f and f.get("P_2")}
        self.assertEqual(pedidos, {"PREFEITO", "VICE-PREF.MUNICIPAL"})
        # o CPF da grade nunca entra
        self.assertNotIn("077", repr([vars(x) for x in linhas]))

    def test_ler_grade_numeros_sem_aspas_e_sem_cpf(self):
        g = COLS + "data_905595 = [\r\n" + reg(7, "FULANO", "VEREADOR", 18125.00, 13333.01, 2026, 11) + "\n];\n"
        ln = w.ler_grade(g, "905595")[0]
        self.assertEqual((ln["Nome"], ln["Valor Bruto"], ln["Líquido"], ln["Mês"]),
                         ("FULANO", "18125.00", "13333.01", "11"))
        self.assertFalse(any(k.upper().startswith("CPF") for k in ln))

    def test_mandato_abreviado(self):
        self.assertEqual(w.mandato_cargo("VICE-PREF.MUNICIPAL"), "vice-prefeito")
        self.assertEqual(w.mandato_cargo("PREFEITO"), "prefeito")
        self.assertIsNone(w.mandato_cargo("CHEFE DE GABINETE DO PREFEITO"))

    def test_camara_vereadores_paginados_e_mesa_pelo_regime(self):
        cam = "CAMARA MUNICIPAL DE EXEMPLO"
        vereadores = [reg(i, f"VEREADOR {i:02d}", "Vereador", 13500.00, 9979.88, 2026, 10, regime="Vereador",
                          entidade=cam) for i in range(25)]
        folhas = {("2026", "10", "Vereador"): vereadores,
                  ("2026", "10", "PRESIDENTE"): [reg(99, "PRESIDENTE DA CASA", "PRESIDENTE", 16000.00, 11000.00,
                                                     2026, 10, regime="Agente Político", entidade=cam),
                                                 reg(98, "SERVIDOR", "PRESIDENTE", 9000.00, 7000.00, 2026, 10,
                                                     regime="Comissionado", entidade=cam)]}
        cargos = {"VEREAD": ["ASSESSOR DE VEREADOR", "Vereador"], "EDIL": [],
                  "PRESIDENTE": ["PRESIDENTE", "PRESIDENTE DA COMISSAO DE LICITACAO"], "": ["1 - Normal"]}
        s = SessaoFalsa(folhas, cargos, por_pagina=9)
        s.totais = {("2026", "10"): 300}
        linhas, resumo = self.coletar(s, {**ORGAO, "orgao": "camara"}, meses=1)
        self.assertEqual(len(linhas), 26)
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertIn("PRESIDENTE DA CASA", {x.nome for x in linhas})
        self.assertNotIn("SERVIDOR", {x.nome for x in linhas})
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertNotIn("ASSESSOR DE VEREADOR", {f["P_2"] for u, f in s.pedidos if f and "P_2" in f})

    def test_sem_mes_publicado(self):
        s = SessaoFalsa(folhas={})
        s.totais = {}
        with self.assertRaises(SemConsulta):
            self.coletar(s)

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            w.ler_link("https://transparencia.exemplo.rj.gov.br/?serv=94")


if __name__ == "__main__":
    unittest.main()
