"""Testes do robô da cidade360 (Pronim TB), sem rede: um portal falso que responde como o ASP de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_cidade360
"""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cidade360 as c3

PAGINA = """<html><form id="frmFormulario">
<select name="cmbUnidadeGP" id="cmbUnidadeGP" onchange="consultarDadosCondicao('ConsultarDataGP')">
  <option value="DW_LC131_AP_0">MUNICIPIO DE VIAM&Atilde;O</option>
  <option value="DW_LC131_AP_1">FUNDO DE PREVIDÊNCIA</option>
  <option value="DW_LC131_AP_2">CÂMARA MUNICIPAL DE VIAMÃO</option>
  <option value="DW_LC131_AP_3">ESTAGIARIOS DA CÂMARA MUNICIPAL DE VIAMAO</option>
</select>
<input type="text" name="txtCargoFuncionario" id="txtCargoFuncionario" maxlength="150" /></form></html>"""

CAB = ("<tr><td>Matrícula</td><td>Tipo da Folha</td><td>Nome</td><td>Cargo</td><td>Vínculo Empregatício</td>"
       "<td>Salário Base</td><td>Proventos</td><td>Vantagens</td><td>Vencimentos Totais</td><td>Descontos</td>"
       "<td>Líquido</td></tr>")


def _tr(folha, nome, cargo, vinculo, bruto, liquido):
    return (f"<tr><td>0001 / 1</td><td>{folha}</td><td>{nome}</td><td>{cargo}</td><td>{vinculo}</td>"
            f"<td>R$ {bruto}</td><td>R$ {bruto}</td><td>R$ 0,00</td><td>R$ {bruto}</td><td>R$ 1,00</td>"
            f"<td>R$ {liquido}</td></tr>")


# (entidade, AAAAMM, trecho do cargo) -> linhas da tabela; o trecho é procurado como "contém", igual ao portal.
FOLHA = {
    "DW_LC131_AP_0": [
        ("Folha Mensal", "Rafael Prefeito", "Prefeito", "Eletivo", "23.632,09", "17.325,65"),
        ("13º Salário Adiantamento", "Rafael Prefeito", "Prefeito", "Eletivo", "11.816,04", "9.000,00"),
        ("Folha Mensal", "Marciel Vice", "Vice-prefeito", "Eletivo", "18.191,25", "13.381,04"),
        ("Folha Mensal", "Luiz Chefe", "CHEFE DE GABINETE DO PREFEITO", "Cargo em Comissão", "11.043,74", "8.199,10"),
        ("Folha Mensal", "Marcio Sub", "SUBPREFEITO DE ITAPUA", "Cargo em Comissão", "5.606,93", "4.978,23"),
    ],
    "DW_LC131_AP_2": [
        ("Folha Mensal", f"Vereador {i:02d}", "Vereador", "Eletivo Titular", "17.088,75", "12.581,73")
        for i in range(1, 22)
    ] + [("Folha Mensal", "Ana Presidente", "Vereador Presidente", "Eletivo Titular", "19.000,00", "14.000,00"),
         ("Folha Mensal", "Adiles Assessor", "Assessor de Gabinete I - Cc3", "Comissionado", "8.410,84", "3.815,78")],
}
POR_PAGINA = 15


class PortalFalso(c3.Sessao):
    """Responde como o Pronim TB: a entidade fica na sessão (ConsultarDataGP), a busca é um POST e pagina."""

    def __init__(self, pagina=PAGINA, meses=("20261101", "20261001", "20260901")):
        super().__init__(pausa=0)
        self.pagina, self.lista_meses, self.pedidos = pagina, meses, []
        self.entidade, self.resultado = None, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.endswith("acao.asp") and q.get("acao") == "ConsultarDataGP":
            self.entidade = q["param1"]
            return 200, json.dumps({"Dados": [{"id": m, "text": f"{m[4:6]}/{m[:4]}"} for m in self.lista_meses]})
        if u.path.endswith("acao.asp") and q.get("acao") == "LimparHistoricos":
            return 200, ""
        if form is None and "numpag" not in q:
            return 200, self.pagina
        if form is not None:  # a busca: guarda o resultado na sessão, como o portal
            termo = form["txtCargoFuncionario"].upper()
            self.resultado = [r for r in FOLHA.get(self.entidade, []) if termo in r[2].upper()]
        n = int(q.get("numpag", 1))
        trs = self.resultado[(n - 1) * POR_PAGINA:n * POR_PAGINA]
        mais = len(self.resultado) > n * POR_PAGINA
        prox = f"<a href=\"javascript:location.href='/pronimtb/index.asp?acao=4&item=5&visao=1&numpag={n + 1}';\">" \
               "Próxima página</a>" if mais else ""
        corpo = "".join(_tr(*r) for r in trs) or "<tr><td colspan=11>Não há informações.</td></tr>"
        total = "<tr><td>Totais</td><td></td><td></td><td></td><td></td><td>R$ 1,00</td><td>R$ 1,00</td>" \
                "<td>R$ 0,00</td><td>R$ 1,00</td><td>R$ 1,00</td><td>R$ 1,00</td></tr>"
        return 200, f"<html>{prox}<table><tr><td>Filtros Utilizados</td></tr></table><table>{CAB}{corpo}{total}</table></html>"


