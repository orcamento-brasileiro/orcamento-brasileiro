"""Robô da JBS Sistemas sem rede: tela e respostas ajax PrimeFaces falsas (nomes inventados)."""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import bssistemas

MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def tela(ug):
    sel = {u: ' selected="selected"' if u == ug else "" for u in ("999999998", "999999999")}
    return f"""<html><form id="j_idt65" method="post">
<select id="j_idt65:j_idt68_input" name="j_idt65:j_idt68_input">
<option value="999999998"{sel["999999998"]}>CAMARA MUNICIPAL DE CIDADE TESTE</option>
<option value="999999999"{sel["999999999"]}>PREFEITURA MUNICIPAL DE CIDADE TESTE</option></select>
<select id="j_idt65:j_idt70_input"><option value="14" selected="selected">2026</option></select>
<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="123:-456" /></form>
<form id="formGastosPessoais" name="formGastosPessoais" method="post" action="/portal-p999-n/execucao/gastos-pessoais/index.xhtml">
<a onclick="window.history.go(-1); return false;" class="btn btn-voltar"><span>Voltar</span></a>
<label>Data Inicial: </label><br /><input id="formGastosPessoais:j_idt114" name="formGastosPessoais:j_idt114" type="text" value="01/10/2026" placeholder="__/__/____" class="ui-inputfield" />
<label>Data Final: </label><br /><input id="formGastosPessoais:j_idt119" name="formGastosPessoais:j_idt119" type="text" value="31/10/2026" placeholder="__/__/____" class="ui-inputfield" />
<button id="formGastosPessoais:j_idt122" name="formGastosPessoais:j_idt122" class="ui-button" onclick="PrimeFaces.ab({{s:&quot;formGastosPessoais:j_idt122&quot;}});return false;" type="submit"><span class="ui-button-icon-left"></span><span class="ui-button-text ui-c">Buscar</span></button>
<button id="formGastosPessoais:j_idt123" name="formGastosPessoais:j_idt123" class="ui-button" type="submit"><span class="ui-button-text ui-c">Limpar</span></button>
</form></html>"""


def tr(i, nome, lotacao, cargo, ref, prov, desc, liq, sit="ATIVO"):
    cels = ["9" + str(i), nome, lotacao, cargo, ref, f"R$ {prov}", f"R$ {desc}", f"R$ {liq}", sit]
    return (f'<tr data-ri="{i}" class="ui-widget-content" role="row">' +
            "".join(f'<td role="gridcell">{c}</td>' for c in cels) + "</tr>")


def folha(ano, mes):
    ref = f"{MESES[mes - 1]} DE {ano}"
    return [tr(0, "FULANO PREFEITO", "Gabinete do Prefeito e Vice", "111250 - PREFEITO", ref, "17.000,00",
               "4.482,62", "12.517,38"),
            tr(1, "BELTRANO VICE", "Gabinete do Prefeito e Vice", "111255 - VICE-PREFEITO", ref, "8.500,00",
               "2.145,12", "6.354,88"),
            tr(2, "CICLANO DA CAMARA", "Camara Municipal", "111255 - VICE-PREFEITO", ref, "5.940,00", "1.085,35",
               "4.854,65"),
            tr(3, "OUTRA PESSOA", "Secretaria de Saude", "411010 - ASSISTENTE DE ADMINISTRAÇÃO", ref, "1.706,00",
               "129,22", "1.576,78")]


def resposta(trs, total=None, pagina=7):
    n = len(trs) if total is None else total
    return ("<?xml version='1.0' encoding='UTF-8'?>\n<partial-response id=\"j_id1\"><changes><update "
            "id=\"formGastosPessoais:dtGastosPessoais\"><![CDATA[<table><tbody>" + "".join(trs[:pagina]) +
            "</tbody></table><script>PrimeFaces.cw(\"DataTable\",\"w\",{paginator:{rows:7,rowCount:%d,page:0}});"
            "</script>]]></update></changes></partial-response>" % n)


