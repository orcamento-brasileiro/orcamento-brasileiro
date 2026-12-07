"""Robô da Digifred sem rede: respostas falsas do portal."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import digifred

PASTA = "https://sim.digifred.net.br/cmteste/camara/camara/"

FILTRO = """<form method="post" action="{pasta}quadro_salario_servidores">
<select title="Ano" name="filtroAno" id="filtroAno"><option value="2026"  selected="selected">2026</option>
<option value="2025" >2025</option></select>
<select title="Mes" name="filtroMes" id="filtroMes"><option value="1" >Janeiro</option><option value="2" >Fevereiro</option>
<option value="3"  selected="selected">Mar&ccedil;o</option><option value="13" >13&ordm; Sal&aacute;rio</option></select>
<input title="Nome" name="filtroNome" type="text" id="filtroNome" value="" />
<select title="Cargo" name="filtroCargo" id="filtroCargo"><option value="" >Selecione</option>
<option value="7" >ASSESSOR DE GABINETE DO PREFEITO</option>
<option value="61" >Presidente da C\xe2mara</option>
<option value="39" >Vereador</option>
<option value="143" >P. Do Leg No Cargo de Prefeito</option>
<option value="62" >SUB-PREFEITO</option></select></form>"""

# pessoas por (ano, mês, cargo); o mês 3 de 2026 ainda não tem folha
PESSOAS = {
    (2026, 2, "39"): [(101, 0, "ANA SOUZA"), (102, 1, "BRUNO LIMA")],
    (2026, 2, "61"): [(103, 2, "CARLA DIAS")],
    (2026, 1, "39"): [(101, 0, "ANA SOUZA"), (102, 1, "BRUNO LIMA"), (102, 1, "BRUNO LIMA")],
    (2025, 12, "39"): [(101, 0, "ANA SOUZA")],
}
CARGO = {101: "Vereador", 102: "Vereador", 103: "Presidente da C\xe2mara"}


def lista(pasta, pessoas):
    linhas = "".join(f'<tr><td><a href="{pasta}quadro_salario_servidores_step3/{c}/{n}">{nome}</a></td>'
                     f'<td> 01/01/2025</td></tr>' for c, n, nome in pessoas)
    return f'<table id="quadrosalario"><tr><td><a href="{pasta}quadro_salario_servidores_step2/39">Vereador</a></td>' \
           f'</tr>{linhas}</table>'


def detalhe(cargo, nome, mes, ano, bruto, liquido):
    return f"""<div class="corpoCentroTitulo">Detalhes do servidor - Compet\xeancia {mes:02d}/{ano} </div>
