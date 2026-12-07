"""Robô do transparencia.net.br sem rede: respostas falsas da API do portal."""

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparencianet as tn


def pessoa(i, nome, cargo, bruto, liquido, vinculo="Agente Politico", tipo="Normal"):
    return {"id": i, "matricula": "123", "nome": nome, "dataadmissao": "01/01/2025", "tipovinculo": vinculo,
            "cargo": cargo, "lotacao": "GABINETE", "base": bruto, "bruto": f"{bruto:.2f}",
            "desconto": f"{bruto - liquido:.2f}", "liquido": f"{liquido:.2f}", "tipofolha": tipo}


FOLHA = [pessoa(1, "ANA PREFEITA", "PREFEITO /", 15000, 12000),
         pessoa(2, "BETO VICE", "VICE-PREFEITO /", 7500, 6000),
         pessoa(3, "CARLA SECRETARIA", "SECRETARIA PARTICULAR DO PREFEITO CC-5 /", 3000, 2700, "Comissionado"),
         pessoa(4, "DUDA SECRETARIO", "SECRETARIO DE SAUDE /", 6000, 5000),
         pessoa(5, "ANA PREFEITA", "PREFEITO /", 15000, 12000, tipo="Decimo Terceiro"),
         pessoa(6, "EDU GARI", "GARI /", 1621, 1500, "Efetivo")]

ENTIDADES = {
    "1575": {"id": 1575, "nome": "Prefeitura Municipal de Manoel Vitorino", "uf": "BA", "govnet": None,
             "central": False, "modulos": {"pessoal": True}},
    "2032": {"id": 2032, "nome": "Câmara Municipal de Ribeira do Amparo", "uf": "BA", "govnet": "2926509",
             "central": False, "modulos": {"pessoal": True}},
    "821": {"id": 821, "nome": "Prefeitura Municipal de Normandia", "uf": "BA", "govnet": "1400407",
            "central": False, "modulos": {"pessoal": False}},
}


class ApiFalsa(tn.TransparenciaNet):
    """Manoel Vitorino: folha de 12/2025 para trás, sem 10/2025; nada em 2026."""

    def __init__(self, ultimo=(2025, 12), vazios=((2025, 10),), so13=()):
        super().__init__(http=object())
        self.ultimo, self.vazios, self.so13, self.pedidos = ultimo, set(vazios), set(so13), []

    def json(self, caminho, corpo=None):
        self.pedidos.append((caminho, corpo))
        if caminho == "/entidade/list":
            return {"data": list(ENTIDADES.values())}
        if caminho.startswith("/entidade/"):
            n = caminho.rsplit("/", 1)[1]
            return {"entidade": ENTIDADES.get(n), "orgaos": []}
        assert caminho.endswith("/folha/list"), caminho
        v = corpo["values"]
        mes = (v["folha.ano"], v["folha.competencia"])
        if mes > self.ultimo or mes in self.vazios:
            return {"data": [], "totalRecords": 0}
        rows = [r for r in FOLHA if r["tipofolha"] != "Normal"] if mes in self.so13 else FOLHA
        if "folha.cargo" in v:
            rows = [r for r in rows if v["folha.cargo"] in r["cargo"].upper()]
        if "folha.tipovinculo" in v:
            rows = [r for r in rows if v["folha.tipovinculo"] in r["tipovinculo"].upper()]
        ini = (v["page"] - 1) * v["rowsPerPage"]
        return {"data": rows[ini:ini + v["rowsPerPage"]], "totalRecords": len(rows)}


MANOEL = {"uf": "BA", "municipio": "Manoel Vitorino", "orgao": "prefeitura", "ibge": "2920403",
          "empresa": "outra:transparencia.net.br", "link": "https://transparencia.net.br/portal/1575/pessoal/folha"}
RIBEIRA = {"uf": "BA", "municipio": "Ribeira do Amparo", "orgao": "camara", "ibge": "2926509",
           "empresa": "outra:transparencia.net.br",
           "link": "https://www.transparencia.net.br/portal/2926509/pessoal/folha"}