ORGAO = {"ibge": "4323002", "uf": "RS", "municipio": "Viamão", "orgao": "prefeitura",
         "link": "https://webapp1-viamao.cidade360.cloud/pronimtb/index.asp?acao=4&item=5"}


def _coletar(orgao, meses=2, portal=None):
    portal = portal or PortalFalso()
    c = c3.Cidade360(c3.app_do_link(orgao["link"]), sessao=portal)
    return (*c3.coletar(orgao, meses, c), portal)


def _buscas(portal):
    return [f["txtCargoFuncionario"] for _, f in portal.pedidos if f and "txtCargoFuncionario" in f]


class Cidade360(unittest.TestCase):
    def test_prefeitura(self):
        linhas, resumo, portal = _coletar(ORGAO)
        self.assertEqual({(l.competencia, l.mandato, l.nome) for l in linhas}, {
            ("2026-11", "prefeito", "Rafael Prefeito"), ("2026-11", "vice-prefeito", "Marciel Vice"),
            ("2026-10", "prefeito", "Rafael Prefeito"), ("2026-10", "vice-prefeito", "Marciel Vice")})
        p = next(l for l in linhas if l.mandato == "prefeito")
        self.assertEqual((p.bruto, p.liquido, p.situacao, p.empresa), (23632.09, 17325.65, "Eletivo", "cidade360"))
        self.assertEqual(p.fonte, "https://webapp1-viamao.cidade360.cloud/pronimtb/index.asp?acao=4&item=5")
        self.assertEqual(resumo, {"consulta": "MUNICIPIO DE VIAMÃO", "meses_publicados": 2, "ultimo_mes": "2026-11",
                                  "cargos": "PREFEITO; VICE-PREFEITO"})
        # Só a entidade da prefeitura e só o trecho de costume: "PREFEIT" achou eleitos, os outros nem se pedem.
        self.assertEqual(_buscas(portal), ["PREFEIT", "PREFEIT"])
        self.assertEqual({f["cmbDataGP"] for _, f in portal.pedidos if f and "cmbDataGP" in f}, {"20261101", "20261001"})

    def test_camara_no_portal_da_prefeitura_e_paginas(self):
        linhas, resumo, _ = _coletar(ORGAO | {"orgao": "camara"}, meses=1)
        self.assertEqual(len(linhas), 22)   # 21 vereadores (duas páginas) + a presidente, sem repetir nem assessor
        self.assertEqual(resumo["consulta"], "CÂMARA MUNICIPAL DE VIAMÃO")
        self.assertIn("VEREADOR PRESIDENTE", resumo["cargos"])
        self.assertTrue(all(l.mandato == "vereador" for l in linhas))

    def test_trechos_de_reserva(self):
        # Câmara em que o cargo é "EDIL": "VEREAD" e "PRESIDENTE" não acham, então tenta os outros trechos.
        FOLHA["DW_EDIL"] = [("Folha Mensal", "Jo Edil", "EDIL", "Eletivo", "9.000,00", "7.000,00")]
        try:
            portal = PortalFalso(pagina=PAGINA.replace("DW_LC131_AP_2", "DW_EDIL"))
            linhas, _, _ = _coletar(ORGAO | {"orgao": "camara"}, meses=2, portal=portal)
        finally:
            del FOLHA["DW_EDIL"]
        self.assertEqual([(l.competencia, l.nome, l.mandato) for l in linhas],
                         [("2026-11", "Jo Edil", "vereador"), ("2026-10", "Jo Edil", "vereador")])
        self.assertEqual(_buscas(portal), ["VEREAD", "PRESIDENTE", "EDIL", "POLITIC", "EDIL"])

    def test_sem_eleitos(self):
        portal = PortalFalso(pagina=PAGINA.replace("DW_LC131_AP_0", "DW_X"))
        linhas, resumo, _ = _coletar(ORGAO, portal=portal)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            _coletar(ORGAO, portal=PortalFalso(pagina="<html>Página inicial</html>"))
        with self.assertRaises(SemConsulta):
            _coletar(ORGAO | {"orgao": "camara"},
                     portal=PortalFalso(pagina=PAGINA.replace("CÂMARA", "AUTARQUIA").replace("ESTAGIARIOS DA ", "")))

    def test_link(self):
        casos = {
            "https://webapp1-viamao.cidade360.cloud/pronimtb/index.asp?acao=4&item=5":
                "https://webapp1-viamao.cidade360.cloud/pronimtb",
            "https://webapp1-areal.cidade360.cloud/pronimtb_cm/index.asp?acao=4&item=3":
                "https://webapp1-areal.cidade360.cloud/pronimtb_cm",
            "https://webapp1-hulhanegra.cidade360.cloud/pronimtb/": "https://webapp1-hulhanegra.cidade360.cloud/pronimtb",
            "https://transparenciabrasil-cidadao.cidade360.cloud/transparenciabrasil-cidadao/olinda/prefeitura/conteudo"
            "?urlMenu=https:%2F%2Fwebapp1-olinda.cidade360.cloud%2Fpronimtb%2Findex.asp%3Facao%3D4%26item%3D5":
                "https://webapp1-olinda.cidade360.cloud/pronimtb",
        }
        for link, app in casos.items():
            self.assertEqual(c3.app_do_link(link), app, link)
        with self.assertRaises(SemConsulta):
            c3.app_do_link("https://transparenciabrasil-cidadao.cidade360.cloud/transparenciabrasil-cidadao/x/camara/")

    def test_pronim_em_dominio_proprio(self):
        # o mesmo Pronim TB no servidor da prefeitura ou da Câmara: guarda o esquema do link
        self.assertEqual(c3.app_do_link("http://transparencia.x.mg.gov.br/pronimtb/index.asp?acao=4&item=3"),
                         "http://transparencia.x.mg.gov.br/pronimtb")
        self.assertEqual(c3.app_do_link("https://portal.camarax.sp.gov.br/PronimTB_CM/"),
                         "https://portal.camarax.sp.gov.br/PronimTB_CM")
        with self.assertRaises(SemConsulta):
            c3.app_do_link("https://www.x.mg.gov.br/transparencia/folha")

    def test_escolher_entidades(self):
        ent = [("A0", "PREFEITURA MUNICIPAL DE X"), ("A1", "FOLHA PAGAMENTO 2"), ("A2", "FUNDO MUNICIPAL DE SAUDE")]
        self.assertEqual(c3.escolher_entidades(ent, "prefeitura", "https://h/pronimtb"), [ent[0]])
        self.assertEqual(c3.escolher_entidades([("A0", "CM DE AREAL")], "camara", "https://h/pronimtb_cm"),
                         [("A0", "CM DE AREAL")])
        self.assertEqual(c3.escolher_entidades([("A0", "PODER LEGISLATIVO")], "camara", "https://h/pronimtb"),
                         [("A0", "PODER LEGISLATIVO")])
        self.assertEqual(c3.escolher_entidades([("A0", "FOLHA PAGAMENTO")], "prefeitura", "https://h/pronimtb"),
                         [("A0", "FOLHA PAGAMENTO")])
        # Teodoro Sampaio (SP): os vereadores ficam numa entidade à parte, "VEREADORES"
        ent = [("A0", "CAMARA"), ("A1", "VEREADORES")]
        self.assertEqual(c3.escolher_entidades(ent, "camara", "https://h/pronimtb"), ent)
        self.assertEqual(c3.escolher_entidades(ent + [("A2", "PREFEITURA DE X")], "prefeitura", "https://h/pronimtb"),
                         [("A2", "PREFEITURA DE X")])
        # "JAGUARÃO" tem "AGUA" e não é a companhia de água; "GENERAL CÂMARA" é o nome da cidade, não a Câmara.
        ent = [("1", "PREFEITURA DE JAGUARÃO"), ("2", "FUNDO DE PREVIDÊNCIA"), ("3", "CÂMARA MUNICIPAL DE JAGUARÃO"),
               ("4", "SERVIÇO MUNICIPAL DE ÁGUA E ESGOTO")]
        self.assertEqual(c3.escolher_entidades(ent, "prefeitura", "https://h/pronimtb", "Jaguarão"), [ent[0]])
        ent = [("1", "PREFEITURA DE GENERAL CÂMARA"), ("2", "CÂMARA DE GENERAL CÂMARA")]
        self.assertEqual(c3.escolher_entidades(ent, "prefeitura", "https://h/pronimtb", "General Câmara"), [ent[0]])
        self.assertEqual(c3.escolher_entidades(ent, "camara", "https://h/pronimtb", "General Câmara"), [ent[1]])


