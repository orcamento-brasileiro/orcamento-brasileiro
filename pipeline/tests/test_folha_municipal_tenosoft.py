"""Robô da Tenosoft sem rede: respostas falsas do portal Scriptcase."""

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tenosoft

FILTRO = """<FORM name="F1"><INPUT type="hidden" name="script_case_init" value="77">
<td id="lin1_col1" class="scFilterHeaderFont"><span>{nome}<br>Remuneração nominal</span></td>
<SELECT id="SC_anof2" name="anof2"><OPTION value="2026##@@2026" >2026</OPTION><OPTION value="2025##@@2025" >2025</OPTION></SELECT>
<SELECT id="SC_mesf2" name="mesf2"><OPTION value="2##@@Fevereiro" >Fevereiro</OPTION><OPTION value="1##@@Janeiro" >Janeiro</OPTION></SELECT>
<SELECT id="SC_tipofolha" name="tipofolha"><OPTION value="" >Selecione</OPTION><OPTION value="0##@@Normal" >Normal</OPTION><OPTION value="1##@@13º Salário" >13º Salário</OPTION></SELECT>
<SELECT id="SC_codigocargo" name="codigocargo"><OPTION value="" >Selecione</OPTION>
<OPTION value="00122211##@@00122211 - 122211 ASSESSOR TECNICO DO GABINETE VICE PREFEITO" >00122211 - 122211 ASSESSOR TECNICO DO GABINETE VICE PREFEITO</OPTION>
<OPTION value="00155001##@@00155001 - PREFEITO" >00155001 - PREFEITO</OPTION>
<OPTION value="00124003##@@00124003 - VICE-PREFEITO" >00124003 - VICE-PREFEITO</OPTION>
<OPTION value="0009##@@0009 - AGENTE POLITICO &#040;PREFEITO&#041;" >0009 - AGENTE POLITICO &#040;PREFEITO&#041;</OPTION>
</SELECT></FORM>"""


def grade(linhas, total=None):
    trs = []
    for i, (nome, cargo, bruto, liquido) in enumerate(linhas, 1):
        trs.append(
            f'<TR><TD><span id="id_sc_field_nomeservidor_{i}">{nome}</span></TD>'
            f'<TD><span id="id_sc_field_tipofolha_{i}">Normal</span></TD>'
            f'<TD><span id="id_sc_field_nomecargo_{i}">{cargo}</span></TD>'
            f'<TD><span id="id_sc_field_detalhe_vencimentos_{i}"><a data-chave-servidor="12345678901|1|0009">'
            f'{bruto}</a></span></TD><TD><span id="id_sc_field_valorliquidado_{i}">{liquido}</span></TD></TR>')
    n = len(linhas)
    return "<table>" + "".join(trs) + f"</table> [1 a {n} de {total or n} ]"


class PortalFalso(tenosoft.Tenosoft):
    """Uma prefeitura (entidade 10) e uma Câmara (entidade 11) de Cidade Teste."""

    def __init__(self, pagina_por_pedido=None):
        super().__init__(sessao=object())
        self.entidade, self.filtro, self.pedidos, self.qt = None, {}, [], 20
        self.nomes = {10: "PREFEITURA MUNICIPAL DE CIDADE TESTE", 11: "CÂMARA MUNICIPAL DE CIDADE TESTE"}

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if "transparencia/pe/cidadeteste" in url:
            cartoes = "".join(f'<a class="entidade-card" href="../pt_conexao/pt_conexao.php?appURL=p_index&amp;'
                              f'entidade={e}"><span>{n}</span></a>' for e, n in self.nomes.items())
            return 200, cartoes, url
        if "pt_conexao" in url:
            self.entidade = int(urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["entidade"][0])
            return 200, "<script>document.Fredir.submit();</script>", url
        if form is None:
            return 200, FILTRO.format(nome=self.nomes[self.entidade]), url
        op = form["nmgp_opcao"]
        if op == "ajax_refresh_field":
            assert form["NM_parms_refresh"].startswith("anof2#NMF#2025")
            return 200, json.dumps({"set_option": [{"field": "SC_mesf2", "value": [
                {"opt": f"{m}##@@M{m}", "value": f"M{m}"} for m in (12, 11, 10)]}]}), url
        if op == "busca":
            self.filtro, self.qt = form, 20
            return 200, '<FORM name="form_ok"></FORM><SCRIPT>document.form_ok.submit();</SCRIPT>', url
        if op == "muda_qt_linhas":
            self.qt = int(form["nmgp_quant_linhas"])
        return 200, self.tabela(), url

    def tabela(self):
        f = self.filtro
        assert f["tipofolha"] == "0##@@Normal"
        cargo = f["codigocargo"].split(" - ", 1)[1]
        mes = f["anof2"][:4] + "-" + f["mesf2"].split("##")[0]
        if cargo == "PREFEITO":
            return grade([("FULANO", "PREFEITO", "26.000,00", "19.042,38")])
        if cargo == "VICE-PREFEITO" and mes == "2026-2":
            todas = [(f"VICE {i}", "VICE-PREFEITO", "1.000,00", "900,00") for i in range(25)]
            return grade(todas[:self.qt], total=25)
        return "Nenhum registro"


