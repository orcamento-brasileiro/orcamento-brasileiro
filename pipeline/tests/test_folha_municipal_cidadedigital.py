"""Testes do robô do Cidade Digital antigo da Agili (ASP.NET + DevExpress, Mato Grosso do Sul), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_cidadedigital
"""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import cidadedigital as cd

PREFEITURA = {"ibge": "5008404", "uf": "MS", "municipio": "Vicentina", "orgao": "prefeitura",
              "empresa": "outra:ddns.com.br", "link": "http://vicentina.ddns.com.br:8079/",
              "site": "https://www.vicentina.ms.gov.br/"}
RAIZ = "http://vicentina.ddns.com.br:8079"


def combo(nome, textos, valores=None):
    linhas = "".join(f'<tr><td class="dxeListBoxItem dxeLTM">{t}</td></tr>' for t in textos)
    js = (f"<script>ASPx.AddHoverItems('ctl00_C_{nome}_DDD_L');x.itemsValue=[{','.join(repr(v) for v in valores)}];"
          "</script>") if valores else ""
    return f'<table id="ctl00_C_{nome}_DDD_L_LBT">{linhas}</table>{js}'


FORM = ('<input type="hidden" name="__VIEWSTATE" value="vs" />'
        '<input name="ctl00$C$cmbExercicio" value="2026" /><input name="ctl00$C$cmbMes" value="novembro" />'
        '<input name="ctl00$C$cmbCargo" value="" /><input type="hidden" name="ctl00$C$hfAnoConsulta" value="" />'
        '<input type="hidden" name="ctl00$C$hfMesConsulta" value="" />'
        '<input type="submit" name="ctl00$C$btnPesquisar" value="Pesquisar" />'
        '<input type="checkbox" name="ctl00$C$chk" value="on" />'
        + combo("cmbExercicio", ["2025", "2026"])
        + combo("cmbCargo", ["PREFEITO MUNICIPAL", "VICE-PREFEITO", "PROFESSOR"], ["10", "11", "12"]))
COLS = ["Nome", "CPF", "Cargo", "Investidura", "Salário Bruto", "Salário Líquido", "Mês"]
CABECALHO = "".join(f'<td id="ctl00_C_grdFunc_col{i}"><table><tr><td>{c}</td></tr></table></td>'
                    for i, c in enumerate(COLS))


def grade(linhas, paginas=1):
    corpo = "".join(f'<tr id="ctl00_C_grdFunc_DXDataRow{i}" class="dxgvDataRow">'
                    + "".join(f"<td>{v}</td>" for v in r) + "</tr>" for i, r in enumerate(linhas))
    rodape = f"<b>P&#225;gina 1 de {paginas}</b>" if paginas > 1 else ""
    return f'<div id="ctl00_C_grdFunc"><table>{CABECALHO}{corpo}</table>{rodape}</div>'


FOLHAS = {  # (ano, mês, valor do cargo) -> linhas
    (2026, 11, "10"): [["CLEBER DIAS DA SILVA", "***.123.456-**", "PREFEITO MUNICIPAL", "ELEITO", "25.000,00",
                        "8.274,02", "novembro"]],
    (2026, 11, "11"): [["JOAO VICE", "***.111.222-**", "VICE-PREFEITO", "ELEITO", "12.000,00", "9.000,00",
                        "novembro"]],
    (2026, 10, "10"): [["CLEBER DIAS DA SILVA", "***.123.456-**", "PREFEITO MUNICIPAL", "ELEITO", "25.000,00",
                        "18.000,00", "outubro"]],
    (2026, 9, "10"): [["OUTRO MES", "***.123.456-**", "PREFEITO MUNICIPAL", "ELEITO", "1,00", "1,00", "outubro"]],
}


