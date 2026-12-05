"""Robô da Sudoeste Informática sem rede: respostas falsas do Webrun (openform.do, executeRule.do, navigate.do)."""

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sudoeste

BASE = sudoeste.BASE
PARAMS = "1089295, 1089495, 1089498, 1089290, 1089270, 1089494, 1089296, 1089297, 1089496, 1089497, 1089499, 1089500, null"
CAMPOS = "1143590, 1089284, 1089270, 1089290, 1089494, 1143582, 1089268"
OPENFORM = f"""
d.c_1089270 = new HTMLLookup('PTP', 464568161, 1089270, 8, 17, 58, 21, 'Ano', '', '');
d.c_1089270.onchange =  function() {{ return executeRule('PTP', 464568161, 'Portal Remuneração Servidores - Consultar Servidores', [{PARAMS}], [{CAMPOS}], arguments);  }};
d.c_1089290 = new HTMLLookup('PTP', 464568161, 1089290, 94, 17, 83, 21, 'Mês', '', '');
d.c_1089290.onchange =  function() {{ return executeRule('PTP', 464568161, 'Portal Remuneração Servidores - Consultar Servidores', [{PARAMS}], [{CAMPOS}], arguments);  }};
d.c_1089268 = new HTMLGrid('PTP', 464568161, 1089268, 0, 8, 939, 465, 464568162);
"""

COLS = ("cols_1089268 = [{'name':'field1','title':'Matrícula','type':'text'}, {'name':'field2','title':'Nome',"
        "'type':'text'}, {'name':'field5','title':'Descrição do Cargo','type':'text'}, {'name':'field6',"
        "'title':'Vínculo','type':'text'}, {'name':'field9','title':'Total de Proventos','type':'text'}, "
        "{'name':'field10','title':'Total de Descontos','type':'text'}, {'name':'field11','title':'Líquido',"
        "'type':'text'}, {'name':'field14','title':'Ano','type':'text'}, {'name':'field15','title':'Mês',"
        "'type':'text'}];")
MESES = sudoeste.MESES


def linha(nome, cargo, vinculo, proventos, liquido, ano, mes):
    return (f"{{'field1':'123','field2':'{nome}','field5':'{cargo}','field6':'{vinculo}','field9':'{proventos}',"
            f"'field10':'1,00','field11':'{liquido}','field14':'{ano}','field15':'{MESES[mes - 1]}',row:0}},")


def navigate(ano, mes):
    linhas = [linha("ANA PREFEITA", "PREFEITO", "Agente Político", "20.000,00", "15.575,71", ano, mes),
              linha("BETO VICE", "VICE-PREFEITO", "Agente Político", "10.000,00", "7.442,38", ano, mes),
              linha("CARLA D\\'AVILA", "SECRETARIO MUNICIPAL DE SAUDE", "Agente Político", "9.000,00", "7.000,00",
                    ano, mes),
              linha("DANI GARI", "GARI", "Cargo Efetivo", "1.518,00", "1.400,00", ano, mes)]
    return COLS + "\nd.c_1089268.setGridPageIni(0);\ndata_1089268 = [\n" + "\n".join(linhas) + "\n];"


class SessaoFalsa:
    """Guanambi: folha publicada de 10/2026 para trás, sem 08/2026. A grade fica na sessão, como no Webrun."""

    def __init__(self, ultimo=(2026, 10), vazios=((2026, 8),), sem_base=False, paginas=None):
        self.ultimo, self.vazios, self.sem_base, self.paginas = ultimo, set(vazios), sem_base, paginas or {}
        self.pedidos, self.mes = [], None

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url in self.paginas:
            return 200, self.paginas[url]
        if url.startswith(BASE + "form.jsp"):
            return 200, "<html></html>"
        if url.startswith(BASE + "openform.do"):
            return 200, OPENFORM
        if url == BASE + "executeRule.do":
            f = dict(form)
            if f["ruleName"] == sudoeste.REGRA_ENTRAR:
                assert f["P_11"] == "142", f
                return 200, "try { $mainform().ebfFormChangeComponentValue('x','Ano',2026); } catch(e) {}"
            if self.sem_base:
                return 500, "parent.interactionError('null (No such file or directory)', ... ebfOpenWFREConnection"
            ano, mes = int(f["P_4"]), int(f["P_3"])
            assert f["F_2_1089270"] == str(ano) and f["F_3_1089290"] == str(mes), f
            assert f["P_0"] == "" and f["F_4_1089494"] == "", f
            self.mes = (ano, mes)
            n = 0 if (ano, mes) > self.ultimo or (ano, mes) in self.vazios else 4
            return 200, f"<script>try {{ $c('RemuneracaoServidor').setTotalRows({n}); }} catch(e) {{}}</script>"
        if url.startswith(BASE + "navigate.do"):
            assert "componentID=1089268" in url and "param=first" in url, url
            return 200, navigate(*self.mes)
        return 404, ""


GUANAMBI = {"uf": "BA", "municipio": "Guanambi", "orgao": "prefeitura", "ibge": "2911709",
            "empresa": "outra:sudoesteinformatica.com.br", "site": "https://www.guanambi.ba.gov.br/",
            "link": BASE + "form.jsp?sys=PTP&action=openform&formID=464568161&dataConnection=PM_Guanambi&numerotc=142"}


