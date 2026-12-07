"""Robô da Layout Sistemas sem rede: respostas falsas da API apitransparencia.layoutsistemas.com.br."""

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import layout

ENTIDADES = [
    {"id": 647, "codigo": "116401", "descricao": "PREFEITURA MUNICIPAL DE ARARENDA", "uf": "CE"},
    {"id": 660, "codigo": "128341", "descricao": "MUNICIPIO DE IRACEMA CAMARA MUNICIPAL", "uf": "CE"},
    {"id": 379, "codigo": "128301", "descricao": "PREFEITURA MUNICIPAL DE IRACEMA", "uf": "CE"},
    {"id": 164, "codigo": "142141", "descricao": "CAMARA MUNICIPAL DE SAO GONCALO DO AMARA", "uf": "CE"},
    {"id": 635, "codigo": "142301", "descricao": "PREFEITURA MUNIC SAO JOAO DO JAGUARIBE", "uf": "CE"},
    {"id": 546, "codigo": "145641", "descricao": "CAMARA MUNICIPAL DA VARJOTA", "uf": "CE"},
    {"id": 663, "codigo": "140202", "descricao": "IPM DE QUIXERAMOBIM", "uf": "CE"},
    {"id": 386, "codigo": "671101", "descricao": "PREFEITURA MUNICIPAL DE ITAU", "uf": "RN"},
    {"id": 490, "codigo": "684301", "descricao": "PREFEITURA MUN DE SAO FRANCISCO DO OESTE", "uf": "RN"},
    {"id": 552, "codigo": "451041", "descricao": "CAMARA MUNICIPAL DE PEIXE BOI", "uf": "PA"},
]

FOLHAS = {  # ano → folhas de transparencias/
    2026: [
        {"id": 3, "competencia_display": "Fevereiro / 2026", "tipo_descricao": "Normal", "ativo": True},
        {"id": 4, "competencia_display": "Fevereiro / 2026", "tipo_descricao": "Complementar 1", "ativo": True},
        {"id": 2, "competencia_display": "Janeiro / 2026", "tipo_descricao": "Normal", "ativo": True},
    ],
    2025: [
        {"id": 1, "competencia_display": "Dezembro / 2025", "tipo_descricao": "Normal", "ativo": True},
        {"id": 9, "competencia_display": "Dezembro / 2025", "tipo_descricao": "Décimo Final 1", "ativo": True},
    ],
}


def servidor(i, nome, cargo, bruto, liquido):
    return {"id": i, "nome": nome, "cpf": "***.786.971-**", "vinculo": "CARGO ELETIVO", "cargo": cargo,
            "departamento": "GABINETE DO PREFEITO", "situacao_funcional": "ATIVO", "total_proventos": bruto,
            "liquido": liquido, "salario": "0,00"}


PESSOAS = [
    servidor(10, "ARISTEU ALVES", "PREFEITO MUNICIPAL", "15.000,00", "11.067,38"),
    servidor(11, "EMILY BERNARDINO", "VICE-PREFEITA", "12.000,00", "8.892,38"),
    servidor(12, "JOSE DA SILVA", "SECRETARIO DO PREFEITO", "6.000,00", "5.000,00"),
    servidor(13, "MARIA POLITICA", "AGENTE POLITICO", "5.000,00", "4.000,00"),
]


class ApiFalsa(layout.Layout):
    def __init__(self, sem_folhas=False):
        super().__init__(http=object())
        self.pedidos, self.sem_folhas, self.folhas, self.totais = [], sem_folhas, FOLHAS, {}
        self.vazias = set()

    def api(self, caminho, params=None):
        params = {k: str(v) for k, v in (params or {}).items()}
        self.pedidos.append((caminho, params))
        if caminho == "entidades/":
            return {"next": None, "results": ENTIDADES}
        if caminho == "exercicios/":
            return {"next": None, "results": [{"id": 5, "ano": 2026}, {"id": 6, "ano": 2026}, {"id": 4, "ano": 2025}]}
        if caminho == "transparencias/":
            return {"next": None, "results": [] if self.sem_folhas else self.folhas[int(params["exercicio"])]}
        if caminho == "resumoservidores/":
            if int(params["transparencia"]) in self.vazias:
                return {"next": None, "count": 0, "results": []}
            if "search" not in params:
                return {"next": None, "count": self.totais[int(params["transparencia"])], "results": []}
            trecho = params["search"]
            achados = [p for p in PESSOAS if trecho in p["cargo"] or trecho in p["departamento"]]
            # duas páginas: a primeira com um, a segunda com o resto
            pg = int(params["page"])
            fatia = achados[:1] if pg == 1 else achados[1:]
            return {"next": "x" if pg == 1 and len(achados) > 1 else None, "results": fatia}
        raise AssertionError(caminho)


def orgao(municipio, tipo="prefeitura", uf="CE", link="https://transparencia.layoutsistemas.com.br/servidores/resumo"):
    return {"uf": uf, "municipio": municipio, "orgao": tipo, "ibge": "2301257", "empresa": "outra:layoutsistemas.com.br",
            "link": link}


