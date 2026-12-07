"""Testes do robô de São Vicente (SP), sem rede: formulário e respostas como as do portal WebPúblico.

    uv run -q python -m unittest tests.test_folha_municipal_saovicente
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import saovicente as sv

PAGINA = """<html><form id="Formulario" name="Formulario" method="post" action="/servidor/por-tipo/SERVIDORES;jsessionid=ABC">
<input type="hidden" name="Formulario" value="Formulario" />
<div class="col-md-6 campo-filtro"><label>Exercício</label><input type="text" name="Formulario:j_idt126" value="2026" /></div>
<div class="col-md-6 campo-filtro"><label>Mês</label><select name="Formulario:j_idt130" size="1">
 <option value="">Todos</option><option value="9">Setembro</option><option value="12" selected="selected">Dezembro</option></select></div>
<div><label>Tipo de Folha</label><select name="Formulario:j_idt135" size="1"><option value="NORMAL">Normal</option>
 <option value="TODOS" selected="selected">TODOS</option></select></div>
<div><label>Tipo</label><select name="Formulario:j_idt145" size="1"><option value=""></option>
 <option value="SERVIDORES" selected="selected">SERVIDOR</option><option value="TODOS">TODOS</option></select></div>
<label>Cargo</label> <div class="form-row"> <div class="col-md-10"><select name="Formulario:j_idt185:j_idt187" size="1">
 <option selected="selected">TODOS OS CARGOS</option><option value="1272011921">102 - PREFEITO MUNICIPAL</option>
 <option value="1272011923">103 - VICE-PREFEITO MUNICIPAL</option><option value="1272015737">12 - VEREADOR</option>
 <option value="1272014423">1435 - ASSESSOR DO PREFEITO</option></select></div></div>