class SessaoFalsa:
    def __init__(self, fora=False):
        self.fora, self.posts = fora, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        if self.fora:
            raise ConnectionError(f"{url}: timed out")
        assert url == RAIZ + cd.PAGINA, url
        if form is None:
            return 200, "text/html", (FORM + grade([])).encode()
        self.posts.append(form)
        assert form["ctl00$C$btnPesquisar"] == "" and "ctl00$C$chk" not in form, form
        ano, mes, cargo = int(form["ctl00_C_cmbExercicio_VI"]), int(form["ctl00_C_cmbMes_VI"]), form["ctl00_C_cmbCargo_VI"]
        assert form["ctl00$C$hfAnoConsulta"] == str(ano) and form["ctl00$C$hfMesConsulta"] == str(mes), form
        assert form["ctl00$C$cmbMes"] == cd.MESES[mes - 1], form
        return 200, "text/html", (FORM + grade(FOLHAS.get((ano, mes, cargo), []))).encode()


class TestPagina(unittest.TestCase):
    def test_itens_com_e_sem_valores(self):
        self.assertEqual(cd.itens(FORM, "cmbCargo"),
                         [("PREFEITO MUNICIPAL", "10"), ("VICE-PREFEITO", "11"), ("PROFESSOR", "12")])
        self.assertEqual(cd.itens(FORM, "cmbExercicio"), [("2025", "2025"), ("2026", "2026")])

    def test_tabela_sem_cpf(self):
        t = cd.tabela(grade(FOLHAS[(2026, 11, "10")]))
        self.assertEqual(len(t), 1)
        self.assertNotIn("CPF", t[0])
        self.assertEqual(t[0]["Nome"], "CLEBER DIAS DA SILVA")
        self.assertEqual(cd.paginas(grade([], paginas=3)), 3)


class TestColeta(unittest.TestCase):
    def test_coletar_portal(self):
        s = SessaoFalsa()
        linhas, resumo = cd.coletar_portal(PREFEITURA, 12, cd.Portal(RAIZ, s), hoje=date(2026, 11, 20))
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "CLEBER DIAS DA SILVA", "prefeito", 25000.0, 8274.02),
                          ("2026-11", "JOAO VICE", "vice-prefeito", 12000.0, 9000.0),
                          ("2026-10", "CLEBER DIAS DA SILVA", "prefeito", 25000.0, 18000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)   # a linha de outubro na busca de setembro não conta
        self.assertNotIn("12", {f["ctl00_C_cmbCargo_VI"] for f in s.posts})   # o professor não é pedido

    def test_camara_sem_cargo_de_vereador(self):
        camara = {**PREFEITURA, "orgao": "camara"}
        with self.assertRaisesRegex(SemConsulta, "vereador"):
            cd.coletar_portal(camara, 12, cd.Portal(RAIZ, SessaoFalsa()), hoje=date(2026, 11, 20))

    def test_portal_fora_do_ar_vai_ao_destino_do_site(self):
        class Site:
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                if url == PREFEITURA["site"]:
                    return 200, "text/html", b'<a href="https://vicentina.transparencia-ocmblue.com.br/x">T</a>'
                raise ConnectionError(f"{url}: timed out")

        visto = {}

        def robo(orgao, meses):
            visto["link"] = orgao["link"]
            return [Linha(ibge=1, uf="MS", municipio="V", orgao="prefeitura", empresa="agili", mandato="prefeito",
                          nome="N", cargo="PREFEITO", competencia="2026-11", bruto=1.0, liquido=1.0, situacao="",
                          fonte="f", coletado_em="d")], {"consulta": "agili"}

        with mock.patch.object(cd, "DESTINOS", (("transparencia-ocmblue.com.br", robo, "ÁGILIBlue"),)):
            linhas, resumo = cd.coletar(PREFEITURA, 12, s=Site())
        self.assertEqual(visto["link"], "https://vicentina.transparencia-ocmblue.com.br/x")
        self.assertEqual(linhas[0].empresa, "cidadedigital")
        self.assertIn("não responde", resumo["consulta"])

    def test_portal_fora_do_ar_sem_destino_e_erro(self):
        with self.assertRaises(ConnectionError):
            cd.coletar({**PREFEITURA, "site": ""}, 12, s=SessaoFalsa(fora=True))


if __name__ == "__main__":
    unittest.main()
