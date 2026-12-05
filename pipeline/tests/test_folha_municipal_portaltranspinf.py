"""Testes do robô do portaldatransparencia.inf.br, sem rede: um portal falso com as duas telas de folha.

    uv run -q python -m unittest tests.test_folha_municipal_portaltranspinf
"""

from __future__ import annotations

import unittest
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portaltranspinf as p

BASE = "https://portaldatransparencia.inf.br/teste/transparencia/"
CPF = "11144477735"   # um CPF de exemplo (válido no dígito, de ninguém): não pode aparecer em nenhuma saída


def _select(nome, opcoes):
    ops = "".join(f'<option  value="{v}">{t}</option>' for v, t in opcoes)
    return f'<select name="{nome}" id="{nome}" class="form-control"><option value="">Todos</option>{ops}</select>'


ANOS = [("2026", "2026"), ("2025", "2025")]


def _form_nova(cargos):
    return f"""<html><form action="index.php?link=40" method="post" name="form1" target="_parent">
{_select("cargosfp", cargos)}{_select("mesfp", [(str(i), str(i)) for i in range(1, 13)])}
{_select("anosfp", ANOS)}{_select("tipofolhafp", [("0", "Normal"), ("1", "13º Salário")])}
<input type="text" name="nomefp" id="nomefp"></form></html>"""


def _cartao(nome, cargo, vant, desc, liq, matricula="09"):
    return f"""<div class="panel panel-default" style="border-left-color:#2b4c7e;border-left-width:5px;"><br>
<div class="row">
	<div class="col-md-7"><strong>Nome.:</strong> {nome}</div>
	<div class="col-md-2"><strong>CPF : </strong>111.xxx.xxx-35</div>
	<div class="col-md-2"><strong>Matricula : </strong> {matricula}</div>
</div>
<div class="row">
	<div class="col-md-3"><strong>Data Admissão : </strong> 02/01/2017</div>
	<div class="col-md-6"><strong>Vinculo: </strong> Eletivo</div>
</div>
<div class="row">
	<div class="col-md-6"><strong>Lotação : </strong> 01 GABINETE</div>
	<div class="col-md-6"><strong>Cargo : </strong> {cargo}</div>
</div><br>
<div class="panel-footer"><div class="row"><div class="col-md-2">
      <form action="index.php?link=42" method="post" name="form1" target="_parent">
        <input type="submit" name="button" id="button" value="Mais Detalhes">
        <input name="cpf" type="hidden" id="cpf" value="{CPF}">
        <input name="matricula" type="hidden" id="matricula" value="{matricula}">
      </form>
	</div>
	<div class="col-md-2"><strong>Tipo Folha : </strong> Normal</div>
	<div class="col-md-2"><strong>Vantagem : </strong> {vant}</div>
	<div class="col-md-2"><strong>Descontos : </strong> {desc}</div>
		<div class="col-md-2"><strong>Liquido : </strong> {liq}</div>
</div></div></div>"""


VAZIO = _cartao("", "", "0,00", "0,00", "0,00", matricula="")


def _resposta_nova(cartoes):
    return f'<html>Nova consulta <table id="servidor"><tbody><tr><td>{"".join(cartoes) or VAZIO}</td></tr></tbody></table></html>'


class PortalNovo:
    """Tela nova: código de cargo → cartões por (ano, mês)."""

    CARGOS = [("010001", "01 PREFEITO"), ("010002", "01 VICE-PREFEITO"), ("010390", "01 AGENTE DE CONT PRESIDENTE"),
              ("0051", "SECRETARIO DO PREFEITO")]
    FOLHA = {
        (2026, 10): {"010001": [("ANA", "01 PREFEITO", "18.000,00", "12.193,91", "5.806,09")],
                     "010002": [("BIA", "01 VICE-PREFEITO", "9.000,00", "1.000,00", "8.000,00")]},
        # setembro sem ninguém; agosto só o prefeito, que vem repetido em dois códigos
        (2026, 8): {"010001": [("ANA", "01 PREFEITO", "18.000,00", "2.000,00", "16.000,00")],
                    "010002": [("ANA", "01 PREFEITO", "18.000,00", "2.000,00", "16.000,00")]},
    }

    def __init__(self, ultima=(10, 2026), quebrar=False):
        self.ultima, self.quebrar, self.pedidos = ultima, quebrar, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("link=39"):
            return 200, _form_nova(self.CARGOS)
        if url.endswith("link=40") and form is None:
            u = f"Última Atualização Mês: {self.ultima[0]} Ano: {self.ultima[1]}" if self.ultima else ""
            return 200, f"<html><h4>{u}</h4>Nova consulta</html>"
        if url.endswith("link=40"):
            if self.quebrar:
                return 200, "<html>Unknown column 'sv.ativo' in 'where clause'</html>"
            assert form["tipofolhafp"] == "0"
            pessoas = self.FOLHA.get((int(form["anosfp"]), int(form["mesfp"])), {}).get(form["cargosfp"], [])
            return 200, _resposta_nova([_cartao(*x) for x in pessoas])
        return 404, ""


