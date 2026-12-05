"""Robô da GP (gp.srv.br) sem rede: respostas falsas no formato do portal GeneXus."""

import html
import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gp


def pagina(estado: dict, unidades=(("1", "CIDADE"), ("6", "CAMARA CIDADE"))) -> str:
    ug = "".join(f'<option value="./folha_pagamento_v2?{u}">{n}</option>' for u, n in unidades)
    st = html.escape(json.dumps(estado, ensure_ascii=False), quote=False).replace("'", "&#39;")
    return (f'<html><select id="UG" class="x" onchange="">{ug}</select>'
            f"<form><input type=\"hidden\" name=\"GXState\" value='{st}'/></form></html>")


def linha(nome, cargo, prov, desc, liq, det):
    return (f"<tr><td>{nome}</td><td>{cargo}</td><td>   {prov}</td><td>  {desc}</td><td> {liq}</td><td>Exercício</td>"
            f"<td><a href=\"javascript:window.open('folha_pagamento_detalhe_v2?{det}','blank','width=900')\">"
            "<i class=\"fa fa-search\"></i></a></td></tr>")


def grade(*linhas) -> str:
    corpo = "".join(linhas) or '<tr><td colspan="7">NÃO HOUVE NENHUM REGISTRO</td></tr>'
    return ('<table id="example"><thead><tr><th>Nome</th><th>Cargo</th></tr></thead>'
            f"<tbody>{corpo}</tbody></table>")


MESES = {"isset": True, "s": "999", "v": [["999", "12/2026"], ["995", "11/2026"], ["990", "10/2026"],
                                          ["985", "09/2026"]]}


class GpFalso(gp.Gp):
    """Responde como o portal: GET abre a página; POST com E'CONFIRMAR'. devolve a tabela do mês e cargo pedidos."""

    def __init__(self, base, ug, tabelas, detalhes=None):
        super().__init__(base, ug, pausa=0)
        self.tabelas, self.detalhes, self.pedidos = tabelas, detalhes or {}, []

    def chamar(self, url, form=None):
        self.pedidos.append((url, form))
        if "detalhe_v2?" in url:
            tipo = self.detalhes[url.split("?", 1)[1]]
            cap = ("<table><tr><td>Remuneração</td><td>Tipo de Folha</td><td>Valor</td></tr>"
                   f"<tr><td>Proventos</td><td>{tipo}</td><td>1.000,00</td></tr></table>")
            return pagina({"TB_GRID_REMUNERACAO_Caption": cap})
        if form is None:
            return pagina({"vCOMPETENCIA_ID_Values": MESES, "GX_AJAX_KEY": "x", "vUNIDADE_GESTORA_ID": self.ug})
        st = json.loads(form["GXState"])
        assert st["_EventName"] == "E'CONFIRMAR'.", st["_EventName"]
        tab = self.tabelas.get((self.ug, form["vCOMPETENCIA_ID"], form["vSERVIDOR_CARGO_DESC"]), "")
        return pagina(dict(st, TB_GRID_Caption=grade(*([tab] if tab else []))))


ORGAO = {"uf": "MT", "municipio": "Cidade", "ibge": "5100000", "empresa": "outra:gp.srv.br"}


