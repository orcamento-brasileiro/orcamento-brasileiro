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
        # Só a entidade da prefeitura; no mês seguinte, só o trecho que achou eleitos.
        buscas = [f["txtCargoFuncionario"] for _, f in portal.pedidos if f and "txtCargoFuncionario" in f]
        self.assertEqual(buscas.count("PREFEIT"), 2)
        self.assertEqual(len(buscas), len(c3.BUSCA_CARGOS) + 1)
        self.assertEqual({f["cmbDataGP"] for _, f in portal.pedidos if f and "cmbDataGP" in f}, {"20261101", "20261001"})

    def test_camara_no_portal_da_prefeitura_e_paginas(self):
        linhas, resumo, _ = _coletar(ORGAO | {"orgao": "camara"}, meses=1)
        self.assertEqual(len(linhas), 22)   # 21 vereadores (duas páginas) + a presidente, sem repetir nem assessor
        self.assertEqual(resumo["consulta"], "CÂMARA MUNICIPAL DE VIAMÃO")
        self.assertIn("VEREADOR PRESIDENTE", resumo["cargos"])
        self.assertTrue(all(l.mandato == "vereador" for l in linhas))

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

    def test_escolher_entidades(self):
        ent = [("A0", "PREFEITURA MUNICIPAL DE X"), ("A1", "FOLHA PAGAMENTO 2"), ("A2", "FUNDO MUNICIPAL DE SAUDE")]
        self.assertEqual(c3.escolher_entidades(ent, "prefeitura", "https://h/pronimtb"), [ent[0]])
        self.assertEqual(c3.escolher_entidades([("A0", "CM DE AREAL")], "camara", "https://h/pronimtb_cm"),
                         [("A0", "CM DE AREAL")])
        self.assertEqual(c3.escolher_entidades([("A0", "PODER LEGISLATIVO")], "camara", "https://h/pronimtb"),
                         [("A0", "PODER LEGISLATIVO")])
        self.assertEqual(c3.escolher_entidades([("A0", "FOLHA PAGAMENTO")], "prefeitura", "https://h/pronimtb"),
                         [("A0", "FOLHA PAGAMENTO")])


if __name__ == "__main__":
    unittest.main()