PUBLICACAO = ('<html><script>globalThis["__cidade360Publish"]={"tenantId":"cm-x-cidade360",'
              '"pathBase":"portal-transparencia","restDomain":"https://cm-x.cidade360.cloud/"};</script>'
              '<script src="/portal-transparencia/_astro/page.js"></script></html>')


class NovoFalso(c3.Sessao):
    """O Pronim redireciona para o portal novo, que responde a API REST em JSON."""

    def __init__(self):
        super().__init__(pausa=0)
        self.pedidos = []
        self.servidores = [
            {"nome": "Pedro Presidente", "cargo": "Presidente Camara", "vinculo": "Agente Político",
             "competencia": "2026-11", "vencimentosTotais": 6248.32, "valorLiquido": 5095.17},
            {"nome": "Lindomar Licenca", "cargo": "Vereador", "vinculo": "Agente Político",
             "competencia": "2026-11", "vencimentosTotais": 0.0, "valorLiquido": 0.0},
        ] + [{"nome": f"Vereador {i}", "cargo": "Vereador", "vinculo": "Agente Político", "competencia": "2026-10",
              "vencimentosTotais": 4805.75, "valorLiquido": 4331.45} for i in range(150)]

    def pedir(self, url, form=None, corpo=None):
        self.pedidos.append((url, corpo))
        u = urllib.parse.urlsplit(url)
        if "pronimtb" in u.path:
            return 200, PUBLICACAO
        assert u.netloc == "cm-x.cidade360.cloud" and dict(urllib.parse.parse_qsl(u.query))["tenant"] == "cm-x-cidade360"
        rota = u.path.split("/rest/")[1]
        if rota == "entidades":
            return 200, json.dumps({"dados": [{"valor": "camara-municipal-de-x", "nome": "CAMARA MUNICIPAL DE X"}]})
        if rota == "competencia-padrao":
            return 200, json.dumps({"competencia": "2026-11"})
        if rota == "cargos":
            return 200, json.dumps({"dados": [{"valor": "vereador", "nome": "Vereador"},
                                              {"valor": "presidente-camara", "nome": "Presidente Camara"},
                                              {"valor": "assessor", "nome": "Assessor de Vereador"}]})
        if rota == "servidores-ativos":
            f = {x["id"]: x for x in corpo["filtros"]}
            assert f["cargo"]["valor1"] == "vereador,presidente-camara", f
            assert (f["competencia"]["valor1"], f["competencia"]["valor2"]) == ("2026-10", "2026-11"), f
            i, n = corpo["pagina"] * corpo["limite"], corpo["limite"]
            return 200, json.dumps({"totalRegistros": len(self.servidores), "dados": self.servidores[i:i + n]})
        return 404, ""


