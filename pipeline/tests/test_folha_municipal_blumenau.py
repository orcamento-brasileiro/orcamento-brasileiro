"""Robô do portal de salários da Prefeitura de Blumenau (GeneXus), sem rede."""

from __future__ import annotations

import html
import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import blumenau as bl

ORGAO = {"uf": "SC", "municipio": "Blumenau", "orgao": "prefeitura", "ibge": "4202404",
         "link": bl.URL}
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)
NOTA = ('&lt;svg style=\\"width: 20px\\"\\&gt;&lt;title\\&gt;PORTARIA SEA Nº 480: OPÇÃO PELOS VENCIMENTOS DO CARGO '
        'EFETIVO\\r\\n\\r\\nWWW.TRANSPARENCIA.SC.GOV.BR&lt;/title\\&gt;&lt;/svg\\&gt;')


def linha(nome, cargo, valor, nota=""):
    x = ["1", "9001", "TRABALHANDO", "90", nome, "1", "1", "921288", "01/01/2025", cargo, "01.15.01", "40",
         "Serviço Administrativo", "", "", "", "458", "", "", "", "AGENTE POLÍTICO", "", "", "", valor, nota, "", "1"]
    return "[" + ",".join(f'"{c}"' for c in x) + "]"


def pagina(linhas: list[str]) -> str:
    # o GXState do portal traz "\\&gt;" dentro das strings (JSON inválido se lido sem tirar a barra)
    estado = '{"_EventName": "", "vBUFFUNPERIODOREF": "2026/11/01", "nota": "&lt;svg\\&gt;"}'
    opcoes = (f'<option value="458" selected="selected" >01/{H.month:02d}/{H.year} (Folhas de {MESES[H.month - 1]}/'
              f'{H.year})</option><option value="457">01/{ANT[1]:02d}/{ANT[0]} (13&#176; Sal&#225;rio - '
              f'{MESES[ANT[1] - 1]}/{ANT[0]})</option><option value="456">01/{ANT[1]:02d}/{ANT[0]} (Folhas de '
              f'{html.escape(MESES[ANT[1] - 1])}/{ANT[0]})</option>')
    return (f'<form><select id="vBUFFUNEMPRESA" name="vBUFFUNEMPRESA"><option value="9999" selected="selected" >'
            f'Todas</option></select><select id="vBUFFUNCALCULO" name="vBUFFUNCALCULO">{opcoes}</select>'
            f'<input type="text" id="vFILTRO_NOME" name="vFILTRO_NOME" value=""/>'
            f'<input type="image" name="IMAGE5" value="x"/>'
            f"<input type=\"hidden\" name=\"GXState\" value='{estado}'/>"
            f"<input type=\"hidden\" name=\"GridremuneraContainerDataV\" value='[{','.join(linhas)}]'/></form>")


class SessaoFalsa:
    def __init__(self):
        self.posts = []
        self.mes = "458"

    def texto(self, url, form=None, **kw):
        if form is None:
            return pagina([])
        self.posts.append(form)
        json.loads(form["GXState"])   # o estado devolvido tem de ser JSON válido
        ev = json.loads(form["GXState"])["_EventName"]
        if ev == "E'FILTRAREMPRESACALCULO'.":
            self.mes = form["vBUFFUNCALCULO"]
            return pagina([])
        nome = form["vFILTRO_NOME"]
        if nome == "EGIDIO MACIEL FERRARI":
            return pagina([linha("EGIDIO MACIEL FERRARI", "Prefeito", "0,00", NOTA if self.mes == "458" else ""),
                           linha("CLAUDINEI EGIDIO PISETTA", "Motorista", "4966,09")])
        return pagina([linha("MARIA REGINA DE SOUZA SOAR", "Vice Prefeito", "26548,05"),
                       linha("ANDREA MARTINS SOARES", "Procurador do Município", "37984,49")])


ELEITOS = [("VEREADOR", "FULANO"), ("PREFEITO", "EGIDIO MACIEL FERRARI"), ("VICE-PREFEITO", "MARIA REGINA DE SOUZA SOAR")]


class TestBlumenau(unittest.TestCase):
    def test_folhas_so_mensais(self):
        self.assertEqual(bl.folhas(pagina([])), {(H.year, H.month): "458", ANT: "456"})

    def test_campos_e_grade(self):
        p = pagina([linha("EGIDIO MACIEL FERRARI", "Prefeito", "0,00", NOTA)])
        f = bl.campos(p)
        self.assertNotIn("IMAGE5", f)
        self.assertEqual(f["vBUFFUNCALCULO"], "458")
        json.loads(f["GXState"])
        g = bl.grade(p)
        self.assertEqual((g[0][4], g[0][9], g[0][24]), ("EGIDIO MACIEL FERRARI", "Prefeito", "0,00"))
        self.assertIn("OPÇÃO PELOS VENCIMENTOS", bl.registro(g[0])["situacao"])

    def test_coleta(self):
        s = SessaoFalsa()
        with mock.patch.object(bl, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = bl.coletar(ORGAO, 12, s)
        atual, ant = "%d-%02d" % (H.year, H.month), "%d-%02d" % ANT
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            (atual, "prefeito", "EGIDIO MACIEL FERRARI", 0.0, None),
            (atual, "vice-prefeito", "MARIA REGINA DE SOUZA SOAR", 26548.05, None),
            (ant, "prefeito", "EGIDIO MACIEL FERRARI", 0.0, None),
            (ant, "vice-prefeito", "MARIA REGINA DE SOUZA SOAR", 26548.05, None)])
        self.assertIn("PORTARIA", linhas[0].situacao)
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual({p["vBUFFUNCALCULO"] for p in s.posts if "vBUFFUNCALCULO" in p}, {"458", "456"})

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            bl.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
