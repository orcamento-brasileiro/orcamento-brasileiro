"""Testes do robô do Transparência Fácil (folha_municipal/robos/transparenciafacil.py), sem rede: uma API falsa que
responde como a de transparenciafacil.com.br (DataTables com busca por trecho em qualquer coluna).

    uv run -q python -m unittest tests.test_folha_municipal_transparenciafacil
"""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparenciafacil as tf

# (competência) -> [(nome, unidade, cargo, vínculo, tipo da folha, proventos, líquido)]
CAMARA = {
    "07/2026": [("Ana", "Corpo Legislativo", "Vereador", "Mandato Eletivo Vereadores", "Adiantamento De 13 Salario",
                 "R$ 3.000,00", "R$ 3.000,00")],
    "06/2026": [("Ana", "Corpo Legislativo", "Vereador", "Mandato Eletivo Vereadores", "Folha Do Mes",
                 "R$ 6.234,00", "R$ 5.088,14"),
                ("Bia", "Corpo Legislativo", "Presidente Da Camara", "Presidente Da Camara", "Folha Do Mes",
                 "R$ 8.000,00", "R$ 6.100,00"),
                ("Caio", "Gabinete Do Vereador", "Assessor Parlamentar", "Cargo Comissao", "Folha Do Mes",
                 "R$ 2.000,00", "R$ 1.800,00")],
    "13/2025": [("Ana", "Corpo Legislativo", "Vereador", "Mandato Eletivo Vereadores", "Folha De 13 Salario",
                 "R$ 6.234,00", "R$ 6.234,00")],
    "05/2026": [("Ana", "Corpo Legislativo", "Vereador", "Mandato Eletivo Vereadores", "Folha Do Mes",
                 "R$ 6.234,00", "R$ 5.000,00")],
}
PREFEITURA = {
    "06/2026": [("Eva", "Saude", "Professor", "", "Folha Do Mes", "R$ 1,00", "R$ 1,00")],   # mês em carga
    "05/2026": [("Eva", "Gabinete Do Prefeito", "Prefeito Municipal", "Mandato Eletivo Prefeito", "Folha Do Mes",
                 "R$ 17.964,00", "R$ 13.792,01"),
                ("Fabio", "Gabinete Do Prefeito", "Medico", "Mandato Eletivo Vice-prefeito", "Folha Do Mes",
                 "R$ 6.500,00", "R$ 5.218,57"),
                ("Gil", "Conselho Tutelar", "Conselheiro Tutelar", "Mandato Eletivo", "Folha Do Mes",
                 "R$ 3.000,00", "R$ 2.700,00"),
                ("Hugo", "Gabinete Do Prefeito", "Chefe De Gabinete", "Cargo Comissao- Rec Amplo", "Folha Do Mes",
                 "R$ 4.000,00", "R$ 3.500,00"),
                ("Vera", "Corpo Legislativo", "Vereador", "Mandato Eletivo Vereadores", "Folha Do Mes",
                 "R$ 1.000,00", "R$ 900,00")]
    + [(f"Serv{i:03d}", "Gabinete Do Prefeito", "Auxiliar", "Efetivo", "Folha Do Mes", "R$ 1,00", "R$ 1,00")
       for i in range(130)],
}


