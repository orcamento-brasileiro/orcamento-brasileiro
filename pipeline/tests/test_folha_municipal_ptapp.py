"""Testes do robô do portaltransparencia.app.br (Grupo IT Soluções), sem rede: uma sessão falsa responde como a
página servidoresMunicipal.aspx, nos dois formatos de tabela (grade do DevExpress e tabela simples).

    uv run -q python -m unittest tests.test_folha_municipal_ptapp
"""

from __future__ import annotations

import unittest
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ptapp

P = "ctl00$ContentPlaceHolder1$"
FORM = f"""
<form method="post" action="./servidoresMunicipal.aspx?t=07&amp;p_i=64&amp;p_t=0">
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="xyz" />
<select name="{P}cboAno" id="ctl00_ContentPlaceHolder1_cboAno"><option selected="selected" value="2026">2026</option>
<option value="2025">2025</option></select>
<select name="{P}cboReferencia" id="ctl00_ContentPlaceHolder1_cboReferencia"><option value="1">Janeiro</option></select>
<select name="{P}cboFundoMunicipal" id="ctl00_ContentPlaceHolder1_cboFundoMunicipal"><option value="">TODOS</option>
</select>
<select name="{P}cboInvestidura" id="ctl00_ContentPlaceHolder1_cboInvestidura"><option value="">TODOS</option>
<option value="07">Admiss&#227;o p/ cargo Eletivo</option></select>
<input type="submit" name="{P}btnConsultar" value="CONSULTAR" id="ctl00_ContentPlaceHolder1_btnConsultar" />
</form>
<footer>Governo Municipal de Garanhuns - PE. Desenvolvido por Grupo IT Solu&#231;&#245;es</footer>
"""

COLUNAS = ["#", "CPF", "MATRICULA", "NOME", "VENC_BASE", "OUTRAS_VANT", "DESCONTOS", "VENC_LIQUIDO", "FUNCAO",
           "ADMISSAO", "EXONERAÇÃO", "CARGO EXERCIDO", "INVESTIDURA"]


def grade(linhas: list[tuple], total: int | None = None) -> str:
    """A grade do DevExpress: (nome, base, outras, descontos, líquido, função, investidura)."""
    cab = "".join(f'<td id="ctl00_ContentPlaceHolder1_grid_col{i}" class="dxgvHeader"><table><tr><td>{c}</td>'
                  f'</tr></table></td>' for i, c in enumerate(COLUNAS))
    corpo = ""
    for i, (nome, base, outras, desc, liq, funcao, inv) in enumerate(linhas):
        corpo += (f'<tr id="ctl00_ContentPlaceHolder1_grid_DXGroupRowExp{2 * i}" class="dxgvGroupRow"><td class="dxgv">'
                  f'</td><td class="dxgv dxgvPHEC" colspan="13">LOTACAO: GABINETE ({1})</td><td class="dxgvHEC"></td>'
                  f'</tr><tr id="ctl00_ContentPlaceHolder1_grid_DXDataRow{2 * i + 1}" class="dxgvDataRow">'
                  '<td class="dxgvIndentCell dxgv">&nbsp;</td><td class="dxgvCommandColumn dxgv dx-ac">&nbsp;</td>'
                  f'<td class="dxgv">705.3**.***-**</td><td class="dxgv">0025110</td><td class="dxgv">{nome}</td>'
                  f'<td class="dxgv dx-ar">{base}</td><td class="dxgv dx-ar">{outras}</td>'
                  f'<td class="dxgv dx-ar">{desc}</td><td class="dxgv dx-ar">{liq}</td><td class="dxgv">{funcao}</td>'
                  '<td class="dxgv">01/01/2025</td><td class="dxgv">&nbsp;</td>'
                  f'<td class="dxgv">{funcao}</td><td class="dxgvPHEC dxgv">{inv}</td><td class="dxgvHEC"></td></tr>')
    pager = (f'<b class="dxp-lead dxp-summary">Page 1 of 2 ({total} items)</b>' if total else "")
    return (FORM + '<table class="dxgvControl dxgv" id="ctl00_ContentPlaceHolder1_grid"><tr><td>'
            f'<table id="ctl00_ContentPlaceHolder1_grid_DXMainTable"><tr>{cab}</tr>{corpo}</table>{pager}'
            '</td></tr></table>')


