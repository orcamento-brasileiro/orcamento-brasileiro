"""Testes do robô londrina sem rede, com HTML recortado do sistema de remuneração (nov/2026, 14/12/2026).

Os tokens dos botões foram encurtados; o IP que a ficha mostra foi tirado; o secretário teve o nome trocado."""

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import londrina

PAGINA = """
<select id="mesAno" class="selectModelo ajax" onchange="generica('A-B-C-divInputsLogin')">
<option value="11-2026">11 / 2026</option><option value="10-2026">10 / 2026</option><option value="09-2026">09 / 2026</option>
</select>
<select id="tipoContrato" class="selectModelo" >
<option value="T" >Todos</option><option value="08" >AGENTE POLÍTICO</option></select>
<input type="button" id="LISTA-x-y" class="botaoModelo ajax" value=" Listar "   />
"""


def _item(nome, funcao, mat, mes):
    return f"""<tr><td style="padding: 15px;" >
<p   >{nome}<br />{funcao}</p></td><td style="" >
<div id="div19{mat}" class="pCentro" >
<input type="hidden" id="unidade" value="19"  />
<input type="hidden" id="matricula" value="{mat}"  />
<input type="hidden" id="ano" value="2026"  />
<input type="hidden" id="mes" value="{mes}"  />
<input type="button" id="VER-x-y-div19{mat}" class="botaoModelo ajax" value="Visualizar"   />
</div></td></tr>"""


def _lista(mes):
    return ('<table class="calendar" id="planilha">\n<tr><th  style="">Nome e Função</th><th  style="">Ações</th></tr>\n'
            + _item("FULANO DE TAL", "SECRETARIO MUNICIPAL DO IDOSO", "999999", mes)
            + _item("EDERSON JUNIOR SANTOS ROSA", "VICE-PREFEITO", "231150", mes)
            + _item("JOSE TIAGO CAMARGO DO AMARAL", "PREFEITO", "231142", mes) + "</table>")


def _ficha(cargo, venc, temp, total, desc, liq):
    return f"""<table class="calendar" id="planilha"> <tr><th colspan="2" style="">Detalhes dos Vencimentos</th></tr>
<tr><td style="" >Unidade (1):</td><td style="text-align: right;" >19</td></tr>
<tr><td style="" >Cargo / Função:</td><td style="text-align: right;" >{cargo}</td></tr>
<tr><td style="" >Vencimentos (2):</td><td style="text-align: right;" > {venc}</td></tr>
<tr><td style="" >Vantagens Permanentes (3):</td><td style="text-align: right;" > ,00</td></tr>
<tr><td style="" >Vantagens Temporárias (4):</td><td style="text-align: right;" > {temp}</td></tr>
<tr><td style="" >Total da Remuneração (5):</td><td style="text-align: right;" > {total}</td></tr>
<tr><td style="" >Redutor Constitucional (6):</td><td style="text-align: right;" > ,00</td></tr>
<tr><td style="" >Descontos (7):</td><td style="text-align: right;" > {desc}</td></tr>
<tr><td style="" >Total Líquido:</td><td style="text-align: right;" > {liq}</td></tr> </table>
<h4 class="defaultPadding" >Mês de competência: 11/2026<br />Solicitante: Usuário Não Cadastrado<br />IP: -</h4>"""


class SessaoFalsa:
    def __init__(self, sem_lista=False):
        self.pedidos, self.sem_lista = [], sem_lista

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if form is None:
            return PAGINA
        campos = json.loads(form["fields"])
        if form["option"] == "LISTA-x-y":
            assert campos["tipoContrato"] == "08"
            mes = campos["mesAno"][:2]
            conteudo = "<p>Nenhum servidor encontrado</p>" if self.sem_lista else _lista(mes)
        elif form["option"] == "VER-x-y-div19231142":
            assert campos["formFields"] == "#div19231142" and campos["matricula"] == "231142"
            conteudo = _ficha("PREFEITO / PREFEITO", "25.362,91", ",00", "25.362,91", "6.678,16", "18.684,75")
        elif form["option"] == "VER-x-y-div19231150":
            temp = "21.900,00" if campos["mes"] == "10" else ",00"
            total = "43.800,00" if campos["mes"] == "10" else "21.900,00"
            conteudo = _ficha("VICE-PREFEITO / VICE-PREFEITO", "21.900,00", temp, total, "5.830,14", "16.069,86")
        else:
            raise AssertionError(f"pedido inesperado: {form['option']}")
        return json.dumps({"status": "ok", "conteudo": conteudo})


ORGAO = {"ibge": "4113700", "uf": "PR", "municipio": "Londrina", "orgao": "prefeitura", "empresa": "londrina"}


class LondrinaTest(unittest.TestCase):
    def test_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = londrina.Londrina(s).coletar(ORGAO, 2, hoje=date(2026, 12, 14))
        got = {(l.competencia, l.mandato, l.nome, l.bruto, l.liquido) for l in linhas}
        self.assertIn(("2026-11", "prefeito", "JOSE TIAGO CAMARGO DO AMARAL", 25362.91, 18684.75), got)
        self.assertIn(("2026-11", "vice-prefeito", "EDERSON JUNIOR SANTOS ROSA", 21900.0, 16069.86), got)
        self.assertEqual(len(linhas), 4)   # o secretário não entra e a ficha dele não é pedida
        self.assertFalse(any("999999" in json.dumps(f) for _, f in s.pedidos if f))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(len(s.pedidos), 1 + 2 * 3)   # página + (lista, prefeito, vice) por mês

    def test_vantagem_temporaria_fica_marcada(self):
        linhas, _ = londrina.Londrina(SessaoFalsa()).coletar(ORGAO, 2, hoje=date(2026, 12, 14))
        vice_out = next(l for l in linhas if l.competencia == "2026-10" and l.mandato == "vice-prefeito")
        self.assertEqual(vice_out.bruto, 43800.0)
        self.assertIn("vantagens temporárias", vice_out.situacao)
        self.assertIn("R$ 21.900,00", vice_out.situacao)
        pref = next(l for l in linhas if l.competencia == "2026-11" and l.mandato == "prefeito")
        self.assertEqual(pref.situacao, "AGENTE POLÍTICO")

    def test_sem_eleitos_na_lista(self):
        with self.assertRaises(SemConsulta):
            londrina.Londrina(SessaoFalsa(sem_lista=True)).coletar(ORGAO, 1)

    def test_camara_nao_e_desse_sistema(self):
        with self.assertRaises(SemConsulta):
            londrina.Londrina(SessaoFalsa()).coletar(ORGAO | {"orgao": "camara"}, 1)


if __name__ == "__main__":
    unittest.main()