class HttpFalso:
    """Faz o papel do `comum.Http`: guarda os pedidos e responde pelo método da API."""

    def __init__(self, folhas, competencias=None, db="0137701"):
        self.folhas, self.db, self.pedidos = folhas, db, []
        self.comps = competencias if competencias is not None else list(folhas)

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        assert url.startswith("https://www.transparenciafacil.com.br/api/servidor/")
        assert q["databaseId"] == self.db
        metodo = u.path.rsplit("/", 1)[-1]
        if metodo == "ServidorGetCompetencia":
            # como o portal com `Accept: application/json`: o JSON vem dentro de uma string JSON
            return 200, json.dumps(json.dumps([{"id": c, "nome": c} for c in self.comps])).encode()
        if metodo == "ServidorGetNomeGrid":
            p = corpo["parameters"]
            assert p["columns"] and p["order"], "sem columns/order o servidor dá 400"
            busca = p["search"]["value"].upper()
            todas = [(i, r) for i, r in enumerate(self.folhas.get(corpo["competencia"], []))
                     if any(busca in str(c).upper() for c in r[:5])]
            pagina = todas[p["start"]:p["start"] + p["length"]]
            dados = [{"cdContraCheque": f"{corpo['competencia']}|{i}", "matricula": str(i), "nmServidor": r[0] + " ",
                      "nmUnidade": r[1] + " ", "nmCargo": r[2] + " ", "nmVinculo": r[3] + " ",
                      "nmTpFolha": r[4] + " ", "vlLiquido": r[6], "nmCompetencia": corpo["competencia"]}
                     for i, r in pagina]
            return 200, json.dumps({"draw": 1, "recordsTotal": len(dados), "recordsFiltered": len(todas),
                                    "data": dados}).encode()
        if metodo == "ServidorDetalhes":
            comp, i = q["cdContraCheque"].split("|")
            r = self.folhas[comp][int(i)]
            return 200, json.dumps({"cdContraCheque": q["cdContraCheque"], "nmServidor": r[0] + " ",
                                    "nuCPF": "***.123.456-**", "dtNascimento": "01/01/1970",
                                    "nmFuncao": r[2] + " ", "nmCompetencia": comp, "nuProventos": r[5],
                                    "nuValorLiquido": r[6], "lstItens": []}).encode()
        return 404, b"nao achou"


def _orgao(orgao, link):
    return {"uf": "MG", "municipio": "Teste", "orgao": orgao, "ibge": "3100000", "link": link,
            "empresa": "outra:transparenciafacil.com.br"}


class TesteLink(unittest.TestCase):
    def test_codigo_do_orgao(self):
        self.assertEqual(tf.database_do_link("https://www.transparenciafacil.com.br/servidores-por-nomes/0137701"),
                         "0137701")
        self.assertEqual(tf.database_do_link("https://www.transparenciafacil.com.br/servidores-por-nomes/0184302"
                                             "#openfilter"), "0184302")
        self.assertEqual(tf.database_do_link("https://www.transparenciafacil.com.br/detalhe-do-servidor/0147001"
                                             "?cd=1202604109&competencia=04%2F2026"), "0147001")
        with self.assertRaises(SemConsulta):
            tf.database_do_link("https://www.exemplo.mg.gov.br/servidores-por-nomes")
        with self.assertRaises(SemConsulta):
            tf.database_do_link("https://www.transparenciafacil.com.br/")


class TesteEleito(unittest.TestCase):
    def test_pelo_cargo_e_pelo_vinculo(self):
        self.assertEqual(tf.eleito_tf("Prefeito Municipal", "Mandato Eletivo Prefeito"), "prefeito")
        self.assertEqual(tf.eleito_tf("Vice-prefeito", ""), "vice-prefeito")
        self.assertEqual(tf.eleito_tf("Medico", "Mandato Eletivo Vice-prefeito"), "vice-prefeito")
        self.assertEqual(tf.eleito_tf("Presidente Da Camara", "Presidente Da Camara"), "vereador")
        self.assertEqual(tf.eleito_tf("Vereador Presidente Da Camara", ""), "vereador")
        self.assertIsNone(tf.eleito_tf("Conselheiro Tutelar", "Mandato Eletivo"))
        self.assertIsNone(tf.eleito_tf("Chefe De Gabinete", "Cargo Comissao- Rec Amplo"))
        self.assertIsNone(tf.eleito_tf("Assessor Parlamentar", "Cargo Comissao"))