def _lista_antiga(pessoas, ano, mes):
    linhas = "".join(f"""<tr>
          <td>Prefeitura Municipal</td>
          <td>{nome}</td>
          <td>01/01/2021</td>
          <td>Eletivo</td>
          <td>PREFEITO/VICE-PREFEITO - ELETIVO</td>
          <td>{cargo}</td>
          <td>40</td>
          <td>{mat}</td>
          <td><form action="index.php?link=44" method="post" name="form1" target="_parent">
            <input type="submit" name="button" id="button" value="detalhes" class="btn btn-primary btn-xs">
            <input name="ung_codigo" type="hidden" id="ung_codigo" value="12226197000160">
            <input name="ano" type="hidden" id="ano" value="{ano}">
            <input name="cpf" type="hidden" id="cpf" value="{CPF}">
            <input name="matricula" type="hidden" id="matricula" value="{mat}">
            <input name="mes" type="hidden" id="mes" value="{mes}">
          </form></td>
        </tr>""" for nome, cargo, mat in pessoas)
    if not pessoas:
        return "<html>Nova consulta Nenhuma informação encontrada conforme seus critérios.</html>"
    return f"<html>Nova consulta <table><thead><tr><td>Unidade Gestora</td></tr></thead><tbody>{linhas}</tbody></table></html>"


def _detalhe(proventos, descontos):
    def linhas(itens):
        return "".join(f"<tr><td>000000000000001</td><td>{d}</td><td>{v}</td></tr>" for d, v in itens)
    return f"""<html>CPF: 111.xxx.xxx-35
<div class="alert alert-success"><strong>VENCIMENTOS / PROVENTOS</strong></div>
<table><thead><tr><th>Código</th><th>Descrição</th><th>Valor (R$)</th></tr></thead>
<tbody>{linhas(proventos)}<tr><td class="alert"></td><td></td><td></td></tr></tbody></table>
<div class="alert alert-danger"><strong>DESCONTOS</strong></div>
<table><tbody>{linhas(descontos)}<tr><td></td><td></td><td></td></tr><tr></tr></tbody></table></html>"""


class PortalAntigo:
    """Tela antiga (Inhapi): a nova dá erro de SQL; a lista por cargo e o detalhe por pessoa."""

    CARGOS = [("000000000000054", "PREFEITO"), ("0054", "PREFEITO"), ("000000000000059", "VICE-PREFEITO"),
              ("0253", "CHEFE DE SEÇÃO DE ARTICULAÇAO POLITICA")]
    FOLHA = {(2026, 2): {"000000000000054": [("LUIZ", "PREFEITO", "3146")], "0054": [("LUIZ", "PREFEITO", "3146")]},
             (2026, 1): {"0054": [("LUIZ", "PREFEITO", "3146")]}}
    DETALHE = {(2026, 2): ([("SALARIO BASE", "24000.00")], [("EMPRESTIMO", "9579.14"), ("INSS", "988.07")]),
               (2026, 1): ([("SALARIO BASE", "24000.00"), ("13 SALARIO", "1000.50")], [("INSS", "988.07")])}

    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("link=36") and form is None:
            return 200, (f'<html><form action="index.php?link=35" method="post">{_select("cargossr", self.CARGOS)}'
                         f'{_select("anosr", ANOS)}</form></html>')
        if url.endswith("link=39"):
            return 200, "<html>Cargos Todos</html>"   # a tela nova existe, mas sem nenhum cargo
        if url.endswith("link=35"):
            ano, mes = int(form["anosr"]), int(form["messr"])
            return 200, _lista_antiga(self.FOLHA.get((ano, mes), {}).get(form["cargossr"], []), ano, mes)
        if url.endswith("link=44"):
            assert form["cpf"] == CPF and form["button"] == "detalhes"   # o botão manda os campos da linha
            return 200, _detalhe(*self.DETALHE[(int(form["ano"]), int(form["mes"]))])
        return 404, ""


ORGAO = {"ibge": "2600807", "uf": "PE", "municipio": "Altinho", "orgao": "prefeitura",
         "link": BASE + "index.php?link=40"}