def tabela(linhas: list[tuple]) -> str:
    """A tabela simples (gdvGrade): (matrícula, nome, cargo como vem, vínculo, vencimentos, desconto, líquido).
    O link de cada linha leva um número de 11 dígitos, como o portal faz com o CPF completo."""
    corpo = ('<tr><th scope="col">ANO</th><th scope="col">SERVIDOR/AGENTE</th><th scope="col">CARGO/JORNADA</th>'
             '<th scope="col">FUNÇÃO/VINCULO</th><th scope="col">REMUNERAÇÃO_INDIVIDUAL</th></tr>')
    for i, (mat, nome, cargo, vinc, venc, desc, liq) in enumerate(linhas):
        c = f"ctl00_ContentPlaceHolder1_gdvGrade_ctl{i + 2:02d}"
        corpo += (f'<tr align="left"><td>2026</td><td style="width:300px;"> Matrícula: <span id="{c}_Label1">{mat}'
                  f'</span><br /> CPF: <span id="{c}_Label2">027.702.***-**</span><br />'
                  f'<span id="{c}_Label3">{nome}</span></td><td><span id="{c}_Label5">{cargo}</span>horas</td>'
                  f'<td><span id="{c}_Label6">{cargo}</span> / <span id="{c}_Label7">{vinc}</span></td>'
                  '<td align="right"><div class="rem-cell-financeiro"><div class="rem-linha rem-vencimentos">'
                  '<span class="rem-label">Vencimentos:</span><a id="x" class="rem-valor" title="Detalhar" '
                  f'href="carregaDescritivoVencimento.aspx?f=s&amp;p={mat},12345678901,9,2026,92">R$ {venc}</a></div>'
                  '<div class="rem-linha rem-desconto"><span class="rem-label">Desconto:</span>'
                  f'<span class="rem-valor">R$ <span id="{c}_Label6">{desc}</span></span></div>'
                  '<div class="rem-linha rem-liquido"><span class="rem-label">Líquido:</span>'
                  f'<span class="rem-valor">R$ <span id="{c}_Label7">{liq}</span></span></div></div></td></tr>')
    return FORM + f'<table class="table" id="ctl00_ContentPlaceHolder1_gdvGrade">{corpo}</table>'


class SessaoFalsa:
    """{(ano, mes, vínculo): página}; o GET devolve o formulário. Guarda os formulários enviados."""

    def __init__(self, paginas: dict, inicio: str = FORM):
        self.paginas, self.inicio, self.forms = paginas, inicio, []

    def pedir(self, url, form=None):
        if form is None:
            return 200, self.inicio
        self.forms.append(form)
        chave = (int(form[P + "cboAno"]), int(form[P + "cboReferencia"]), form[P + "cboInvestidura"])
        return 200, self.paginas.get(chave, FORM)   # mês sem folha: a página volta sem tabela


PREF = {"ibge": "2606002", "uf": "PE", "municipio": "Garanhuns", "orgao": "prefeitura",
        "empresa": "outra:portaltransparencia.app.br",
        "link": "https://portaltransparencia.app.br/servidoresMunicipal.aspx?t=8&p_i=64&p_t=0"}
CAMARA = dict(PREF, orgao="camara", link="https://drive.portaltransparencia.app.br/servidoresMunicipalLista.aspx?"
                                         "p_i=34&p_t=1#main")
HOJE = date(2026, 12, 5)


def portal(org, paginas, inicio=FORM):
    return ptapp.Portal(org["link"], SessaoFalsa(paginas, inicio), municipio=org["municipio"])