class TesteColetar(unittest.TestCase):
    def test_camara(self):
        h = HttpFalso(CAMARA, ["07/2026", "06/2026", "13/2025", "05/2026"])
        linhas, resumo = tf.coletar(_orgao("camara", "https://www.transparenciafacil.com.br/servidores-por-nomes/"
                                                     "0137701"), 12, tf.Portal("0137701", h))
        vistos = sorted((ln.competencia, ln.nome, ln.mandato, ln.bruto, ln.liquido) for ln in linhas)
        self.assertEqual(vistos, [("2026-05", "Ana", "vereador", 6234.0, 5000.0),
                                  ("2026-06", "Ana", "vereador", 6234.0, 5088.14),
                                  ("2026-06", "Bia", "vereador", 8000.0, 6100.0)])
        self.assertTrue(all(ln.situacao == "Folha Do Mes" for ln in linhas))
        self.assertEqual(resumo["ultimo_mes"], "2026-06")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("Adiantamento De 13 Salario 1", resumo["consulta"])
        self.assertIn("07/2026", resumo["consulta"])
        self.assertIn("Presidente Da Camara", resumo["cargos"])
        ana = next(ln for ln in linhas if ln.competencia == "2026-06" and ln.nome == "Ana")
        self.assertEqual(ana.fonte, "https://www.transparenciafacil.com.br/detalhe-do-servidor/0137701"
                                    "?cd=06/2026%7C0&competencia=06%2F2026")
        self.assertEqual(ana.empresa, "transparenciafacil")
        # o 13º ("13/2025") nem é pedido
        self.assertFalse(any(c and c.get("competencia") == "13/2025" for _, c in h.pedidos))

    def test_prefeitura_mes_em_carga_e_paginas(self):
        h = HttpFalso(PREFEITURA, ["06/2026", "05/2026"], db="0160502")
        linhas, resumo = tf.coletar(_orgao("prefeitura", "https://www.transparenciafacil.com.br/detalhe-do-servidor/"
                                                         "0160502?cd=1&competencia=04%2F2026"), 12,
                                    tf.Portal("0160502", h))
        vistos = sorted((ln.nome, ln.mandato, ln.cargo, ln.bruto) for ln in linhas)
        self.assertEqual(vistos, [("Eva", "prefeito", "Prefeito Municipal", 17964.0),
                                  ("Fabio", "vice-prefeito", "Medico", 6500.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-05")
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertIn("Medico (vínculo Mandato Eletivo Vice-prefeito)", resumo["cargos"])
        # "PREFEIT" acha mais de 100 pessoas pelo nome da unidade: a busca passa da primeira página
        inicios = {c["parameters"]["start"] for _, c in h.pedidos if c and "parameters" in c}
        self.assertIn(100, inicios)
        # só se pede o detalhe de quem é eleito
        detalhes = [u for u, _ in h.pedidos if "ServidorDetalhes" in u]
        self.assertEqual(len(detalhes), 2)

    def test_nao_guarda_cpf_nem_nascimento(self):
        h = HttpFalso(PREFEITURA, ["05/2026"], db="0160502")
        d = tf.Portal("0160502", h).detalhe("05/2026|0")
        self.assertNotIn("nuCPF", d)
        self.assertNotIn("dtNascimento", d)
        linhas, _ = tf.coletar(_orgao("prefeitura", "https://www.transparenciafacil.com.br/servidores-por-nomes/"
                                                    "0160502"), 12, tf.Portal("0160502", h))
        texto = json.dumps([ln.__dict__ for ln in linhas])
        self.assertNotIn("123.456", texto)
        self.assertNotIn("1970", texto)

    def test_sem_folha(self):
        h = HttpFalso({}, ["00/0000"], db="0169601")
        with self.assertRaises(SemConsulta):
            tf.coletar(_orgao("prefeitura", "https://www.transparenciafacil.com.br/servidores-por-nomes/0169601"),
                       12, tf.Portal("0169601", h))

    def test_limite_de_meses(self):
        folhas = {f"{m:02d}/2025": CAMARA["05/2026"] for m in range(12, 0, -1)}
        h = HttpFalso(folhas)
        linhas, resumo = tf.coletar(_orgao("camara", "https://www.transparenciafacil.com.br/servidores-por-nomes/"
                                                     "0137701"), 3, tf.Portal("0137701", h))
        self.assertEqual(sorted({ln.competencia for ln in linhas}), ["2025-10", "2025-11", "2025-12"])
        self.assertEqual(resumo["meses_publicados"], 3)


if __name__ == "__main__":
    unittest.main()