class SessaoFalsa:
    """Prefeitura (ug 999999999) com folha de 01/2025 a 10/2026; o filtro fica na sessão, como no JSF."""

    def __init__(self, erro_uma_vez=False):
        self.pedidos, self.periodo, self.ug, self.erro_uma_vez = [], None, None, erro_uma_vez

    def pedir(self, url, form=None, cabecalhos=None, **kw):
        self.pedidos.append((url, form))
        if form is None:
            self.ug = url.split("ug=")[1]
            return 200, "text/html", tela(self.ug).encode()
        assert form["javax.faces.ViewState"] == "123:-456"
        assert cabecalhos and cabecalhos.get("Faces-Request") == "partial/ajax"
        if form["javax.faces.source"] == "formGastosPessoais:j_idt122":
            ini = form["formGastosPessoais:j_idt114"]
            assert ini.startswith("01/")
            self.periodo = (int(ini[6:]), int(ini[3:5]))
            if self.erro_uma_vez:
                self.erro_uma_vez = False
                return 200, "text/xml", b'<?xml version="1.0"?><partial-response id="j_id1"><redirect url="/portal-p999-n/500.xhtml"></redirect></partial-response>'
            trs = folha(*self.periodo) if (2025, 1) <= self.periodo <= (2026, 10) else []
            return 200, "text/xml", resposta(trs).encode()
        assert form["formGastosPessoais:dtGastosPessoais_pagination"] == "true"
        trs = folha(*self.periodo) if (2025, 1) <= self.periodo <= (2026, 10) else []
        return 200, "text/xml", resposta(trs, pagina=int(form["formGastosPessoais:dtGastosPessoais_rows"])).encode()


ORGAO = {"uf": "CE", "municipio": "Cidade Teste", "orgao": "prefeitura", "ibge": "2300000",
         "empresa": "outra:bssistemasweb.com.br",
         "link": "https://bssistemasweb.com.br/portal-p999-n/execucao/gastos-pessoais/?ug=999999999"}


class TestBssistemas(unittest.TestCase):
    def test_portal(self):
        self.assertEqual(bssistemas.portal(ORGAO["link"]), "portal-p999-n")
        self.assertEqual(bssistemas.portal("https://bssistemasweb.com.br/portal-p133-n"), "portal-p133-n")
        self.assertEqual(bssistemas.ug_do_link(ORGAO["link"]), "999999999")
        with self.assertRaises(SemConsulta):
            bssistemas.portal("https://cidadeteste.ce.gov.br/")

    def test_coleta(self):
        s = SessaoFalsa()
        out, resumo = bssistemas.coletar(ORGAO, 12, b=bssistemas.Bssistemas(ORGAO["link"], "prefeitura", s),
                                         hoje=date(2026, 12, 7))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "111250 - PREFEITO; 111255 - VICE-PREFEITO")
        self.assertEqual(len(out), 24)
        self.assertNotIn("CICLANO DA CAMARA", {l.nome for l in out})   # lotação da Câmara fica de fora
        p = next(l for l in out if l.mandato == "prefeito" and l.competencia == "2026-10")
        self.assertEqual((p.nome, p.bruto, p.liquido, p.situacao), ("FULANO PREFEITO", 17000.0, 12517.38, "ATIVO"))
        self.assertEqual(p.fonte, "https://bssistemasweb.com.br/portal-p999-n/execucao/gastos-pessoais/?ug=999999999")
        # todas as linhas numa página só: _rows = rowCount
        pags = [f for _, f in s.pedidos if f and f.get("formGastosPessoais:dtGastosPessoais_rows")]
        self.assertTrue(all(f["formGastosPessoais:dtGastosPessoais_rows"] == "4" for f in pags))
        busca = next(f for _, f in s.pedidos if f and f["javax.faces.source"] == "formGastosPessoais:j_idt122"
                     and f["formGastosPessoais:j_idt114"] == "01/02/2026")
        self.assertEqual(busca["formGastosPessoais:j_idt119"], "28/02/2026")

    def test_erro_de_sessao_tenta_de_novo(self):
        s = SessaoFalsa(erro_uma_vez=True)
        out, resumo = bssistemas.coletar(ORGAO, 1, b=bssistemas.Bssistemas(ORGAO["link"], "prefeitura", s),
                                         hoje=date(2026, 10, 20))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(len(out), 2)

    def test_camara_troca_de_ug(self):
        s = SessaoFalsa()
        b = bssistemas.Bssistemas(ORGAO["link"], "camara", s)
        b.achar()
        self.assertEqual(b.ug, "999999998")
        self.assertEqual(b.tela["entidade"], "CAMARA MUNICIPAL DE CIDADE TESTE")

    def test_sem_filtro_por_data(self):
        class SemFiltro(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                return 200, "text/html", b'<input name="javax.faces.ViewState" value="1:2" /><form id="formGastosPessoais"></form>'
        with self.assertRaisesRegex(SemConsulta, "filtro por data"):
            bssistemas.coletar(ORGAO, 12, b=bssistemas.Bssistemas(ORGAO["link"], "prefeitura", SemFiltro()))

    def test_sem_folha(self):
        class Vazia(SessaoFalsa):
            def pedir(self, url, form=None, cabecalhos=None, **kw):
                if form is None:
                    return super().pedir(url)
                return 200, "text/xml", resposta([]).encode()
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha"):
            bssistemas.coletar(ORGAO, 12, b=bssistemas.Bssistemas(ORGAO["link"], "prefeitura", Vazia()),
                               hoje=date(2026, 12, 7))


if __name__ == "__main__":
    unittest.main()
