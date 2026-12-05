"""Robô dos portais de São Bernardo do Campo (Prefeitura e Câmara), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import saobernardo as sb
from orcamento_pipeline.folha_municipal.robos._mensal import antes

PREF = {"uf": "SP", "municipio": "São Bernardo do Campo", "orgao": "prefeitura", "ibge": "3548708"}
CAM = {**PREF, "orgao": "camara"}
A1, M1 = antes(date.today().year, date.today().month)
A2, M2 = antes(A1, M1)

RELATORIO = (f'<select id="competencia" name="codigoCompetencia"><option value="">---</option>'
             f'<option value="{A1}{M1:02d}">x</option><option value="{A2}{M2:02d}">y</option></select>'
             '<input type="hidden" name="_csrf" value="tok-1" />')


def tr(ano, mes, nome, cargo, sal, ferias, liq):
    campos = {"ano": ano, "mes": mes, "matricula": "1", "nome": nome, "cpf": "***459318**", "cargo": cargo,
              "secretaria": "GABINETE", "valorSalario": sal, "valorRetroativo": "R$ 0,00", "valorFerias": ferias,
              "valor13Salario": "R$ 0,00", "valorOutros": "R$ 0,00", "valorBruto": sal, "valorLiquido": liq}
    return "<tr>" + "".join(f'<td class="visible" data-name="{k}">{v}</td>' for k, v in campos.items()) + "</tr>"


class SessaoPrefeitura:
    def __init__(self):
        self.posts = []

    def texto(self, url, form=None):
        if url.endswith("relatorio"):
            return RELATORIO
        if "cargos?" in url:
            return json.dumps(["ASSESSOR DE GABINETE DO PREFEITO I", "PREFEITO", "SUBPREFEITO", "VICE PREFEITO"])
        if form is not None:
            self.posts.append(form)
            comp = form["codigoCompetencia"]
            ano, mes = int(comp[:4]), int(comp[4:])
            if form["cargo"] == "PREFEITO":   # o filtro é por trecho: vem também o vice e o subprefeito
                ferias = "R$ 10.000,00" if (ano, mes) == (A2, M2) else "R$ 0,00"
                return ('<input type="hidden" name="_csrf" value="tok-2" /><table>'
                        + tr(ano, mes, "MARCELO L. FERNANDES", "PREFEITO", "R$ 30.625,77", ferias, "R$ 20.979,23")
                        + tr(ano, mes, "JESSICA P. C. SANTOS", "VICE PREFEITO", "R$ 19.917,00", "R$ 0,00",
                             "R$ 14.632,20")
                        + tr(ano, mes, "MARCOS A. ATANAZIO", "SUBPREFEITO", "R$ 35.379,96", "R$ 0,00",
                             "R$ 28.299,01")
                        + '</table><input type="hidden" id="totalDePaginas"\n value="1" />')
            return ('<table>' + tr(ano, mes, "JESSICA P. C. SANTOS", "VICE PREFEITO", "R$ 19.917,00", "R$ 0,00",
                                   "R$ 14.632,20") + '</table>')
        raise AssertionError(url)


CSV = ("1. FUNCIONÁRIOS EFETIVOS;;;;;;;;;;\r\n"
       ";;;; MENSAL ;;;;;;\r\n"
       "NOME;ADMISSÃO;CARGO/FUNÇÃO;LOTAÇÃO; TOTAL DE PAGAMENTOS ; TOTAL DE DESCONTOS ; LÍQUIDO RECEBIDO ; FÉRIAS ;"
       " ADIANT GRAT. NATAL ; LICENÇA PRÊMIO ; OBSERVAÇÃO \r\n"
       "ADRIANA C. S. CANTARINI   ;03/07/2018;ASSISTENTE TÉC.LEG. NÍVEL 3 ;GABINETE; R$ 13.392,06 ; R$ 3.655,18 ;"
       " R$ 9.736,88 ; R$ -   ; R$ -   ; R$ -   ;\r\n"
       "3. VEREADORES;;;;;;;;;;\r\n"
       "ALAN GOMES FERREIRA       ;01/01/2025;VEREADOR      ;GAB.VER. SHELL GOMES ; R$ 19.680,05 ; R$ 5.183,78 ;"
       " R$ 14.496,27 ; R$ 6.560,02 ; R$ -   ; R$ -   ;\r\n"
       "JOAO V. V. PEREIRA        ;01/01/2025;VEREADOR      ;GAB.VER.JOAO VIANA   ;;;; R$ -   ; R$ -   ; R$ -   ;"
       "LICENÇA PARA INTERESSE PARTICULAR\r\n"
       "ROGER CHEFE               ;01/01/2025;CHEFE DE GABINETE DE VEREADOR;GAB ; R$ 9.000,00 ; R$ 1.000,00 ;"
       " R$ 8.000,00 ; R$ -   ; R$ -   ; R$ -   ;\r\n").encode("latin-1")


def lista_ano(ano):
    itens = []
    for a, m, h in ((A1, M1, "a1"), (A2, M2, "a2")):
        if a == ano:
            itens.append(f"<a target='_blank' href ='arquivos/{h}.pdf' alt='x' title='Download Cargos e Salários de "
                         f"{m:02d}-Mes/{a} Versao em PDF'>")
            itens.append(f"<a target='_blank' href ='arquivos/{h}.csv' alt='x' title='Download Cargos e Salários de "
                         f"{m:02d}-Mes/{a} Versao em CSV'>")
    return "".join(itens)


class SessaoCamara:
    def __init__(self):
        self.baixados = []

    def texto(self, url, form=None):
        if url.endswith("exibe_anos_transparencia_adm.php"):
            assert form["idtipo_transparencia"] == "1"
            return "".join(f'ExibeTranspMesAdm("{a}",1,"Cargos e Salários")' for a in sorted({A1, A2}))
        if url.endswith("exibe_mes_transparencia_adm.php"):
            return lista_ano(int(form["ano"]))
        raise AssertionError(url)

    def pedir(self, url, form=None):
        self.baixados.append(url)
        return 200, "text/csv", CSV


class TestSaoBernardo(unittest.TestCase):
    def test_prefeitura(self):
        s = SessaoPrefeitura()
        linhas, resumo = sb.coletar(PREF, 12, s)
        c1, c2 = f"{A1}-{M1:02d}", f"{A2}-{M2:02d}"
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         sorted([(c1, "prefeito", "MARCELO L. FERNANDES", 30625.77, 20979.23),
                                 (c1, "vice-prefeito", "JESSICA P. C. SANTOS", 19917.0, 14632.2),
                                 (c2, "prefeito", "MARCELO L. FERNANDES", 30625.77, None),
                                 (c2, "vice-prefeito", "JESSICA P. C. SANTOS", 19917.0, 14632.2)]))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), (c1, 2))
        self.assertEqual({f["cargo"] for f in s.posts}, {"PREFEITO", "VICE PREFEITO"})
        self.assertEqual(s.posts[-1]["_csrf"], "tok-2")   # o token novo de cada resposta
        self.assertFalse(any("459318" in str(vars(x)) for x in linhas))

    def test_camara(self):
        s = SessaoCamara()
        linhas, resumo = sb.coletar(CAM, 12, s)
        c1 = f"{A1}-{M1:02d}"
        do_mes = sorted((x.nome, x.cargo, x.bruto, x.liquido, x.situacao) for x in linhas if x.competencia == c1)
        self.assertEqual(do_mes, [
            ("ALAN GOMES FERREIRA", "VEREADOR", 19680.05, 14496.27, "fora da folha: férias/13º de R$ 6560,02"),
            ("JOAO V. V. PEREIRA", "VEREADOR", None, None, "LICENÇA PARA INTERESSE PARTICULAR")])
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertTrue(all(u.endswith(".csv") for u in s.baixados))

    def test_arquivos_csv_fica_o_primeiro_do_mes(self):
        p = ("<a href ='arquivos/novo.csv' alt='' title='Download Cargos e Salários de 09-Setembro/2026 Versao em CSV'>"
             "<a href ='arquivos/velho.csv' alt='' title='Download Cargos e Salários de 09-Setembro/2026 Versao em CSV'>")
        self.assertEqual(sb.arquivos_csv(p), {(2026, 9): "arquivos/novo.csv"})


if __name__ == "__main__":
    unittest.main()
