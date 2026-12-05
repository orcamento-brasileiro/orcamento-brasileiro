"""Testes do robô da Siganet, sem rede: uma sessão falsa que guarda o filtro do formulário e responde o listar.

    uv run -q python -m unittest tests.test_folha_municipal_siganet
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import siganet as sg

HOJE = date(2026, 12, 5)
PREF = {"ibge": "2100873", "uf": "MA", "municipio": "Araguanã", "orgao": "prefeitura",
        "link": "http://transparencia.araguana.ma.gov.br/acessoInformacao/folha/folha"}
CAM = dict(PREF, orgao="camara", link="http://transparencia.cmaraguana.ma.gov.br/acessoInformacao/folha/folha")

PAGINA = """<form id="formFolhaFiltros" action="x" method="POST">
<select name="cboTipoFolha" id="cboTipoFolha" class="form-control"><option value="">Todos</option>
<option value="11" >Abono</option><option value="5" >Fechamento 13º</option>
<option value="1" >Folha Mensal (Normal)</option></select>
<select name="cboAno" id="cboAno"><option value="2026" selected>2026</option><option value="2025" >2025</option>
</select><select name="cboMes" id="cboMes"><option value="">Todos</option><option value="1" >Janeiro</option></select>
</form><script>$('#dtFolhaTce').dataTable({"sAjaxSource": 'x/acessoInformacao/folha/folha/listarFolhaTcePta'});</script>"""


def reg(comp, nome, cargo, bruto, liquido, folha="Folha Mensal (Normal)"):
    return {"COMPETENCIA": comp, "REFERENCIA_ABREVIADA": "x", "MATRICULA_CPF": "123.456.789-00", "NOME": nome,
            "CARGO": cargo, "TIPO_FOLHA": folha, "LOTACAO": "GABINETE DO PREFEITO", "SALARIO_BRUTO": bruto,
            "SALARIO_LIQUIDO": liquido, "TPS_ID": "415"}


class Cookies:
    def __init__(self, sessao):
        self.sessao = sessao

    def clear(self):
        self.sessao.filtro = None


class SessaoFalsa(sg.Sessao):
    """Guarda o filtro do POST (como o ci_session do portal) e responde o listar com as linhas que batem."""

    def __init__(self, linhas, pagina=PAGINA, ultimo=None):
        super().__init__(pausa=0)
        self.linhas, self.pagina, self.ultimo = linhas, pagina, ultimo
        self.filtro, self.pedidos, self.cookies = None, [], Cookies(self)

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        if url.endswith("/listarFolhaTcePta"):
            f = self.filtro
            if f is None:  # sem sessão: o último mês publicado, sem filtro
                dados = self.ultimo or []
            else:
                dados = [r for r in self.linhas if r["COMPETENCIA"].startswith(f["cboAno"])
                         and f["txtCargoFuncao"].upper() in r["CARGO"].upper()
                         and (not f["cboTipoFolha"] or r["TIPO_FOLHA"] == "Folha Mensal (Normal)")]
            return 200, "application/json", json.dumps({"draw": "1", "data": dados}).encode()
        if form is not None:
            self.filtro = form
        return 200, "text/html", self.pagina.encode()


def robo(linhas, **kw):
    s = SessaoFalsa(linhas, **kw)
    return sg.Siganet(PREF["link"], s), s


class TestSiganet(unittest.TestCase):
    def test_filtros_da_pagina(self):
        self.assertEqual(sg.ler_filtros(PAGINA), ("1", [2026, 2025]))
        with self.assertRaises(SemConsulta):
            sg.ler_filtros("<html>Página não encontrada</html>")

    def test_pagina_da_folha(self):
        self.assertEqual(sg.pagina_da_folha("http://transparencia.brejo.ma.gov.br/acessoInformacao/folha/folha"),
                         "http://transparencia.brejo.ma.gov.br/acessoInformacao/folha/folha")
        self.assertEqual(sg.pagina_da_folha("https://transparencia.brejo.ma.gov.br/"),
                         "https://transparencia.brejo.ma.gov.br/acessoInformacao/folha/folha")

    def test_lista_sem_cpf(self):
        linhas = sg.ler_lista(json.dumps({"data": [reg("202610", "A", "PREFEITO", "1.00", "0.50")]}).encode())
        self.assertEqual(linhas, [{"ano": 2026, "mes": 10, "folha": "Folha Mensal (Normal)", "nome": "A",
                                   "cargo": "PREFEITO", "bruto": "1.00", "liquido": "0.50"}])
        self.assertNotIn("123.456", json.dumps(linhas))

    def test_prefeitura(self):
        linhas = [reg("202610", "FLAVIO", "PREFEITO", "32420.00", "23749.02"),
                  reg("202610", "ROSINALDO", "VICE - PREFEITO", "16210.00", "11944.63"),
                  reg("202610", "FLAVIO", "PREFEITO", "32420.00", "23749.02", folha="Fechamento 13º"),
                  reg("202610", "AMAURY", "SECRETÁRIO DO PREFEITO", "2200.00", "2200.00"),
                  reg("202609", "FLAVIO", "PREFEITO", "32420.00", "23749.02"),
                  reg("202511", "FLAVIO", "PREFEITO", "30360.00", "22281.94")]
        r, s = robo(linhas)
        out, resumo = sg.coletar(PREF, 12, r, hoje=HOJE)
        got = sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in out)
        self.assertEqual(got, [("2025-11", "prefeito", "FLAVIO", 30360.0, 22281.94),
                               ("2026-09", "prefeito", "FLAVIO", 32420.0, 23749.02),
                               ("2026-10", "prefeito", "FLAVIO", 32420.0, 23749.02),
                               ("2026-10", "vice-prefeito", "ROSINALDO", 16210.0, 11944.63)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(out[0].empresa, "outra:siganet.net.br")
        # a prefeitura só pede PREFEIT, com a Folha Mensal, um pedido por ano (o ano inteiro)
        filtros = [f for u, f in s.pedidos if f]
        self.assertEqual([(f["cboAno"], f["cboMes"], f["cboTipoFolha"], f["txtCargoFuncao"]) for f in filtros],
                         [("2026", "", "1", "PREFEIT"), ("2025", "", "1", "PREFEIT")])

    def test_camara_repetidas_e_somadas(self):
        linhas = [reg("202606", "ELINALDO", "VEREADOR", "5200.00", "4598.88"),
                  reg("202606", "ELINALDO", "VEREADOR", "5200.00", "4598.88"),   # mês publicado duas vezes
                  reg("202606", "WELSON", "VEREADOR PRESIDENTE", "9800.00", "3377.39"),
                  reg("202606", "JOSE", "Vereador(a)", "1000.00", "900.00"),
                  reg("202606", "JOSE", "Vereador(a)", "200.00", "100.00"),       # duas linhas diferentes: soma
                  reg("202606", "ANA", "ASSESSOR(A) PARLAMENTAR", "1621.00", "1499.42"),
                  reg("202606", "BIA", "ASSISTENTE DE GABINETE DE VEREADOR", "1621.00", "1499.42"),
                  reg("202606", "FLAVIO", "PREFEITO", "1.00", "1.00")]
        s = SessaoFalsa(linhas)
        out, resumo = sg.coletar(CAM, 12, sg.Siganet(CAM["link"], s), hoje=HOJE)
        got = sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in out)
        self.assertEqual(got, [("ELINALDO", "vereador", 5200.0, 4598.88), ("JOSE", "vereador", 1200.0, 1000.0),
                               ("WELSON", "vereador", 9800.0, 3377.39)])
        self.assertEqual(resumo["ultimo_mes"], "2026-06")
        termos = {f["txtCargoFuncao"] for u, f in s.pedidos if f}
        self.assertEqual(termos, {"VEREAD", "PRESIDENTE", "EDIL", "POLITIC"})

    def test_ano_fora_da_lista_nao_e_pedido(self):
        pagina = PAGINA.replace('<option value="2025" >2025</option>', "")
        r, s = robo([reg("202610", "FLAVIO", "PREFEITO", "1.00", "1.00")], pagina=pagina)
        sg.coletar(PREF, 12, r, hoje=HOJE)
        self.assertEqual({f["cboAno"] for u, f in s.pedidos if f}, {"2026"})

    def test_sem_eleitos(self):
        # a folha existe (último mês 10/2026), mas sem cargo de mandato: lista vazia e resumo
        r, _ = robo([reg("202610", "MARIA", "PROFESSOR I - 2010", "3000.00", "2500.00")],
                    ultimo=[reg("202610", "MARIA", "PROFESSOR I - 2010", "3000.00", "2500.00")])
        out, resumo = sg.coletar(PREF, 12, r, hoje=HOJE)
        self.assertEqual(out, [])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertIn("não tem cargo", resumo["consulta"])

    def test_folha_parada_ou_vazia(self):
        r, _ = robo([], ultimo=[reg("202412", "X", "PREFEITO(A) MUNICIPAL", "1.00", "1.00")])
        with self.assertRaises(SemConsulta) as e:
            sg.coletar(PREF, 12, r, hoje=HOJE)
        self.assertIn("2024-12", str(e.exception))
        r, _ = robo([])
        with self.assertRaises(SemConsulta) as e:
            sg.coletar(PREF, 12, r, hoje=HOJE)
        self.assertIn("nenhuma folha", str(e.exception))


if __name__ == "__main__":
    unittest.main()