class PortalNovo(unittest.TestCase):
    def test_camara(self):
        portal = NovoFalso()
        orgao = ORGAO | {"orgao": "camara", "link": "https://webapp1-x.cidade360.cloud/pronimtb_cm/index.asp?acao=4"}
        linhas, resumo, _ = _coletar(orgao, meses=2, portal=portal)
        self.assertEqual(len(linhas), 152)   # duas páginas de 100
        p = linhas[0]
        self.assertEqual((p.nome, p.mandato, p.competencia, p.bruto, p.liquido, p.situacao),
                         ("Pedro Presidente", "vereador", "2026-11", 6248.32, 5095.17, "Agente Político"))
        self.assertEqual((linhas[1].bruto, linhas[1].liquido), (0.0, 0.0))
        self.assertEqual(p.fonte, "https://cm-x.cidade360.cloud/portal-transparencia/servidores-ativos/")
        self.assertEqual(resumo, {"consulta": "portal novo: CAMARA MUNICIPAL DE X", "meses_publicados": 2,
                                  "ultimo_mes": "2026-11", "cargos": "PRESIDENTE CAMARA; VEREADOR"})

    def test_publicacao(self):
        self.assertEqual(c3.publicacao_do_portal_novo(PUBLICACAO)["tenantId"], "cm-x-cidade360")
        self.assertIsNone(c3.publicacao_do_portal_novo(PAGINA))
        self.assertEqual(c3._mes_menos("2026-03", 11), "2025-04")