class TestGp(unittest.TestCase):
    def test_camara_vereadores_e_presidente(self):
        o = dict(ORGAO, orgao="camara",
                 link="https://www.gp.srv.br/transparencia_cidade/servlet/contrato_servidor_v3?6")
        t = {("6", "995", "VEREAD"): linha("ANA SILVA", "VEREADOR ", "10.000,00", "2.000,00", "8.000,00", "995,1,2,3")
             + linha("JOAO ASSESSOR", "ASSESSOR DE VEREADOR", "3.000,00", "300,00", "2.700,00", "995,4,5,6"),
             ("6", "995", "PRESIDENTE"): linha("BRUNO LIMA", "PRESIDENTE", "12.000,00", "3.000,00", "9.000,00",
                                               "995,7,8,9"),
             ("6", "990", "VEREAD"): linha("ANA SILVA", "VEREADOR", "10.000,00", "2.000,00", "8.000,00", "990,1,2,3")}
        g = GpFalso("transparencia_cidade", "6", t)
        linhas, resumo = gp.coletar(o, 2, g)
        self.assertEqual([(x.competencia, x.nome, x.mandato, x.cargo, x.bruto, x.liquido) for x in linhas], [
            ("2026-11", "ANA SILVA", "vereador", "VEREADOR", 10000.0, 8000.0),
            ("2026-11", "BRUNO LIMA", "vereador", "PRESIDENTE", 12000.0, 9000.0),
            ("2026-10", "ANA SILVA", "vereador", "VEREADOR", 10000.0, 8000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")   # dezembro ainda vazio: pulado
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        self.assertTrue(all(x.empresa == "gp" for x in linhas))
        self.assertTrue(all("folha_pagamento_v2?6" in x.fonte for x in linhas))

    def test_prefeitura_guarda_a_folha_mensal(self):
        o = dict(ORGAO, orgao="prefeitura",
                 link="https://www.gp.srv.br/transparencia_cidade/servlet/folha_pagamento_v2?1")
        t = {("1", "995", "PREFEIT"): linha("CARLOS PREF", "PREFEITO MUNICIPAL", "20.000,00", "5.000,00", "15.000,00",
                                            "995,10,1,1")
             + linha("CARLOS PREF", "PREFEITO MUNICIPAL", "20.000,00", "5.000,00", "15.000,00", "995,11,1,1")
             + linha("DORA VICE", "VICE-PREFEITO", "10.000,00", "1.000,00", "9.000,00", "995,12,1,1")
             + linha("ELI SEC", "SECRETARIO DO PREFEITO", "8.000,00", "1.000,00", "7.000,00", "995,13,1,1")}
        g = GpFalso("transparencia_cidade", "1", t, {"995,10,1,1": "DÉCIMO TERCEIRO", "995,11,1,1": "FOLHA MENSAL",
                                                 "995,12,1,1": "FOLHA MENSAL"})
        linhas, resumo = gp.coletar(o, 1, g)
        self.assertEqual([(x.nome, x.mandato) for x in linhas], [("CARLOS PREF", "prefeito"),
                                                                  ("DORA VICE", "vice-prefeito")])
        self.assertEqual(resumo["fora"], ["CARLOS PREF 11/2026: DÉCIMO TERCEIRO"])
        # o detalhe só é pedido aos eleitos (o secretário nem é olhado)
        self.assertEqual(sum("detalhe_v2" in u for u, _ in g.pedidos), 3)

    def test_tipo_de_folha(self):
        self.assertEqual(gp.nota_folha(["FOLHA MENSAL"]), 0)
        self.assertEqual(gp.nota_folha(["FOLHA VEREADORES"]), 1)   # Câmara de Alta Floresta
        self.assertEqual(gp.nota_folha(["VERBA INDENIZATÓRIA VERBA INDENIZATORIA"]), 9)
        self.assertEqual(gp.nota_folha(["DÉCIMO TERCEIRO"]), 9)
        self.assertEqual(gp.nota_folha(["FOLHA COMPLEMENTAR"]), 9)
        self.assertEqual(gp.nota_folha(["FOLHA MENSAL 01/2013"]), 0)   # a data não conta como "13"
        self.assertEqual(gp.nota_folha([]), 5)

    def test_quem_so_tem_a_verba_indenizatoria_fica_de_fora(self):
        o = dict(ORGAO, orgao="camara",
                 link="https://www.gp.srv.br/transparencia_cidade/servlet/folha_pagamento_v2?6")
        t = {("6", "995", "VEREAD"): linha("ANA SILVA", "VEREADOR", "8.000,00", "0,00", "8.000,00", "995,1,1,1")
             + linha("ANA SILVA", "VEREADOR", "14.000,00", "3.000,00", "11.000,00", "995,2,1,1")
             + linha("JOSE SO VERBA", "VEREADOR", "8.000,00", "0,00", "8.000,00", "995,3,1,1")
             + linha("LIA FOLHA", "VEREADOR", "14.000,00", "3.000,00", "11.000,00", "995,4,1,1")}
        det = {"995,1,1,1": "VERBA INDENIZATÓRIA 11/2026", "995,2,1,1": "FOLHA MENSAL 11/2026",
               "995,3,1,1": "VERBA INDENIZATÓRIA 11/2026", "995,4,1,1": "FOLHA MENSAL 11/2026"}
        linhas, resumo = gp.coletar(o, 1, GpFalso("transparencia_cidade", "6", t, det))
        self.assertEqual([(x.nome, x.bruto) for x in linhas], [("ANA SILVA", 14000.0), ("LIA FOLHA", 14000.0)])
        self.assertEqual(len(resumo["fora"]), 2)

    def test_link_da_camara_que_aponta_a_prefeitura(self):
        self.assertEqual(gp.escolher_ug({"1": "CIDADE", "2": "PREVI CIDADE", "6": "CAMARA CIDADE"}, "1", "camara"), "6")
        self.assertEqual(gp.escolher_ug({"1": "CIDADE", "6": "CAMARA CIDADE"}, "6", "prefeitura"), "1")
        self.assertEqual(gp.escolher_ug({"1": "CIDADE", "6": "CAMARA CIDADE"}, "6", "camara"), "6")

    def test_mandato_por_orgao(self):
        self.assertEqual(gp.mandato_gp("PRESIDENTE", "camara"), "vereador")
        self.assertEqual(gp.mandato_gp("VICE-PRESIDENTE", "camara"), "vereador")
        self.assertIsNone(gp.mandato_gp("PRESIDENTE", "prefeitura"))
        self.assertIsNone(gp.mandato_gp("PRESIDENTE DE COMISSAO DE LICITACAO", "camara"))
        self.assertIsNone(gp.mandato_gp("VEREADOR", "prefeitura"))   # cada órgão, só os seus mandatos
        self.assertEqual(gp.mandato_gp("AGENTE POLÍTICO (PREFEITO)", "prefeitura"), "prefeito")
        self.assertEqual(gp.mandato_gp("AGENTE POLITICO - VICE PREFEITO", "prefeitura"), "vice-prefeito")

    def test_link_fora_do_padrao(self):
        with self.assertRaises(SemConsulta):
            gp.ler_link("https://outro.site/transparencia")
        self.assertEqual(gp.ler_link("https://gp.srv.br/transparencia_confresa/servlet/folha_pagamento_v2?1"),
                         ("transparencia_confresa", "1"))

    def test_competencias(self):
        st = {"vCOMPETENCIA_ID_Values": json.dumps({"v": [["1", "01/2026"], ["2", "13/2025"], ["3", "12/2025"]]})}
        self.assertEqual(gp.ler_competencias(st), [("1", 2026, 1), ("3", 2025, 12)])

    def test_form_pede_o_cargo(self):
        o = dict(ORGAO, orgao="prefeitura",
                 link="https://www.gp.srv.br/transparencia_cidade/servlet/folha_pagamento_v2?1")
        g = GpFalso("transparencia_cidade", "1", {})
        linhas, resumo = gp.coletar(o, 1, g)
        self.assertEqual(linhas, [])
        posts = [f for _, f in g.pedidos if f]
        self.assertTrue(posts and all(f["vSERVIDOR_CARGO_DESC"] == "PREFEIT" for f in posts))
        self.assertIn("vCOMPETENCIA_ID=999", urllib.parse.urlencode(posts[0]))


if __name__ == "__main__":
    unittest.main()