class TestTransparenciaNet(unittest.TestCase):
    def setUp(self):
        tn._lista = None

    @mock.patch.object(tn, "date")
    def test_coleta_prefeito_e_vice_da_folha_normal(self, d):
        d.today.return_value = date(2026, 12, 5)
        api = ApiFalsa()
        linhas, resumo = tn.coletar(MANOEL, 3, api)
        self.assertEqual(resumo["consulta"], "1575")
        self.assertEqual(resumo["ultimo_mes"], "2025-12")   # 2026 vazio: procura para trás
        self.assertEqual(resumo["meses_publicados"], 2)     # 12 e 11/2025; 10/2025 vazio
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual(sorted((x.competencia, x.mandato) for x in linhas),
                         [(c, m) for c in ("2025-11", "2025-12") for m in ("prefeito", "vice-prefeito")])
        ana = next(x for x in linhas if x.nome == "ANA PREFEITA" and x.competencia == "2025-12")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         (15000.0, 12000.0, "Agente Politico", "transparencianet"))
        self.assertEqual(ana.fonte, "https://www.transparencia.net.br/portal/1575/pessoal/folha")
        self.assertEqual(ana.ibge, 2920403)
        # nada além de nome, cargo, vínculo e valores
        self.assertFalse({"matricula", "dataadmissao", "lotacao"} & set(vars(ana)))
        # só pede a folha filtrada por cargo ou vínculo, nunca a folha inteira com muitas linhas
        folhas = [c["values"] for p, c in api.pedidos if p.endswith("/folha/list")]
        self.assertTrue(all(v["rowsPerPage"] == 1 or "folha.cargo" in v or "folha.tipovinculo" in v
                            for v in folhas))
        self.assertTrue(all(v["orgao"] == "1575" and v["consolidado"] is False for v in folhas))

    @mock.patch.object(tn, "date")
    def test_ultimo_mes_so_com_13o_fica_de_fora(self, d):
        d.today.return_value = date(2026, 12, 5)
        api = ApiFalsa(ultimo=(2026, 12), vazios=(), so13=((2026, 12),))
        linhas, resumo = tn.coletar(MANOEL, 2, api)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-10", "2026-11"])

    def test_paginas(self):
        api = ApiFalsa()
        rows = api.folha("1575", {"orgao": "1575"}, 2025, 12, por_pagina=2)
        self.assertEqual(len(rows), len(FOLHA))

    def test_link_com_codigo_ibge_acha_pela_lista(self):
        numero, d = tn.achar_entidade(ApiFalsa(), RIBEIRA)
        self.assertEqual((numero, d["entidade"]["nome"]), ("2032", "Câmara Municipal de Ribeira do Amparo"))

    def test_entidade_de_outro_orgao_nao_vale(self):
        o = MANOEL | {"orgao": "camara"}
        with self.assertRaisesRegex(SemConsulta, "nenhuma entidade"):
            tn.achar_entidade(ApiFalsa(), o)

    def test_modulo_de_pessoal_desligado(self):
        o = {"uf": "RR", "municipio": "Normandia", "orgao": "prefeitura", "ibge": "1400407",
             "link": "https://transparencia.net.br/portal/821/pessoal/folha"}
        with self.assertRaisesRegex(SemConsulta, "desligado"):
            tn.coletar(o, 1, ApiFalsa())

    def test_confere(self):
        # UF errada na entidade (Normandia é RR), mas o IBGE bate
        self.assertTrue(tn.confere(ENTIDADES["821"], {"municipio": "Normandia", "orgao": "prefeitura",
                                                      "ibge": "1400407", "uf": "RR"}))
        # sem IBGE na entidade: vale o nome da cidade
        self.assertTrue(tn.confere(ENTIDADES["1575"], MANOEL))
        self.assertFalse(tn.confere(ENTIDADES["1575"], MANOEL | {"municipio": "Tanque Novo", "ibge": "2931053"}))
        self.assertTrue(tn.confere({"nome": "CÂMARA MUNICIPAL DE BURITIRAMA", "govnet": ""},
                                   {"municipio": "Buritirama", "orgao": "camara", "ibge": "2904753"}))
        self.assertFalse(tn.confere({"nome": "Fundo Municipal de Saúde de Tanque Novo", "govnet": "2931053"},
                                    {"municipio": "Tanque Novo", "orgao": "prefeitura", "ibge": "2931053"}))

    def test_cargo_e_folha_mensal(self):
        self.assertEqual(tn._cargo("VEREADOR PRESIDENTE /"), "VEREADOR PRESIDENTE")
        self.assertEqual(tn._cargo("SECRETARIO DE FINANÇAS  /"), "SECRETARIO DE FINANÇAS")
        self.assertTrue(tn._mensal({"tipofolha": "Normal"}))
        self.assertFalse(tn._mensal({"tipofolha": "Adiantamento Ferias"}))
        self.assertEqual(tn.numero_do_link("https://transparencia.net.br/portal/5/pessoal/folha"), "5")


if __name__ == "__main__":
    unittest.main()