class TestLer(unittest.TestCase):
    def test_link(self):
        self.assertEqual(p.ler_link("https://portaldatransparencia.inf.br/inhapi/transparencia/index.php?link=36"),
                         "https://portaldatransparencia.inf.br/inhapi/transparencia/")
        with self.assertRaises(SemConsulta):
            p.ler_link("https://outro.com.br/inhapi/transparencia/")
        with self.assertRaises(SemConsulta):
            p.ler_link("https://portaldatransparencia.inf.br/")
        # o mesmo sistema num domínio do órgão, na raiz (Câmara do Cabo de Santo Agostinho)
        self.assertEqual(p.ler_link("https://transparencia.cabodesantoagostinho.pe.leg.br/index.php?link=83"),
                         "https://transparencia.cabodesantoagostinho.pe.leg.br/")

    def test_numeros_e_cargos(self):
        self.assertEqual(p._num("20.800,00"), 20800.0)
        self.assertEqual(p._num("24000.00"), 24000.0)
        self.assertEqual(p._num("0,00"), 0.0)
        self.assertIsNone(p._num(""))
        self.assertEqual(p._mandato("01 PREFEITO"), "prefeito")
        self.assertEqual(p._mandato("VICE-PREFEITO....."), "vice-prefeito")
        self.assertIsNone(p._mandato("01 AGENTE DE CONT PRESIDENTE"))
        self.assertIsNone(p._mandato("CHEFE GABINETE DO PREFEITO CC - 2 - 0305"))

    def test_cartoes_sem_cpf(self):
        c = p._cartoes(_resposta_nova([_cartao("ANA", "01 PREFEITO", "18.000,00", "12.193,91", "5.806,09")]))
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["nome"], c[0]["cargo"], c[0]["bruto"], c[0]["liquido"], c[0]["vinculo"]),
                         ("ANA", "01 PREFEITO", 18000.0, 5806.09, "Eletivo"))
        self.assertNotIn(CPF, repr(c))
        self.assertNotIn("111.", repr(c))
        self.assertEqual(p._cartoes(_resposta_nova([])), [])   # o cartão vazio de "ninguém"


class TestTelaNova(unittest.TestCase):
    def test_coleta(self):
        portal = PortalNovo()
        tela = p.abrir(ORGAO["link"], portal)
        self.assertIsInstance(tela, p.TelaNova)
        self.assertEqual(tela.codigos, ["010001", "010002"])   # só os cargos de mandato
        linhas, resumo = p.coletar(ORGAO, 2, tela=tela, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")       # começa na "Última Atualização", não em dezembro
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["consulta"], BASE + "index.php?link=39")
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            ("2026-10", "prefeito", "ANA", 18000.0, 5806.09),
            ("2026-10", "vice-prefeito", "BIA", 9000.0, 8000.0),
            ("2026-08", "prefeito", "ANA", 18000.0, 16000.0)])   # sem repetir a ANA do outro código
        self.assertEqual(resumo["cargos"], "01 PREFEITO; 01 VICE-PREFEITO")
        self.assertNotIn(CPF, repr([asdict(x) for x in linhas]))
        meses = {(f["anosfp"], f["mesfp"]) for u, f in portal.pedidos if f}
        self.assertNotIn(("2026", "12"), meses)

    def test_sem_ultima_atualizacao_comeca_hoje(self):
        linhas, resumo = p.coletar(ORGAO, 1, tela=p.abrir(ORGAO["link"], PortalNovo(ultima=None)),
                                   hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_tela_quebrada_e_erro(self):
        with self.assertRaises(ConnectionError):
            p.coletar(ORGAO, 1, tela=p.abrir(ORGAO["link"], PortalNovo(quebrar=True)), hoje=date(2026, 12, 5))


class TestTelaAntiga(unittest.TestCase):
    def test_coleta(self):
        portal = PortalAntigo()
        orgao = ORGAO | {"municipio": "Inhapi", "uf": "AL", "link": BASE + "index.php?link=36"}
        tela = p.abrir(orgao["link"], portal)
        self.assertIsInstance(tela, p.TelaAntiga)
        linhas, resumo = p.coletar(orgao, 12, tela=tela, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido, x.situacao) for x in linhas], [
            ("2026-02", "prefeito", "LUIZ", "PREFEITO", 24000.0, 13432.79, "Eletivo"),
            ("2026-01", "prefeito", "LUIZ", "PREFEITO", 25000.5, 24012.43, "Eletivo")])
        self.assertEqual(sum(1 for u, f in portal.pedidos if u.endswith("link=44")), 2)   # um detalhe por pessoa e mês
        self.assertNotIn(CPF, repr([asdict(x) for x in linhas]) + repr(resumo))

    def test_link_da_tela_nova_cai_na_antiga(self):
        # o PNTP aponta a tela nova (link=40), mas ela não tem cargos: o robô tenta a antiga (link=36)
        self.assertIsInstance(p.abrir(BASE + "index.php?link=40", PortalAntigo()), p.TelaAntiga)

    def test_sem_consulta(self):
        class Nada:
            def pedir(self, url, form=None):
                return 200, "<html>Página inicial</html>"
        with self.assertRaises(SemConsulta):
            p.abrir(BASE + "index.php?link=40", Nada())


if __name__ == "__main__":
    unittest.main()
