"""Robô do Portal pt.<cidade> de MG, sem rede."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ptmg

PAGINA = """<FORM name='cns'><SELECT name="INT_EXR" id="INT_EXR" onChange="javascript:atualizaMes();">
<OPTION value='2026'>2026</OPTION><OPTION value='2025'>2025</OPTION></SELECT></FORM>
<script>var URL = "/Relatorios/Folha.php?DataHora=" + new Date().getTime();</script>"""
MESES = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def bloco(nome, cargo, mes, ano, eventos, bruto, desc, liq=None, base=True, forma="Agente Político",
          lotacao="GABINETE"):
    linhas = "".join(f"<TR><TD>{c}</TD><TD>{d}</TD><TD style='text-align:right;'>&nbsp; </TD>"
                     f"<TD style='text-align:right;'>{p}</TD><TD style='text-align:right;'>{v}</TD></TR>\n"
                     for c, d, p, v in eventos)
    fim = (f"Remuneração Bruta:<B> R$ {bruto}</B> <BR>Total de Descontos:<B> R$ {desc}</B> <BR>"
           + (f"Total da Remuneração Após Deduções:<B> R$ {liq}</B>" if liq else ""))
    return (f"<TH align='Left' colspan='3' style='text-align:center'>Folha Salarial - {MESES[mes]} / {ano}</TH>"
            f"<TD style='width:35%'>Nome: {nome} </TD><TD style='width:15%'>CPF : ***.157.516-**</TD>"
            f"<TD style='width:15%'>Situação: Ativo</TD><TD style='' >Forma de Admissão: {forma}</TD>"
            f"<TD>Cargo: {cargo}</TD><TD colspan='4'>Função: {cargo}</TD>"
            + (f"<TD>Salário base: R$ {bruto}</TD>" if base else "")
            + f"<TD style='width:20%'>Competência: {mes:02d}/{ano}</TD><TD>Lotação: {lotacao}</TD>"
            f"<TH>Descontos</TH></TR>{linhas}<TR><TD colspan='5'>{fim}</TD></TR>")


SUB = ("001", "SUBSIDIO", "5.112,84", "&nbsp;")
DESC_ADIANT = ("070", "DESCONTO ADIANT. SALARIO", "&nbsp;", "2.556,42")
INSS = ("020", "I.N.S.S.", "&nbsp;", "493,43")
ADIANT = ("002", "ADIANTAMENTO", "2.556,42", "&nbsp;")
ADIANT13 = ("325", "ADIANTAMENTO DE 13 TERCEIRO", "2.556,42", "&nbsp;")


class SessaoFalsa:
    def __init__(self, respostas: dict, cargos: dict):
        self.respostas, self.cargos, self.pedidos = respostas, cargos, []

    def pedir(self, caminho, form=None):
        self.pedidos.append((caminho, form))
        if caminho == "/Folha":
            return PAGINA
        if caminho.startswith("/Webservices/atualizarCargos.php"):
            return "001 - " + "".join(f"<option value='{c}'>{n}</option>" for c, n in
                                      self.cargos.get(form["INT_EXR"], []))
        if caminho.startswith("/Relatorios/Folha.php"):
            chave = (form["INT_EXR"], form["ID5_CGO"], form["STR_TFA_FUNC"], form["NM_FUNC"], form["INT_PAG"])
            r = self.respostas.get(chave, "")
            return r if isinstance(r, str) else r[0] + f"<script>preencherPaginador({r[1]})</script>"
        raise AssertionError(caminho)


CAMARA = {"uf": "MG", "municipio": "Barroso", "orgao": "camara", "ibge": "3105905",
          "link": "https://pt.camarabarroso.mg.gov.br/Folha"}
PREF = {**CAMARA, "orgao": "prefeitura", "link": "https://pt.barroso.mg.gov.br/Folha"}


class TestPtmg(unittest.TestCase):
    def test_folha_mensal_com_adiantamento_e_sem_13(self):
        junho = (bloco("JOAO DA SILVA", "VEREADOR", 6, 2026, [ADIANT], "2.556,42", "0,00", "2.556,42", base=False)
                 + bloco("JOAO DA SILVA", "VEREADOR", 6, 2026, [SUB, DESC_ADIANT, INSS], "5.112,84", "3.049,85",
                         "2.062,99")
                 + bloco("JOAO DA SILVA", "VEREADOR", 6, 2026, [ADIANT13], "2.556,42", "0,00", "2.556,42",
                         base=False))
        julho = bloco("MARIA SOUZA", "PRESIDENTE DA CAMARA", 7, 2026, [SUB, INSS], "5.112,84", "493,43",
                      "4.619,41")
        s = SessaoFalsa({("2026", "00012", "", "", "1"): (junho, 2), ("2026", "00012", "", "", "2"): "",
                         ("2026", "00015", "", "", "1"): julho},
                        {"2026": [("00012", "VEREADOR"), ("00015", "PRESIDENTE DA CAMARA"),
                                  ("00099", "ASSESSOR DE GABINETE DO VEREADOR")]})
        with mock.patch.object(ptmg, "eleitos_2024", return_value=[]):
            linhas, resumo = ptmg.coletar(CAMARA, 1, s)
        self.assertEqual(sorted((x.competencia, x.nome, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("2026-07", "MARIA SOUZA", "vereador", 5112.84, 4619.41)])
        with mock.patch.object(ptmg, "eleitos_2024", return_value=[]):
            linhas, resumo = ptmg.coletar(CAMARA, 12, s)
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2026-06", "JOAO DA SILVA", 5112.84, 4619.41),   # 2.062,99 + o adiantamento
                          ("2026-07", "MARIA SOUZA", 5112.84, 4619.41)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 2))
        cods = {f["ID5_CGO"] for c, f in s.pedidos if c.startswith("/Relatorios")}
        self.assertEqual(cods, {"00012", "00015"})   # o assessor de vereador não é pedido
        self.assertFalse(any("157.516" in str(vars(x)) for x in linhas))

    def test_eleito_pelo_nome_so_com_lotacao_do_mandato(self):
        pref = bloco("LUIS FERNANDO DE OLIVEIRA", "AGENTE ADMINISTRAÇÃO 2", 3, 2026, [], "17.000,00", "6.078,75",
                     "10.921,25", forma="Efetivo", lotacao="GABINETE DO PREFEITO - PREFEITO")
        outro = bloco("ANA PAULA", "PROFESSORA", 3, 2026, [], "3.000,00", "300,00", "2.700,00", forma="Efetivo",
                      lotacao="ESCOLA")
        s = SessaoFalsa({("2026", "", "", "LUIS FERNANDO DE OLIVEIRA", "1"): pref,
                         ("2026", "", "", "ANA PAULA", "1"): outro},
                        {"2026": [("1", "MOTORISTA DO PREFEITO")]})
        with mock.patch.object(ptmg, "eleitos_2024", return_value=[("PREFEITO", "LUÍS FERNANDO DE OLIVEIRA"),
                                                                   ("VICE-PREFEITO", "ANA PAULA"),
                                                                   ("VEREADOR", "FULANO")]):
            linhas, _ = ptmg.coletar(PREF, 12, s)
        self.assertEqual([(x.nome, x.mandato, x.cargo, x.liquido) for x in linhas],
                         [("LUIS FERNANDO DE OLIVEIRA", "prefeito",
                           "AGENTE ADMINISTRAÇÃO 2 (PREFEITO pelo nome, TSE 2024)", 10921.25)])

    def test_liquido_sem_a_linha_e_sem_eventos(self):
        mensal = bloco("FABIO DUTRA", "PREFEITO MUNICIPAL", 2, 2026, [], "17.000,00", "11.178,75")
        adiant = bloco("FABIO DUTRA", "PREFEITO MUNICIPAL", 2, 2026, [], "5.100,00", "0,00", "5.100,00", base=False)
        s = SessaoFalsa({("2026", "01", "", "", "1"): mensal + adiant}, {"2026": [("01", "PREFEITO MUNICIPAL")]})
        with mock.patch.object(ptmg, "eleitos_2024", return_value=[]):
            linhas, _ = ptmg.coletar(PREF, 12, s)
        self.assertEqual([(x.bruto, x.liquido) for x in linhas], [(17000.0, 10921.25)])

    def test_sem_mandato_vira_sem_consulta(self):
        s = SessaoFalsa({}, {"2026": [("1", "MOTORISTA")], "2025": [("1", "MOTORISTA")]})
        with mock.patch.object(ptmg, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            ptmg.coletar(PREF, 12, s)

    def test_base_do_link(self):
        self.assertEqual(ptmg.base_do_link("http://pt.camacho.mg.gov.br/?Meio=Folha"), "http://pt.camacho.mg.gov.br")


if __name__ == "__main__":
    unittest.main()