<table><tr><td width="17%" >Cargo:</td><td>{cargo}</td></tr>
<tr><td>Compet\xeancia/Ano:</td><td>{mes:02d}/{ano}</td></tr>
<tr><td>Nome completo:</td><td>{nome}</td></tr></table>
<table><tr><td>Valor do sal\xe1rio base:</td><td>5.000,00</td></tr>
<tr><td>Valor do sal\xe1rio bruto:</td><td>{bruto}</td></tr>
<tr><td>Valor do sal\xe1rio l\xedquido * :</td><td>{liquido}                </td></tr></table>"""


class PortalFalso(digifred.Digifred):
    def __init__(self, filtro=FILTRO):
        super().__init__(sessao=object())
        self.filtro, self.sessao_mes, self.pedidos = filtro, None, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url == PASTA + "quadro_salario_servidores":
            if form is None:
                return 200, self.filtro.format(pasta=PASTA)
            ano, mes = int(form["filtroAno"]), int(form["filtroMes"])
            self.sessao_mes = (ano, mes)
            return 200, lista(PASTA, PESSOAS.get((ano, mes, form["filtroCargo"]), []))
        if "_step3/" in url:
            codigo = int(url.split("/")[-2])
            ano, mes = self.sessao_mes
            return 200, detalhe(CARGO[codigo], f"NOME {codigo}", mes, ano, "5.422,94", "4.703,21")
        return 404, ""


ORGAO = {"ibge": "4300000", "uf": "RS", "municipio": "Cidade Teste", "orgao": "camara",
         "empresa": "outra:digifred.net.br", "link": PASTA + "quadro_salario_servidores_step3/633/1", "site": ""}


class TestDigifred(unittest.TestCase):
    def test_base_de_qualquer_link(self):
        self.assertEqual(digifred.base(ORGAO), PASTA)
        o = ORGAO | {"link": "https://sim.digifred.net.br/rondaalta/contas/relatorios/quadro_salarios"}
        self.assertEqual(digifred.base(o), "https://sim.digifred.net.br/rondaalta/contas/relatorios/")
        with self.assertRaises(SemConsulta):
            digifred.base(ORGAO | {"link": "https://outro.site/folha"})

    def test_base_de_outra_pagina_do_orgao(self):
        # Iraí: a página inicial da Câmara; Saldanha Marinho: o Portal do Servidor; Alpestre: o do RPPS.
        o = ORGAO | {"link": "https://sim.digifred.net.br/cmirai/camara/camara"}
        self.assertEqual(digifred.base(o), "https://sim.digifred.net.br/cmirai/camara/camara/")
        o = ORGAO | {"orgao": "prefeitura", "link": "https://sim.digifred.net.br/saldanha/servidor/servidor"}
        self.assertEqual(digifred.base(o), "https://sim.digifred.net.br/saldanha/contas/relatorios/")
        o = ORGAO | {"orgao": "prefeitura", "link": "https://sim.digifred.net.br/rppsalpestre/servidor/servidor/"}
        self.assertEqual(digifred.base(o), "https://sim.digifred.net.br/alpestre/contas/relatorios/")
        # Só o domínio, sem a pasta do órgão: sem consulta
        o = ORGAO | {"link": "https://sim.digifred.net.br/"}
        with self.assertRaises(SemConsulta):
            digifred.base(o)

    def test_mandatos(self):
        self.assertEqual(digifred.mandato_do_cargo("P. Do Leg No Cargo de Prefeito"), "prefeito")
        self.assertEqual(digifred.mandato_do_cargo("PRESIDENTE DA C\xc2MARA"), "vereador")
        self.assertEqual(digifred.mandato_do_cargo("VEREADORES"), "vereador")
        self.assertEqual(digifred.mandato_do_cargo("PREFEITO(A) EM EXERCICIO"), "prefeito")
        self.assertIsNone(digifred.mandato_do_cargo("SUB-PREFEITO"))
        self.assertIsNone(digifred.mandato_do_cargo("ASSESSOR DE GABINETE DO PREFEITO"))

    def test_detalhe(self):
        r = digifred.detalhe(detalhe("PREFEITO", "FULANO", 11, 2026, "25.001,59", "18.318,53"))
        self.assertEqual(r, {"cargo": "PREFEITO", "nome": "FULANO", "competencia": "2026-11", "situacao": "",
                             "bruto": 25001.59, "liquido": 18318.53})
        pagina = detalhe("VEREADOR", "B", 10, 2026, "7.957,59", "7.616,24").replace(
            "<tr><td>Valor do sal\xe1rio base", "<tr><td>Situa\xe7\xe3o:</td><td>Rescindido</td></tr><tr><td>Valor do sal\xe1rio base")
        self.assertEqual(digifred.detalhe(pagina)["situacao"], "Rescindido")

    def test_coletar(self):
        p = PortalFalso()
        linhas, resumo = digifred.coletar(ORGAO, 3, p)
        # março vazio fica de fora; contam fevereiro, janeiro e dezembro
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "P. Do Leg No Cargo de Prefeito; Presidente da C\xe2mara; Vereador")
        por_mes = {}
        for l in linhas:
            por_mes.setdefault(l.competencia, []).append(l)
        self.assertEqual(sorted(por_mes), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(len(por_mes["2026-02"]), 3)
        self.assertEqual(len(por_mes["2026-01"]), 2)   # o link repetido conta uma vez
        l = next(x for x in linhas if x.nome == "NOME 103")
        self.assertEqual((l.mandato, l.cargo, l.bruto, l.liquido, l.empresa),
                         ("vereador", "Presidente da C\xe2mara", 5422.94, 4703.21, "digifred"))
        self.assertEqual(l.fonte, PASTA + "quadro_salario_servidores")
        # só cargos de mandato são pedidos, e nunca o 13º
        cargos = {f["filtroCargo"] for _, f in p.pedidos if f}
        self.assertEqual(cargos, {"39", "61", "143"})
        self.assertNotIn("13", {f["filtroMes"] for _, f in p.pedidos if f})
        # para em dezembro: novembro não é pedido
        self.assertNotIn(("2025", "11"), {(f["filtroAno"], f["filtroMes"]) for _, f in p.pedidos if f})

    def test_sem_cargo_de_mandato(self):
        filtro = FILTRO.replace("Presidente da C\xe2mara", "MOTORISTA").replace(">Vereador<", ">GARI<") \
            .replace("P. Do Leg No Cargo de Prefeito", "VIGIA")
        linhas, resumo = digifred.coletar(ORGAO, 3, PortalFalso(filtro))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 0)

    def test_sem_filtro(self):
        with self.assertRaises(SemConsulta):
            digifred.coletar(ORGAO, 3, PortalFalso("<html>manutenção</html>"))


if __name__ == "__main__":
    unittest.main()