<div class="modal-body"><div id="Formulario:j_idt185:j_idt192"><div class="ui-helper-hidden-accessible">
<select id="Formulario:j_idt185:j_idt192_input" name="Formulario:j_idt185:j_idt192_input" size="2" onchange="x"></select></div></div>
<button onclick="filtrar();">Filtrar</button><script id="Formulario:j_idt185:j_idt195" type="text/javascript">filtrar = function() {PrimeFaces.ab({s:"Formulario:j_idt185:j_idt195",f:"Formulario",p:"Formulario:j_idt185:j_idt195",u:"Formulario",pa:arguments[0]});}</script></div>
<!-- Servidor --><div><label>Servidor</label><input type="text" name="Formulario:j_idt200" class="form-control" /></div>
<a id="Formulario:j_idt202" href="#">Pesquisar</a>
<div id="Formulario:j_idt205:j_idt224:j_idt228" class="ui-outputpanel ui-widget"><div class="ro-paginacao-tamanhos">
<a id="Formulario:j_idt205:j_idt224:j_idt234" href="#" class="ui-commandlink ro-paginacao-tamanho btn">10</a>
<a id="Formulario:j_idt205:j_idt224:j_idt240" href="#" class="ui-commandlink ro-paginacao-tamanho btn">100</a></div></div>
<input type="hidden" name="javax.faces.ViewState" value="-1:-2" />
</form></html>"""


def resposta(linhas: list[tuple], total: int | None = None) -> str:
    cab = ["Detalhes", "Servidor", "Mês", "Tipo de Folha", "Admissão", "Cargo", "Vínculo", "CH", "Vencimento Base",
           "Outras Verbas", "Salário Bruto", "Descontos", "Salário Liquído"]
    trs = "".join("<tr>" + "<td><a href='/servidor/ver/1/2026/9/NORMAL/'><i></i></a></td>" + "".join(
        f'<td><span class="link-discreto">{c}</span></td>' for c in l) + "</tr>" for l in linhas)
    tot = ('<tr class="ro-tabela-totalizador">' + "".join(f"<td>{c}</td>" for c in cab[:8])
           + "<td>Total Vencimento Base: 0,00</td>" * 5 + "</tr>")
    pag = f"Total: <strong>{total} </strong> registros" if total is not None else ""
    return (f"<?xml version='1.0' encoding='UTF-8'?><partial-response><changes><update id=\"Formulario:j_idt205\">"
            f"<![CDATA[<table class=\"table ro-tabela-data\"><thead><tr>{''.join(f'<th>{c}</th>' for c in cab)}"
            f"</tr></thead><tbody>{trs}{tot}</tbody></table>{pag}]]></update>"
            f"<update id=\"j_id1:javax.faces.ViewState:0\"><![CDATA[-3:-4]]></update></changes></partial-response>")


VER = ("1/656 - ADOILSON FERREIRA DOS SANTOS", "9/2026", "Normal", "01/01/2021", "12 - VEREADOR", "AGENTE POLÍTICO",
       "30", "0,00", "15.193,35", "15.193,35", "7.351,78", "7.841,57")
PREF = ("1/63416 - KAYO FELYPE NACHTAJLER AMADO", "9/2026", "Normal", "01/01/2021", "102 - PREFEITO MUNICIPAL",
        "AGENTE POLÍTICO", "40", "0,00", "24.426,12", "24.426,12", "6.673,91", "17.752,21")


class TestSaoVicente(unittest.TestCase):
    def test_formulario(self):
        f = sv.ler_formulario(PAGINA)
        self.assertEqual(f["acao"], "/servidor/por-tipo/SERVIDORES;jsessionid=ABC")
        self.assertEqual(f["rotulos"]["MES"], "Formulario:j_idt130")
        self.assertEqual(f["rotulos"]["CARGO"], "Formulario:j_idt185:j_idt187")
        self.assertEqual(f["cargos"]["VEREADOR"], "1272015737")
        self.assertEqual(f["cargos"]["VICE-PREFEITO MUNICIPAL"], "1272011923")
        self.assertEqual((f["lista"], f["filtrar"]), ("Formulario:j_idt185:j_idt192", "Formulario:j_idt185:j_idt195"))
        self.assertEqual(f["cem"], "Formulario:j_idt205:j_idt224:j_idt240")
        self.assertEqual(f["tabela"], "Formulario:j_idt205")
        # opção sem value: vai o texto, como no navegador
        self.assertEqual(f["campos"]["Formulario:j_idt185:j_idt187"], "TODOS OS CARGOS")
        self.assertEqual(f["campos"]["Formulario:j_idt130"], "12")
        self.assertNotIn("Formulario:j_idt185:j_idt192_input", f["campos"])

    def test_linhas(self):
        r = resposta([VER])
        self.assertEqual(sv.viewstate(r), "-3:-4")
        (x,) = sv.ler_linhas(r)
        self.assertEqual((x["nome"], x["cargo"], x["mes"], x["bruto"], x["liquido"]),
                         ("ADOILSON FERREIRA DOS SANTOS", "12 - VEREADOR", "9/2026", "15.193,35", "7.841,57"))

    def test_coletar(self):
        class Falsa:
            def __init__(self):
                self.pedidos = []
                self.cargo = None

            def texto(self, url, form=None, **kw):
                if form is None:
                    return PAGINA
                self.pedidos.append(form)
                src = form["javax.faces.source"]
                if src.endswith("j_idt192"):
                    self.cargo = form["Formulario:j_idt185:j_idt192_input"]
                    return "<partial-response/>"
                if src.endswith("j_idt195"):
                    mes = form["Formulario:j_idt130"]
                    if mes not in ("8", "9"):
                        return resposta([])
                    linhas = {"1272015737": [VER], "1272011921": [PREF]}.get(self.cargo, [])
                    return resposta([tuple(c.replace("9/2026", f"{mes}/2026") for c in l) for l in linhas])
                return resposta([])

        s = Falsa()
        linhas, resumo = sv.coletar({"ibge": "3551009", "uf": "SP", "municipio": "São Vicente", "orgao": "camara",
                                     "link": sv.CONSULTA}, 12, s, hoje=date(2026, 10, 6))
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(sorted(x.competencia for x in linhas), ["2026-08", "2026-09"])
        self.assertEqual({(x.mandato, x.bruto, x.liquido) for x in linhas}, {("vereador", 15193.35, 7841.57)})
        filtro = [p for p in s.pedidos if p["javax.faces.source"].endswith("j_idt195")][0]
        self.assertEqual((filtro["Formulario:j_idt135"], filtro["Formulario:j_idt126"]), ("NORMAL", "2026"))
        self.assertEqual(filtro["javax.faces.ViewState"], "-3:-4")

    def test_mes_com_outro_vinculo_fica_de_fora(self):
        comissao = tuple(c.replace("AGENTE POLÍTICO", "CARGO EM COMISSÃO").replace("ADOILSON", "FULANO") for c in VER)

        class Falsa:
            def texto(self, url, form=None, **kw):
                if form is None:
                    return PAGINA
                return resposta([VER, comissao])

        c = sv.Consulta(Falsa())
        self.assertEqual(c.cargo(2026, 9, "VEREADOR"), [])
        self.assertEqual(c.suspeitos, ["09/2026 VEREADOR (2 linhas, com vínculo CARGO EM COMISSÃO)"])

    def test_mais_registros_que_a_pagina(self):
        class Falsa:
            def texto(self, url, form=None, **kw):
                if form is None:
                    return PAGINA
                return resposta([VER], total=150)

        c = sv.Consulta(Falsa())
        with self.assertRaises(ValueError):
            c.cargo(2026, 9, "VEREADOR")


if __name__ == "__main__":
    unittest.main()