class TestLayout(unittest.TestCase):
    def setUp(self):
        layout._ENTIDADES = None

    def test_acha_entidade_pelo_codigo_e_pelo_nome(self):
        lista = ENTIDADES
        o = orgao("Ararendá", link="https://transparencia.layoutsistemas.com.br/?codigo_entidade=116401")
        self.assertEqual(layout.achar_entidade(o, lista)["id"], 647)
        self.assertEqual(layout.achar_entidade(orgao("Iracema", "camara"), lista)["id"], 660)
        self.assertEqual(layout.achar_entidade(orgao("Iracema"), lista)["id"], 379)
        self.assertEqual(layout.achar_entidade(orgao("São Gonçalo do Amarante", "camara"), lista)["id"], 164)
        self.assertEqual(layout.achar_entidade(orgao("São João do Jaguaribe"), lista)["id"], 635)
        self.assertEqual(layout.achar_entidade(orgao("Varjota", "camara"), lista)["id"], 546)
        self.assertEqual(layout.achar_entidade(orgao("Itaú", uf="RN"), lista)["id"], 386)
        self.assertEqual(layout.achar_entidade(orgao("São Francisco do Oeste", uf="RN"), lista)["id"], 490)
        self.assertEqual(layout.achar_entidade(orgao("Peixe-Boi", "camara", uf="PA"), lista)["id"], 552)
        with self.assertRaises(SemConsulta):
            layout.achar_entidade(orgao("Quixeramobim", "camara"), lista)  # só há o IPM, não a Câmara
        with self.assertRaises(SemConsulta):
            layout.achar_entidade(orgao("Itaú", uf="CE"), lista)  # mesma cidade em outro estado não serve

    def test_competencia(self):
        self.assertEqual(layout._competencia("Março / 2026"), (2026, 3))
        self.assertEqual(layout._competencia("Outubro/2025"), (2025, 10))
        self.assertIsNone(layout._competencia("13º / 2025"))

    def test_coleta_so_folha_normal_e_so_eleitos(self):
        api = ApiFalsa()
        linhas, resumo = layout.coletar(orgao("Ararendá"), 2, api)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE-PREFEITA")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-01", "2026-02"])
        self.assertEqual(len(linhas), 4)  # prefeito e vice, sem repetir quem aparece em mais de uma busca
        p = next(x for x in linhas if x.mandato == "prefeito" and x.competencia == "2026-02")
        self.assertEqual((p.nome, p.bruto, p.liquido, p.empresa), ("ARISTEU ALVES", 15000.0, 11067.38, "layout"))
        self.assertIn("codigo_entidade=116401", p.fonte)
        folhas = {q[1]["transparencia"] for q in api.pedidos if q[0] == "resumoservidores/"}
        self.assertEqual(folhas, {"3", "2"})  # nem a complementar nem a de 2025 (só 2 meses)
        self.assertFalse(any(hasattr(x, "cpf") for x in linhas))
        anos = [q[1]["exercicio"] for q in api.pedidos if q[0] == "transparencias/"]
        self.assertEqual(anos, ["2026"])  # 2026 já tem os 2 meses; não pede 2025

    def test_doze_meses_atravessa_o_ano(self):
        linhas, resumo = layout.coletar(orgao("Ararendá"), 12, ApiFalsa())
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2025-12", "2026-01", "2026-02"])

    def test_mes_sem_folha_normal_usa_a_maior(self):
        api = ApiFalsa()
        api.folhas = {2026: [
            {"id": 7, "competencia_display": "Maio / 2026", "tipo_descricao": "Complementar 1", "ativo": True},
            {"id": 8, "competencia_display": "Maio / 2026", "tipo_descricao": "Abono 1", "ativo": True},
            {"id": 6, "competencia_display": "Maio / 2026", "tipo_descricao": "Adiantamento Décimo 1", "ativo": True},
            {"id": 5, "competencia_display": "Abril / 2026", "tipo_descricao": "Normal", "ativo": True},
        ], 2025: []}
        api.totais = {7: 90, 8: 2906, 6: 5000}
        self.assertEqual(layout.folhas_do_mes(api, 112, 12), [(2026, 5, 8), (2026, 4, 5)])

    def test_mesa_da_camara(self):
        self.assertEqual(layout.eleito("PRESIDENTE", "VEREADOR", "camara"), "vereador")
        self.assertEqual(layout.eleito("VICE-PRESIDENTE", "AGENTE POLITICO", "camara"), "vereador")
        self.assertEqual(layout.eleito("1º SECRETARIO", "AGENTE POLITICO", "camara"), "vereador")
        self.assertEqual(layout.eleito("VEREADOR (A) SECRETARIO (A)", "AGENTE POLITICO", "camara"), "vereador")
        self.assertIsNone(layout.eleito("TESOUREIRO", "COMISSIONADO", "camara"))
        self.assertIsNone(layout.eleito("SECRETARIA DE GABINETE", "EFETIVO", "camara"))
        self.assertIsNone(layout.eleito("ASSESSOR PARLAMENTAR", "COMISSIONADO", "camara"))
        self.assertIsNone(layout.eleito("SECRETARIO (A)", "AGENTE POLITICO", "prefeitura"))  # secretário municipal
        self.assertEqual(layout.eleito("VICEPREFEITO MUNICIPAL", "CARGO ELETIVO", "prefeitura"), "vice-prefeito")

    def test_mes_com_folha_vazia_nao_conta(self):
        api = ApiFalsa()
        api.vazias = {3, 2}  # 2026 listado no portal, mas sem ninguém
        linhas, resumo = layout.coletar(orgao("Ararendá"), 12, api)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2025-12", 1))
        self.assertEqual({x.competencia for x in linhas}, {"2025-12"})

    def test_sem_folha_e_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            layout.coletar(orgao("Ararendá"), 12, ApiFalsa(sem_folhas=True))


class HttpFechado:
    def chamar(self, url):
        return 400, '{"gestao":"Por favor entrar em contato com o setor de recursos humanos!"}'.encode()


class TestFolhaFechada(unittest.TestCase):
    def test_folha_fechada_pelo_orgao_e_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "recursos humanos"):
            layout.Layout(HttpFechado()).api("resumoservidores/", {"entidade": 674})


if __name__ == "__main__":
    unittest.main()
