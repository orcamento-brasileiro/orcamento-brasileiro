"""Robô da Assesi, sem rede: respostas falsas dos dois modelos de portal (antigo em PHP e novo).

uv run -q python -m unittest tests.test_folha_municipal_assesi
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.robos import assesi


class AssesiFalso(assesi.Assesi):
    """Responde pelo endereço exato; o que não estiver na lista dá 404."""

    def __init__(self, paginas: dict[str, str]):
        super().__init__(http=None)
        self.paginas, self.pedidos = paginas, []

    def pagina(self, url):
        self.pedidos.append(url)
        if url in self.paginas:
            return self.paginas[url]
        raise ConnectionError(f"Assesi {url}: 404")


def _select(nome, opcoes, aspas='"'):
    ops = "".join(f"<option value='{v}'>{r}</option>" for v, r in opcoes)
    return f"<select name={aspas}{nome}{aspas} class='form-control'>{ops}</select>"


# --- modelo antigo ---

ANOS = _select("ANO", [("2025", "2025"), ("2026", "2026")])
MESES_2026 = _select("MES", [("02FN", "FEVEREIRO - FOLHA NORMAL"), ("01FC1", "JANEIRO - FOLHA COMPLEMENTAR"),
                             ("01FN", "JANEIRO - FOLHA NORMAL")])
MESES_2025 = _select("MES", [("12FN", "DEZEMBRO - FOLHA NORMAL"), ("12AD1", "DEZEMBRO - ADIANTAMENTO")])


def _antigo(selects, linhas=(), total=None):
    cab = ["Admissão", "Matrícula", "Funcionário", "Vínculo", "Cargo", "Setor", "Situação", "C.H", "Proventos",
           "Desc. ", "Líq.", "Demissão", "Mais"]
    th = "".join(f"<th><strong>{c}</strong></th>" for c in cab)
    tr = "".join("<tr>" + "".join(f"<td data-title='x'> {c} </td>" for c in x) + "</tr>" for x in linhas)
    n = (len(linhas) or 50) if total is None else total   # a página do mês sem filtro tem gente; o filtro, não sempre
    return (f"<html><form>{selects}<strong class='pull-right'>Foram encontrados {n} registros</strong></form>"
            f"<table class='menu'><tr><td>Menu</td></tr></table>"
            f'<table id="recursoshumanos" class="table"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>')


def _pessoa(nome, cargo, bruto, liquido):
    return ["01/01/2025", "1", nome, "AGENTE POLÍTICO", cargo, "GABINETE", "ATIVO", "200", bruto, "1,00", liquido,
            "- - -", ""]


FUNCOES_2026 = _select("funcao", [("327", "327 - PREFEITO"), ("709", "709 - VICE PREFEITO(A)"),
                                  ("263", "263 - SECRETARIO(A) GAB PREFEITO(A)"), ("100", "100 - PROFESSOR")])
FUNCOES_2025 = _select("funcao", [("032", "032 - PREFEITO")])  # outro ano, outro código
U = "https://www.cidade.ce.gov.br/recursoshumanos.php"

PAGINAS_ANTIGO = {
    U: _antigo(ANOS + MESES_2026),
    f"{U}?ANO=2026": _antigo(ANOS + MESES_2026),
    f"{U}?ANO=2025": _antigo(ANOS + MESES_2025),
    f"{U}?ANO=2026&MES=02FN": _antigo(ANOS + MESES_2026 + FUNCOES_2026),
    f"{U}?ANO=2026&MES=01FN": _antigo(ANOS + MESES_2026 + FUNCOES_2026),
    f"{U}?ANO=2025&MES=12FN": _antigo(ANOS + MESES_2025 + FUNCOES_2025),
    f"{U}?ANO=2026&MES=02FN&funcao=327": _antigo("", [_pessoa("FULANA", "PREFEITO", "20.865,98", "15.320,22")]),
    f"{U}?ANO=2026&MES=02FN&funcao=709": _antigo("", [_pessoa("BELTRANO", "VICE PREFEITO(A)", "13.910,66",
                                                              "10.381,89")]),
    f"{U}?ANO=2026&MES=01FN&funcao=327": _antigo("", [_pessoa("FULANA", "PREFEITO", "20.865,98", "15.320,22")]),
    f"{U}?ANO=2026&MES=01FN&funcao=709": _antigo("", []),
    f"{U}?ANO=2025&MES=12FN&funcao=032": _antigo("", [_pessoa("FULANA", "PREFEITO", "18.000,00", "14.000,00")]),
}


# --- modelo novo ---

N = "https://www.camara.ce.leg.br/recursoshumanos"


def _novo(ano, meses):
    return ("<form id=\"form-filtros-progressivos\" class=\"form\">"
            + _select("ano", [("", "Exercício"), ("2026", "2026"), ("2025", "2025")], "'")
            + _select("mes", meses, "'") + "</form>")


def _historico(meses):
    tr = "".join(f"<tr><td>{m}</td><td>FOLHA NORMAL</td><td>{v}</td><td>{v}</td></tr>" for m, v in meses)
    return ("<h6>Informações pessoais</h6><p>Nome: X</p><p>CPF: ***.000.000-**</p>"
            "<table id='table-0'><tr><td>outra</td></tr></table>"
            "<h3>HISTÓRICO FUNCIONAL</h3><table class='table' id='table-1'><thead><tr><th>Competência</th>"
            "<th>Tipo folha</th><th>Remuneração</th><th>Salário</th></tr></thead>"
            f"<tbody>{tr}<tr><td>Março/2026</td><td>FOLHA COMPLEMENTAR</td><td>1,00</td><td>1,00</td></tr>"
            "</tbody></table>")


def _lista(*pessoas):
    return json.dumps([{"Data admissão": "01/01/2025", "Funcionário": n, "Vinculo": "AGENTE POLITICO", "Cargo": c,
                        "Setor": "VEREADORES", "Matrícula": m, "Data demissão": "- - -"} for n, c, m in pessoas])


MESES_N26 = [("01FN", "JANEIRO - FOLHA NORMAL"), ("02FN", "FEVEREIRO - FOLHA NORMAL"),
             ("03FN", "MARÇO - FOLHA NORMAL")]
PAGINAS_NOVO = {
    N + ".php": _novo(2026, MESES_N26),
    f"{N}?ano=2026": _novo(2026, MESES_N26),
    f"{N}/export?exp=json&ano=2026&mes=03FN": _lista(("ANA", "VEREADOR", "201-7"),
                                                     ("JOAO", "VEREADOR PRESIDENTE", "202"),
                                                     ("MARIA", "ASSESSOR DE VEREADOR", "300")),
    f"{N}/export?exp=json&ano=2026&mes=02FN": _lista(("ANA", "VEREADOR", "201-7"),
                                                     ("JOAO", "VEREADOR PRESIDENTE", "202"),
                                                     ("PEDRO", "VEREADOR", "203")),
    f"{N}/201-7_03_2026_FN_?id_ano=2026": _historico([("Março/2026", "6.950,00"), ("Fevereiro/2026", "6.950,00")]),
    f"{N}/202_03_2026_FN_?id_ano=2026": _historico([("Março/2026", "8.000,00"), ("Fevereiro/2026", "7.500,00")]),
    f"{N}/203_02_2026_FN_?id_ano=2026": _historico([("Fevereiro/2026", "3.475,00")]),
}


class Antigo(unittest.TestCase):
    def setUp(self):
        self.a = AssesiFalso(PAGINAS_ANTIGO)
        self.orgao = {"ibge": "2300200", "uf": "CE", "municipio": "Cidade", "orgao": "prefeitura",
                      "link": "https://www.cidade.ce.gov.br/recursoshumanos.php?id=11220&MES=03FN&ANO=2026",
                      "site": "https://www.cidade.ce.gov.br/"}

    def test_coleta(self):
        linhas, resumo = assesi.coletar(self.orgao, 3, self.a)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertIn("(antigo)", resumo["consulta"])
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO(A)")
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome) for x in linhas),
                         [("2025-12", "prefeito", "FULANA"), ("2026-01", "prefeito", "FULANA"),
                          ("2026-02", "prefeito", "FULANA"), ("2026-02", "vice-prefeito", "BELTRANO")])
        vice = [x for x in linhas if x.mandato == "vice-prefeito"][0]
        self.assertEqual((vice.bruto, vice.liquido, vice.situacao, vice.empresa),
                         (13910.66, 10381.89, "ATIVO", "assesi"))
        dez = [x for x in linhas if x.competencia == "2025-12"][0]
        self.assertEqual((dez.bruto, dez.fonte), (18000.0, f"{U}?ANO=2025&MES=12FN"))

    def test_so_pede_cargos_de_mandato(self):
        assesi.coletar(self.orgao, 1, self.a)
        filtros = [u.split("funcao=")[1] for u in self.a.pedidos if "funcao=" in u]
        self.assertEqual(filtros, ["327", "709"])  # nem secretário do prefeito, nem professor

    def test_meses_vazios(self):
        # Jardim, Ubajara (CE): o portal lista os meses, mas eles não têm ninguém
        p = dict(PAGINAS_ANTIGO)
        for k in [f"{U}?ANO=2026&MES=02FN", f"{U}?ANO=2026&MES=01FN", f"{U}?ANO=2025&MES=12FN"]:
            p[k] = _antigo(ANOS + MESES_2026, total=0)
        with self.assertRaisesRegex(assesi.SemConsulta, "nenhum registro"):
            assesi.coletar(self.orgao, 3, AssesiFalso(p))
        p[f"{U}?ANO=2025&MES=12FN"] = PAGINAS_ANTIGO[f"{U}?ANO=2025&MES=12FN"]   # só o mês mais velho tem gente
        linhas, _ = assesi.coletar(self.orgao, 3, AssesiFalso(p))
        self.assertEqual([x.competencia for x in linhas], ["2025-12"])

    def test_folha_sem_valores(self):
        # Acarape e Altaneira (CE): a tabela e a página da pessoa só mostram nome, cargo e setor
        p = dict(PAGINAS_ANTIGO)
        p[f"{U}?ANO=2026&MES=02FN"] = _antigo(ANOS + MESES_2026 + FUNCOES_2026).replace(
            "<th><strong>Proventos</strong></th><th><strong>Desc. </strong></th><th><strong>Líq.</strong></th>", "")
        with self.assertRaisesRegex(assesi.SemConsulta, "não mostra valores"):
            assesi.coletar(self.orgao, 1, AssesiFalso(p))

    def test_bruto_na_pagina_da_pessoa(self):
        # Alto Santo (CE): a tabela só tem o líquido; o bruto está no link "Mais"
        cab = ["Admissão", "Funcionário", "Vínculo", "Cargo", "Setor", "Situação", "C.H", "Líq.", "Demissão", "Mais"]
        th = "".join(f"<th>{c}</th>" for c in cab)
        tab = (f'<table id="recursoshumanos"><thead><tr>{th}</tr></thead><tbody><tr><td>01/01/2025</td>'
               "<td>FULANA</td><td>ELETIVO</td><td>PREFEITO MUNICIPAL</td><td>GOVERNO</td><td>ATIVA</td><td>40</td>"
               "<td>13.242,38</td><td>- - -</td><td><a href='recursoshumanos.php?id=19-7&amp;MES=02FN&amp;ANO=2026'>"
               "</a></td></tr></tbody></table>")
        p = {U: _antigo(ANOS + MESES_2026), f"{U}?ANO=2026": _antigo(ANOS + MESES_2026),
             f"{U}?ANO=2026&MES=02FN": f"{ANOS}{MESES_2026}{FUNCOES_2026}{tab}",
             f"{U}?ANO=2026&MES=02FN&funcao=327": f"Foram encontrados 1 registros {tab}",
             f"{U}?ANO=2026&MES=02FN&funcao=709": "Foram encontrados 0 registros " + tab.split("<tbody>")[0],
             "https://www.cidade.ce.gov.br/recursoshumanos.php?id=19-7&MES=02FN&ANO=2026":
                 "<p>CPF: ***.000.000-**</p><p>total de Proventos: 18.000,00</p><p>Total Líquido: 13.242,38</p>"}
        linhas, _ = assesi.coletar(self.orgao, 1, AssesiFalso(p))
        self.assertEqual([(x.nome, x.bruto, x.liquido) for x in linhas], [("FULANA", 18000.0, 13242.38)])

    def test_paginacao(self):
        p = dict(PAGINAS_ANTIGO)
        muitos = [_pessoa(f"VEREADOR {i:02d}", "VEREADOR", "5.000,00", "4.000,00") for i in range(32)]
        p[f"{U}?ANO=2026&MES=02FN"] = _antigo(ANOS + MESES_2026 + _select("funcao", [("9", "9 - VEREADOR")]))
        p[f"{U}?ANO=2026&MES=02FN&funcao=9"] = _antigo("", muitos[:30], total=32)
        p[f"{U}?ANO=2026&MES=02FN&funcao=9&pagina=1"] = _antigo("", muitos[30:], total=32)
        linhas, _ = assesi.coletar(self.orgao, 1, AssesiFalso(p))
        self.assertEqual(len(linhas), 32)


class Novo(unittest.TestCase):
    def setUp(self):
        self.a = AssesiFalso(PAGINAS_NOVO)
        # o link do PNTP aponta para a página antiga, que no modelo novo também responde
        self.orgao = {"ibge": "2300606", "uf": "CE", "municipio": "Cidade", "orgao": "camara",
                      "link": "https://www.camara.ce.leg.br/recursoshumanos.php", "site": ""}

    def test_coleta(self):
        linhas, resumo = assesi.coletar(self.orgao, 2, self.a)
        self.assertIn("(novo)", resumo["consulta"])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-03", 2))
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR PRESIDENTE")
        got = sorted((x.competencia, x.nome, x.bruto) for x in linhas)
        self.assertEqual(got, [("2026-02", "ANA", 6950.0), ("2026-02", "JOAO", 7500.0), ("2026-02", "PEDRO", 3475.0),
                               ("2026-03", "ANA", 6950.0), ("2026-03", "JOAO", 8000.0)])
        self.assertTrue(all(x.mandato == "vereador" and x.liquido is None for x in linhas))

    def test_cargo_cortado_pelo_portal(self):
        p = dict(PAGINAS_NOVO)
        p[f"{N}/export?exp=json&ano=2026&mes=03FN"] = _lista(("ANA", "EADOR(A) 111", "201-7"),
                                                             ("JOAO", "EADOR PRESIDENTE 111", "202"),
                                                             ("MARIA", "ESSOR(A) DE IMPRENSA 261", "300"))
        linhas, _ = assesi.coletar(self.orgao, 1, AssesiFalso(p))
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas), [("ANA", "vereador"), ("JOAO", "vereador")])
        self.assertIsNone(assesi.mandato_novo("ESSOR DO VEREADOR"))

    def test_uma_visita_por_pessoa_e_ano(self):
        assesi.coletar(self.orgao, 2, self.a)
        pessoas = [u for u in self.a.pedidos if "_FN_" in u]
        self.assertEqual(len(pessoas), 3)
        self.assertNotIn("300_", " ".join(pessoas))  # assessor de vereador não é eleito

    def test_valores_na_exportacao(self):
        # Câmara de Aiuaba: a lista exportada já traz remuneração e líquido; nada de abrir a página de cada pessoa
        lista = json.loads(_lista(("ANA", "VEREADOR", "201-7")))
        lista[0] |= {"Carga horária": "200", "Remuneração": "10.400,00", "Descontos": "2.667,62", "Liquido": "7.732,38"}
        p = dict(PAGINAS_NOVO)
        p[f"{N}/export?exp=json&ano=2026&mes=03FN"] = json.dumps(lista)
        a = AssesiFalso(p)
        linhas, _ = assesi.coletar(self.orgao, 1, a)
        self.assertEqual([(x.nome, x.bruto, x.liquido) for x in linhas], [("ANA", 10400.0, 7732.38)])
        self.assertFalse([u for u in a.pedidos if "_FN_" in u])

    def test_mes_com_o_mesmo_nome_em_todas_as_linhas(self):
        # Câmara de Mesquita, set/2026: todas as linhas com o mesmo funcionário; o mês não conta e entra o anterior
        p = dict(PAGINAS_NOVO)
        p[f"{N}/export?exp=json&ano=2026&mes=03FN"] = _lista(*[("YURI", "VEREADOR" if i % 2 else "ASSESSOR", str(i))
                                                               for i in range(6)])
        p[f"{N}/export?exp=json&ano=2026&mes=01FN"] = _lista(("ANA", "VEREADOR", "201-7"))
        p[f"{N}/201-7_02_2026_FN_?id_ano=2026"] = _historico([("Fevereiro/2026", "6.950,00"),
                                                              ("Janeiro/2026", "6.950,00")])
        p[f"{N}/202_02_2026_FN_?id_ano=2026"] = _historico([("Fevereiro/2026", "7.500,00")])
        linhas, resumo = assesi.coletar(self.orgao, 2, AssesiFalso(p))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-02", 2))
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-01", "2026-02"])
        self.assertNotIn("YURI", {x.nome for x in linhas})

    def test_exportacao_sem_virgula(self):
        t = '[\n{"Cargo":"VEREADOR","Matrícula":"1"},\n{"Cargo":"VEREADOR","Matrícula":"2"}\n{"Cargo":"X"}\n]'
        self.assertEqual([r["Cargo"] for r in assesi.ler_exportacao(t)], ["VEREADOR", "VEREADOR", "X"])
        with self.assertRaises(assesi.SemConsulta):
            assesi.ler_exportacao("<html>erro</html>")

    def test_historico_ignora_outras_folhas(self):
        h = assesi.historico(_historico([("Março/2026", "6.950,00")]))
        self.assertEqual(h, {(2026, 3): 6950.0})


class Abrir(unittest.TestCase):
    def test_sem_consulta(self):
        orgao = {"uf": "RJ", "municipio": "X", "orgao": "camara", "link": "https://x.rj.leg.br/tag/rh", "site": ""}
        with self.assertRaises(assesi.SemConsulta):
            assesi.coletar(orgao, 1, AssesiFalso({}))

    def test_tenta_o_site_depois_do_link(self):
        orgao = {"uf": "CE", "municipio": "Cidade", "orgao": "prefeitura", "ibge": "",
                 "link": "transparencia.outra.ce.gov.br/rh", "site": "https://www.cidade.ce.gov.br/"}
        self.assertEqual(assesi.raiz(orgao), ["https://transparencia.outra.ce.gov.br", "https://www.cidade.ce.gov.br"])
        linhas, _ = assesi.coletar(orgao, 1, AssesiFalso(PAGINAS_ANTIGO))
        self.assertEqual(len(linhas), 2)


if __name__ == "__main__":
    unittest.main()