PAGINA3 = """<html><form id="frmFormulario">
<select name="cmbUnidadeGP" id="cmbUnidadeGP"><option value="DW_LC131_AP_0">PM ALTO PARAÍSO</option>
<option value="DW_LC131_AP_1">PM ALTO PARAÍSO - ESTAGIÁRIOS</option></select>
<select name="cmbMesInicialGP" id="cmbMesInicialGP"></select>
<input type="text" name="txtNomeFuncionario" id="txtNomeFuncionario" /></form></html>"""

ATIVOS = [  # competência, nome, cargo, bruto, líquido
    ("10/2026", "Luiz Prefeito", "Prefeito", "25.216,98", "10.963,50"),
    ("10/2026", "Aline Assessora", "ASS.JURÍDICO V. D. AO PREFEITO", "12.172,73", "9.017,61"),
    ("10/2026", "Adriana Zeladora", "Zeladora", "2.000,00", "1.800,00"),
    ("09/2026", "Luiz Prefeito", "Prefeito", "23.986,98", "10.963,50"),
    ("09/2026", "Adriana Zeladora", "Zeladora", "2.000,00", "1.800,00"),
]


def _tr3(comp, nome, cargo, bruto, liq):
    balao = (f"<div class='tooltip'>Nome : {nome} Vínculo Empregatício : AGENTE POLITICO Salário Base : R$ 1,00 "
             f"Vencimentos Totais : R$ {bruto} Descontos : R$ 1,00 Líquido : R$ {liq}</div>")
    return (f"<tr><td>{comp}</td><td>{nome}</td><td>0001 / 1</td><td>{cargo}</td><td>GABINETE</td>"
            f"<td>Em atividade</td><td>AGENTE POLITICO</td><td>R$ 1,00 {balao}</td></tr>")


class AtivosFalso(c3.Sessao):
    """Portal sem o item 5: só 'Servidores/Empregados Ativos', que filtra por nome e por ano/mês."""

    def __init__(self):
        super().__init__(pausa=0)
        self.pedidos = []

    def pedir(self, url, form=None, corpo=None):
        self.pedidos.append((url, form))
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if q.get("acao") == "ConsultarDataGP":
            return 200, json.dumps({"Dados": [{"id": "20261001"}, {"id": "20260901"}]})
        if q.get("acao") in ("ConsultarAnosGP", "LimparHistoricos"):
            return 200, "{}"
        if q.get("item") == "5":
            return 200, "<html>sem salários</html>"
        if form is None:
            return 200, PAGINA3
        ini, fim, ano = int(form["cmbMesInicialGP"]), int(form["cmbMesFinalGP"]), form["cmbAnoGP"]
        rs = [r for r in ATIVOS if r[0][3:] == ano and ini <= int(r[0][:2]) <= fim
              and form["txtNomeFuncionario"].upper() in r[1].upper()]
        return 200, "<table><tr><th>Competência</th><th>Nome</th></tr>" + "".join(_tr3(*r) for r in rs) + "</table>"


class ServidoresAtivos(unittest.TestCase):
    def test_prefeitura(self):
        portal = AtivosFalso()
        linhas, resumo, _ = _coletar(ORGAO, meses=2, portal=portal)
        self.assertEqual(sorted((l.competencia, l.nome, l.mandato, l.bruto, l.liquido) for l in linhas),
                         [("2026-09", "Luiz Prefeito", "prefeito", 23986.98, 10963.5),
                          ("2026-10", "Luiz Prefeito", "prefeito", 25216.98, 10963.5)])
        self.assertEqual(resumo["consulta"], "Servidores Ativos: PM ALTO PARAÍSO")
        # a folha inteira só do mês mais novo; depois só pelo nome, o ano de uma vez
        nomes = [f["txtNomeFuncionario"] for _, f in portal.pedidos if f and "txtNomeFuncionario" in f]
        self.assertEqual(nomes, ["", "Luiz Prefeito"])

    def test_item_5_responde_404(self):
        # Echaporã: o Pronim responde 404 ao "Salários por Colaborador" e tem só os "Servidores Ativos"
        class Sem5(AtivosFalso):
            def pedir(self, url, form=None, corpo=None):
                if dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)).get("item") == "5":
                    self.pedidos.append((url, form))
                    return 404, "<html>404 - File or directory not found.</html>"
                return super().pedir(url, form, corpo)

        linhas, resumo, _ = _coletar(ORGAO, meses=2, portal=Sem5())
        self.assertEqual(len(linhas), 2)
        self.assertEqual(resumo["consulta"], "Servidores Ativos: PM ALTO PARAÍSO")


if __name__ == "__main__":
    unittest.main()