class PtApp(unittest.TestCase):
    def test_link(self):
        self.assertEqual(ptapp.ler_link(PREF["link"]), ("64", "0"))
        self.assertEqual(ptapp.ler_link(CAMARA["link"]), ("34", "1"))
        # sempre a página com os valores, no endereço principal, já com o filtro de cargo eletivo
        self.assertEqual(portal(CAMARA, {}).url,
                         "https://portaltransparencia.app.br/servidoresMunicipal.aspx?t=07&p_i=34&p_t=1")
        with self.assertRaises(SemConsulta):
            ptapp.ler_link("https://garanhuns.pe.gov.br/transparencia")

    def test_grade_prefeitura(self):
        nov = grade([("SIVALDO RODRIGUES ALBINO", "34.774,64", "5.000,00", "9.318,50", "30.456,14", "PREFEITO",
                      "ELETIVO"),
                     ("HERALDO FERREIRA", "17.387,32", "2.500,00", "4.589,13", "15.298,19", "VICE-PREFEITO",
                      "ELETIVO"),
                     ("MARIA CONSELHEIRA", "2.024,00", "0,00", "157,84", "1.866,16", "CONSELHEIRO TUTELAR",
                      "ELETIVO")])
        out = grade([("JOSE", "1.000,00", "0,00", "0,00", "1.000,00", "PROFESSOR", "EFETIVO")])
        s = SessaoFalsa({(2026, 11, "07"): nov, (2026, 10, "07"): nov, (2026, 9, "07"): FORM + "<p>vazio</p>",
                         (2026, 9, ""): out})
        p = ptapp.Portal(PREF["link"], s, municipio="Garanhuns")
        linhas, resumo = ptapp.coletar(PREF, 3, p, HOJE)
        # dezembro sem folha (nem eleitos nem ninguém); setembro tem folha mas nenhum eleito
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual(len(linhas), 4)
        pref = linhas[0]
        self.assertEqual((pref.mandato, pref.nome, pref.competencia), ("prefeito", "SIVALDO RODRIGUES ALBINO",
                                                                       "2026-11"))
        self.assertEqual((pref.bruto, pref.liquido, pref.situacao), (39774.64, 30456.14, "ELETIVO"))
        self.assertEqual(linhas[1].mandato, "vice-prefeito")
        # o formulário pede o ano, o mês e só o cargo eletivo
        f = s.forms[0]
        self.assertEqual((f[P + "cboAno"], f[P + "cboReferencia"], f[P + "cboInvestidura"]), ("2026", "12", "07"))
        self.assertEqual(f["__VIEWSTATE"], "abc")
        self.assertEqual(f[P + "btnConsultar"], "CONSULTAR")
        self.assertNotIn("705.3", str([asdict(x) for x in linhas]))

    def test_camara_com_verba_de_representacao(self):
        pag = grade([("ANA", "0,00", "13.909,85", "4.000,00", "9.909,85", "VEREADOR", "ELETIVO"),
                     ("JOSE", "0,00", "13.909,85", "3.000,00", "10.909,85", "VEREADORA", "ELETIVO"),
                     ("JOSE", "0,00", "10.432,39", "0,00", "10.432,39", "VERBA DE REPRESENTACAO", "ELETIVO"),
                     ("PEDRO", "0,00", "500,00", "0,00", "500,00", "VERBA DE REPRESENTACAO", "ELETIVO")])
        linhas, resumo = ptapp.coletar(CAMARA, 1, portal(CAMARA, {(2026, 11, "07"): pag}), HOJE)
        self.assertEqual([(x.nome, x.cargo, x.bruto) for x in linhas],
                         [("ANA", "VEREADOR", 13909.85), ("JOSE", "VEREADORA", 13909.85),
                          ("JOSE", "VERBA DE REPRESENTACAO", 10432.39)])   # PEDRO não é vereador: fica de fora
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_tabela_simples_sem_cpf(self):
        pag = tabela([("P21140", "ALESANDRO PALMEIRA", "PPREFEITO / 30", "Eletivo", "18951,00", "8673,46",
                       "10277,54"),
                      ("P21139", "ANTONIO DANIEL", "PVICE-PREFEITO / 30", "Eletivo", "9475,00", "2413,25", "7061,75"),
                      ("P21134", "ALBERTO", "PASSESSOR ESPECIAL DO GABINETE DO PREFEITO CC-1 / 30",
                       "Cargo Comissionado", "7596,00", "1807,25", "5788,75"),
                      ("00E738", "JOSEFA", "EPROFESSOR / 30", "Efetivo / Vitalício", "8516,98", "2279,04",
                       "6237,94")])
        linhas, resumo = ptapp.coletar(PREF, 1, portal(PREF, {(2026, 10, "07"): pag}), HOJE)
        self.assertEqual([(x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", "ALESANDRO PALMEIRA", "PREFEITO", 18951.0, 10277.54),
                          ("vice-prefeito", "ANTONIO DANIEL", "VICE-PREFEITO", 9475.0, 7061.75)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        texto = str([asdict(x) for x in linhas]) + str(ptapp.pessoas(pag))
        self.assertNotIn("12345678901", texto)   # o número do link (o CPF completo no portal) nunca é lido
        self.assertNotIn("027.702", texto)
        self.assertEqual(ptapp.pessoas(pag)[3]["cargo"], "PROFESSOR")

    def test_prefeito_com_outro_vinculo_no_gabinete(self):
        inicio = FORM.replace('<option value="">TODOS</option>\n</select>',
                              '<option value="">TODOS</option><option value="39">GABINETE DO PREFEITO</option>'
                              '<option value="38">PREFEITURA MUNICIPAL DE GARANHUNS</option></select>')
        self.assertIn('value="39"', inicio)
        eletivo = grade([("CICERO", "11.000,00", "0,00", "0,00", "9.000,00", "VICE PREFEITO", "ELETIVO")])
        gabinete = grade([("CICERO", "11.000,00", "0,00", "0,00", "9.000,00", "VICE PREFEITO", "ELETIVO"),
                          ("SAULO", "22.000,00", "0,00", "0,00", "15.000,00", "PREFEITO", "EFETIVO / VITALÍCIO"),
                          ("MANUELA", "2.000,00", "0,00", "0,00", "1.900,00", "CHEFE GABINETE DO PREFEITO",
                           "CARGO COMISSIONADO")])

        class Sessao(SessaoFalsa):
            def pedir(self, url, form=None):
                if form is not None and form.get(P + "cboFundoMunicipal") == "39":
                    self.forms.append(form)
                    return 200, gabinete
                return super().pedir(url, form)

        s = Sessao({(2026, 12, "07"): eletivo}, inicio)
        p = ptapp.Portal(PREF["link"], s, municipio="Garanhuns")
        self.assertEqual(p.gabinetes(), ["39"])   # "PREFEITURA MUNICIPAL DE ..." não é gabinete
        linhas, resumo = ptapp.coletar(PREF, 1, p, HOJE)
        self.assertEqual([(x.mandato, x.nome, x.situacao) for x in linhas],
                         [("vice-prefeito", "CICERO", "ELETIVO"), ("prefeito", "SAULO", "EFETIVO / VITALÍCIO")])
        self.assertEqual(s.forms[-1][P + "cboInvestidura"], "")
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")

    def test_mais_de_uma_pagina_de_eleitos_e_erro(self):
        pag = grade([("ANA", "0,00", "1,00", "0,00", "1,00", "VEREADOR", "ELETIVO")], total=30)
        with self.assertRaises(ConnectionError):
            ptapp.coletar(CAMARA, 1, portal(CAMARA, {(2026, 12, "07"): pag}), HOJE)

    def test_sem_folha_e_sem_formulario(self):
        with self.assertRaises(SemConsulta):
            ptapp.coletar(PREF, 12, portal(PREF, {}), HOJE)
        with self.assertRaises(SemConsulta):   # o menu (frmServidores) não tem o formulário
            ptapp.coletar(PREF, 12, portal(PREF, {}, inicio="<html>Garanhuns menu</html>"), HOJE)
        with self.assertRaises(SemConsulta):   # o p_i abriu outro município
            ptapp.coletar(dict(PREF, municipio="Saloá"), 12, ptapp.Portal(PREF["link"], SessaoFalsa({}),
                                                                         municipio="Saloá"), HOJE)

    def test_numeros(self):
        self.assertEqual(ptapp._num("R$ 18951,00"), 18951.0)
        self.assertEqual(ptapp._num("34.774,64"), 34774.64)
        self.assertIsNone(ptapp._num(""))
        self.assertEqual(ptapp._cargo_da_tabela("PPREFEITO / 30", "P21140"), "PREFEITO")
        self.assertEqual(ptapp._cargo_da_tabela("PREFEITO", "0025110"), "PREFEITO")
        self.assertEqual(ptapp._cargo_da_tabela("001VICE-PREFEITO", "1234"), "VICE-PREFEITO")
        self.assertEqual(ptapp._cargo_da_tabela("PREFEITO", "P123", com_letra=False), "PREFEITO")
        # página sem a letra grudada: o PREFEITO de matrícula P123 continua PREFEITO
        pag = tabela([("P123", "ANA", "PREFEITO / 30", "Eletivo", "1,00", "0,00", "1,00"),
                       ("E77", "JOSE", "PROFESSOR / 30", "Efetivo", "1,00", "0,00", "1,00")])
        self.assertEqual([x["cargo"] for x in ptapp.pessoas(pag)], ["PREFEITO", "PROFESSOR"])


if __name__ == "__main__":
    unittest.main()