class Hoje(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


@mock.patch.object(sudoeste, "date", Hoje)
class TestSudoeste(unittest.TestCase):
    def test_coleta_prefeito_e_vice_dos_ultimos_meses(self):
        s = SessaoFalsa()
        linhas, resumo = sudoeste.coletar(GUANAMBI, 4, sudoeste.Portal(s))
        self.assertEqual(resumo["consulta"], "PM_Guanambi numerotc=142")
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)   # 10, 9 e 7/2026; 8/2026 veio vazio
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual({(x.competencia, x.mandato) for x in linhas},
                         {(c, m) for c in ("2026-10", "2026-09", "2026-07") for m in ("prefeito", "vice-prefeito")})
        ana = next(x for x in linhas if x.nome == "ANA PREFEITA" and x.competencia == "2026-10")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         (20000.0, 15575.71, "Agente Político", "sudoeste"))
        self.assertEqual(ana.ibge, 2911709)
        self.assertIn("dataConnection=PM_Guanambi", ana.fonte)
        self.assertIn("numerotc=142", ana.fonte)
        # de 12/2026 para trás até achar folha; a grade só é pedida nos meses com linhas
        consultas = [dict(f)["P_3"] + "/" + dict(f)["P_4"] for u, f in s.pedidos
                     if f and dict(f)["ruleName"] != sudoeste.REGRA_ENTRAR]
        self.assertEqual(consultas, ["12/2026", "11/2026", "10/2026", "9/2026", "8/2026", "7/2026"])
        self.assertEqual(sum(u.startswith(BASE + "navigate.do") for u, _ in s.pedidos), 3)

    def test_conexao_do_site_quando_o_link_e_a_pagina_inicial(self):
        site = "https://www.anguera.ba.gov.br/"
        pagina = ('<a href="https://portaldatransparencia.sudoesteinformatica.com.br/webrun5/form.jsp?sys=PTP&amp;'
                  'action=openform&amp;formID=20&amp;dataConnection=PM_Guanambi&amp;numerotc=142">Portal</a>')
        orgao = GUANAMBI | {"link": "https://portaldatransparencia.sudoesteinformatica.com.br/", "site": site}
        s = SessaoFalsa(paginas={site: pagina})
        linhas, resumo = sudoeste.coletar(orgao, 1, sudoeste.Portal(s))
        self.assertEqual(resumo["consulta"], "PM_Guanambi numerotc=142")
        self.assertEqual(len(linhas), 2)

    def test_orgao_sem_base_de_pessoal_e_sem_consulta(self):
        with self.assertRaises(SemConsulta) as e:
            sudoeste.coletar(GUANAMBI, 3, sudoeste.Portal(SessaoFalsa(sem_base=True)))
        self.assertIn("outro portal", str(e.exception))

    def test_sem_folha_em_15_meses_e_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            sudoeste.coletar(GUANAMBI, 3, sudoeste.Portal(SessaoFalsa(ultimo=(2020, 1))))

    def test_link_fpg_sem_ptp_no_site(self):
        orgao = GUANAMBI | {"link": "https://fpg-pmbotupora.sudoesteinformatica.com.br/webrun/form.jsp?sys=FPG&"
                                    "dataConnection=PM_Botupora&action=openform&formID=464568161",
                            "site": "https://botupora.ba.gov.br/"}
        with self.assertRaises(SemConsulta) as e:
            sudoeste.coletar(orgao, 3, sudoeste.Portal(SessaoFalsa()))
        self.assertIn("FPG", str(e.exception))


class TestPartes(unittest.TestCase):
    def test_formulario_e_corpo_da_consulta(self):
        f = sudoeste.formulario(OPENFORM)
        self.assertEqual((f["ano"], f["mes"], f["grade"]), ("1089270", "1089290", "1089268"))
        self.assertEqual(f["regra"], "Portal Remuneração Servidores - Consultar Servidores")
        corpo = sudoeste.corpo_consulta(f, 2026, 7)
        d = dict(corpo)
        self.assertEqual((d["P_3"], d["P_4"], d["P_12"]), ("7", "2026", ""))
        self.assertEqual((d["F_2_1089270"], d["F_3_1089290"]), ("2026", "7"))
        # o nome da regra vai em ISO-8859-1, como o portal manda
        self.assertIn("Remunera%E7%E3o", urllib.parse.urlencode(corpo, encoding="latin1"))

    def test_grade_le_aspas_escapadas_e_titulos(self):
        g = sudoeste.grade(navigate(2026, 7))
        self.assertEqual(len(g), 4)
        self.assertEqual(g[2]["Nome"], "CARLA D'AVILA")
        self.assertEqual(g[0]["Total de Proventos"], "20.000,00")
        self.assertEqual(g[0]["Mês"], "Julho")

    def test_numeros(self):
        self.assertEqual(sudoeste._num("12.345,67"), 12345.67)
        self.assertEqual(sudoeste._num("0,00"), 0.0)
        self.assertIsNone(sudoeste._num(""))

    def test_conexao_do_link(self):
        self.assertEqual(sudoeste.conexao_do_link(GUANAMBI["link"]), ("PM_Guanambi", "142"))
        self.assertIsNone(sudoeste.conexao_do_link("https://portaldatransparencia.sudoesteinformatica.com.br/"))


if __name__ == "__main__":
    unittest.main()