ORGAO = {"uf": "PE", "municipio": "Cidade Teste", "orgao": "prefeitura", "ibge": "2600000",
         "link": "https://cloud.tenosoft.com.br/portal/fol2_RemuneracaoNominalServidor/"
                 "fol2_RemuneracaoNominalServidor.php", "site": "https://cidadeteste.pe.gov.br/"}


class Tenosoft(unittest.TestCase):
    def test_coleta_meses_cargos_e_paginas(self):
        p = PortalFalso()
        linhas, resumo = tenosoft.coletar(ORGAO, 4, p)
        self.assertEqual(resumo["consulta"], "entidade=10")
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["cargos"], "AGENTE POLITICO (PREFEITO); PREFEITO; VICE-PREFEITO")
        meses = sorted({l.competencia for l in linhas})
        self.assertEqual(meses, ["2025-11", "2025-12", "2026-01", "2026-02"])
        vices = [l for l in linhas if l.mandato == "vice-prefeito"]
        self.assertEqual(len(vices), 25)  # a segunda página veio pelo muda_qt_linhas
        pref = [l for l in linhas if l.nome == "FULANO" and l.competencia == "2026-02"]
        self.assertEqual(pref[0].bruto, 26000.0)
        self.assertEqual(pref[0].liquido, 19042.38)
        self.assertEqual(pref[0].empresa, "tenosoft")
        self.assertIn("entidade=10", pref[0].fonte)
        # nunca pediu o assessor do vice e nunca guardou a chave com CPF
        pedidos_cargo = {f["codigocargo"] for _, f in p.pedidos if f and f.get("nmgp_opcao") == "busca"}
        self.assertFalse(any("ASSESSOR" in c for c in pedidos_cargo))
        self.assertFalse(any("12345678901" in str(v) for l in linhas for v in vars(l).values()))

    def test_camara_pela_lista_da_cidade(self):
        p = PortalFalso()
        orgao = dict(ORGAO, orgao="camara")
        e, _ = p.achar(orgao)
        self.assertEqual(e, 11)

    def test_link_de_outro_orgao(self):
        p = PortalFalso()
        orgao = dict(ORGAO, orgao="camara", link="https://cloud.tenosoft.com.br/portal/p_index/p_index.php?entidade=10")
        with self.assertRaises(SemConsulta):
            p.achar(orgao)

    def test_cargos(self):
        self.assertEqual(tenosoft.nome_do_cargo("00155001 - PREFEITO"), "PREFEITO")
        self.assertEqual(tenosoft.nome_do_cargo("VICE - PREFEITO"), "VICE - PREFEITO")
        self.assertEqual(tenosoft.mandato_do_cargo("VICE - PREFEITO"), "vice-prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("AGENTE POLITICO (PREFEITO)"), "prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("VEREADOR (A) "), "vereador")
        self.assertIsNone(tenosoft.mandato_do_cargo("ASSESSOR TECNICO DO GABINETE VICE PREFEITO"))
        self.assertEqual(tenosoft.mandato_do_cargo("01 VICE PREFEITO(A)"), "vice-prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("AVICE-PREFEITO"), "vice-prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("CVEREADOR"), "vereador")
        self.assertEqual(tenosoft.mandato_do_cargo("001PREFEITO"), "prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("01-VICE PREFEITO"), "vice-prefeito")
        self.assertEqual(tenosoft.mandato_do_cargo("00VICE PREFEITO"), "vice-prefeito")
        self.assertTrue(tenosoft.confere({"municipio": "São Caitano", "orgao": "prefeitura"},
                                         "PREFEITURA MUNICIPAL DE SÃO CAETANO"))
        self.assertTrue(tenosoft.confere({"municipio": "Lagoa de Itaenga", "orgao": "prefeitura"},
                                         "PREFEITURA MUNICIPAL DE LAGOA DO ITAENGA"))
        self.assertFalse(tenosoft.confere({"municipio": "Lagoa do Carro", "orgao": "prefeitura"},
                                          "PREFEITURA MUNICIPAL DE LAGOA DE ITAENGA"))
        self.assertIsNone(tenosoft.mandato_do_cargo("ACHEFE DE GABINETE PREFEITO"))
        self.assertEqual(tenosoft.mandato_do_cargo("PRESIDENTE", camara=True), "vereador")
        self.assertEqual(tenosoft.mandato_do_cargo("1. SECRETARIO", camara=True), "vereador")
        self.assertEqual(tenosoft.mandato_do_cargo("2º VICE-PRESIDENTE", camara=True), "vereador")
        self.assertIsNone(tenosoft.mandato_do_cargo("PRESIDENTE"))
        self.assertIsNone(tenosoft.mandato_do_cargo("SECRETARIO ADMINISTRATIVO", camara=True))
        self.assertIsNone(tenosoft.mandato_do_cargo("SECRETARIO", camara=True))
        self.assertEqual(tenosoft.slug("São Bento do Una"), "saobentodouna")


if __name__ == "__main__":
    unittest.main()
