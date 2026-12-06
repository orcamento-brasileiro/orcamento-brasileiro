"""Robô da Datta System (TO) e da ControlCid (Brasilândia do Tocantins), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_datta
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import controlcid as cc
from orcamento_pipeline.folha_municipal.robos import datta

HOJE = date(2026, 12, 6)
PREF = {"uf": "TO", "municipio": "Lagoa do Tocantins", "orgao": "prefeitura", "ibge": "1711951",
        "link": "https://transparencia.lagoadotocantins.to.gov.br/transparencia/servidor/folhaMensal"}
CAM = {**PREF, "orgao": "camara", "link": "https://transparencia.lagoadotocantins.to.leg.br/transparencia/servidor/folhaMensal"}

PAGINA = """<form id="frmServidor"><select class="selectpicker" id="entidade" name="entidade">
<option value="1">PREFEITURA MUNICIPAL DE LAGOA DO TOCANTINS</option>
<option value="2">C&Acirc;MARA MUNICIPAL DE LAGOA DO TOCANTINS</option></select></form>"""


def tabela(*linhas):
    trs = "".join(
        f"""<tr onclick="servidorDetalhe('{i}', '2026', '1');"><td>{i}</td><td>{nome}</td><td>GABINETE</td>
        <td>{cargo}</td><td>01/01/2025</td><td>AGENTE POLITICO</td><td>-</td><td>200</td><td>{bruto}</td>
        <td>1,00</td><td>{liq}</td><td>Visualizar</td></tr>""" for i, (nome, cargo, bruto, liq) in enumerate(linhas))
    return f'<table id="tableServidores"><thead><tr><th>Mat</th></tr></thead><tbody>{trs}</tbody></table>'


class SessaoDatta:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        return PAGINA

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        funcao = url.rsplit("/", 1)[1]
        d = json.loads(form["dados"])
        self.pedidos.append((funcao, d))
        if funcao == "getExercicio":
            r = [{"exercicio": "2026"}, {"exercicio": "2025"}]
        elif funcao == "getCompetencia":
            r = [{"fcp_mes": "10", "competencia": "Outubro"}, {"fcp_mes": "9", "competencia": "Setembro"}] \
                if d["exercicio"] == "2026" else []
        elif funcao == "getCargo":
            r = [{"car_codigo": "C-1", "car_nome": "PREFEITO"}, {"car_codigo": "C-2", "car_nome": "VICE-PREFEITO"},
                 {"car_codigo": "C-3", "car_nome": "CHEFE DE GABINETE DO PREFEITO"},
                 {"car_codigo": "C-4", "car_nome": "VEREADOR"}]
        else:
            r = {"C-1": tabela(("ANA PREFEITA", "PREFEITO", "13.632,21", "10.075,73")),
                 "C-2": tabela(("BETO VICE", "VICE-PREFEITO", "6.816,10", "5.300,00")),
                 "C-4": tabela(("CAIO VEREADOR", "VEREADOR", "4.171,74", "3.782,55"))}[d["car_codigo"]]
            return 200, "text/html", r.encode()
        return 200, "text/html", json.dumps(r).encode()


class TestDatta(unittest.TestCase):
    def test_prefeitura_so_cargos_de_mandato(self):
        s = SessaoDatta()
        linhas, resumo = datta.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas[:2]],
                         [("2026-10", "prefeito", "ANA PREFEITA", 13632.21, 10075.73),
                          ("2026-10", "vice-prefeito", "BETO VICE", 6816.10, 5300.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        servidores = [d for f, d in s.pedidos if f == "getServidores"]
        self.assertEqual({d["car_codigo"] for d in servidores}, {"C-1", "C-2"})
        self.assertTrue(all(d["entidade"] == "1" for _, d in s.pedidos))

    def test_camara_escolhe_a_entidade_da_camara(self):
        s = SessaoDatta()
        linhas, _ = datta.coletar(CAM, 1, s, hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome, x.bruto) for x in linhas], [("vereador", "CAIO VEREADOR", 4171.74)])
        self.assertTrue(all(d["entidade"] == "2" for _, d in s.pedidos))

    def test_sem_entidade_do_orgao(self):
        with self.assertRaisesRegex(SemConsulta, "não tem a Câmara"):
            datta.escolher_entidade([("1", "PREFEITURA MUNICIPAL DE X")], "camara")


CC_PAGINA = """<select id="id_orgao" name="orgao"><option value="">---------</option>
<option value="3">PREFEITURA MUNICIPAL DE BRASILANDIA DO TOCANTINS</option>
<option value="10">FUNDO MUNICIPAL DE SAUDE BRASILANDIA</option></select>
<select id="id_cargo" name="cargo"><option value="">---------</option><option value="7981">CHEFE DE GABINETE DO PREFEITO</option>
<option value="2015">PREFEITO</option><option value="195">VICE PREFEITO</option></select>"""


def cc_tabela(ano, mes, nome, cargo, bruto, liq):
    return f"""<table id="tabela_gasto_pessoal"><thead><tr><th>Matricula</th></tr></thead><tbody>
    <tr><th scope="row">727</th><td>{nome}</td><td>01/01/2025</td><td>{ano}</td><td>{mes}</td><td> {cargo}</td>
    <td>GABINETE</td><td>{cargo}</td><td>{bruto}</td><td>1,00</td><td>{liq}</td><th><a href="#">+</a></th></tr>
    <tr><th colspan="8">Total Geral</th><th colspan="3">{bruto}</th></tr></tbody></table>"""


class SessaoCC:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if not q:
            return CC_PAGINA
        self.pedidos.append(q)
        if (q["ano"], q["mes"]) not in {("2026", "11"), ("2026", "10")}:
            return CC_PAGINA + '<table id="tabela_gasto_pessoal"><tbody></tbody></table>'
        nome, cargo, bruto = {"2015": ("LUIZ PREFEITO", "PREFEITO", "12648,30"),
                              "195": ("LOUZ VICE", "VICE PREFEITO", "6324,15")}[q["cargo"]]
        return CC_PAGINA + cc_tabela(q["ano"], q["mes"], nome, cargo, bruto, "9362,40")


class TestControlCid(unittest.TestCase):
    ORG = {"uf": "TO", "municipio": "Brasilândia do Tocantins", "orgao": "prefeitura", "ibge": "1703602",
           "link": "https://www.controlcid.com.br/folhaweb/despesa-pessoal/37420718000147"}

    def test_prefeitura(self):
        s = SessaoCC()
        linhas, resumo = cc.coletar(self.ORG, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas[:2]],
                         [("2026-11", "prefeito", "LUIZ PREFEITO", 12648.3, 9362.4),
                          ("2026-11", "vice-prefeito", "LOUZ VICE", 6324.15, 9362.4)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual({q["cargo"] for q in s.pedidos}, {"2015", "195"})
        self.assertTrue(all(q["orgao"] == "3" for q in s.pedidos))

    def test_link_de_outro_sistema(self):
        with self.assertRaises(SemConsulta):
            cc.coletar({**self.ORG, "link": "https://transparencia.exemplo.to.gov.br/"}, 12, SessaoCC())


if __name__ == "__main__":
    unittest.main()
