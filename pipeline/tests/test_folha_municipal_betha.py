"""Testes do robô betha sem rede: submenus, a "Folha de Pagamento" agrupada e o link de incorporação (07/12/2026)."""

import base64
import unittest

from orcamento_pipeline.folha_municipal.robos import betha


class BethaFalso(betha.Betha):
    """Responde como a API da Betha a partir de uma lista (prefixo do caminho, resposta)."""

    def __init__(self, respostas):
        super().__init__(http=None)
        self.respostas, self.pedidos = respostas, []

    def api(self, portal, caminho, corpo=None):
        self.pedidos.append((caminho, corpo))
        for prefixo, resp in self.respostas:
            if caminho.startswith(prefixo):
                return resp(corpo) if callable(resp) else resp
        raise ConnectionError(f"410 {caminho}")


FILTROS = [{"key": "cargoAtual", "label": "Cargo"}, {"key": "competencia", "label": "Competência"},
           {"key": "nomeServidor", "label": "Nome do servidor"}]
COLUNAS = [{"key": "nomeServidor", "label": "Nome do servidor"}, {"key": "situacao", "label": "Situação"},
           {"key": "valorRemuneracaoBruta", "label": "Remuneração bruta R$"},
           {"key": "valorRemuneracaoLiquida", "label": "Remuneração líquida R$"}]
CAMARA = {"ibge": "4304358", "uf": "RS", "municipio": "Candiota", "orgao": "camara",
          "link": "https://transparencia.betha.cloud/#/abc=="}


def consulta(cid, meses, cargos, busca):
    return [(f"/consulta/{cid}/filtros", FILTROS), (f"/consulta/{cid}/tabular", COLUNAS),
            (f"/busca-textual/{cid}/filtro/competencia/", {"buckets": [{"id": m} for m in meses]}),
            (f"/busca-textual/{cid}/filtro/cargoAtual/", {"buckets": [{"id": c} for c in cargos]}),
            (f"/busca-textual/{cid}?", busca)]


def _busca_com_cargo(corpo):
    hits = [{"sourceAsMap": {"cargoAtual": c, "nomeServidor": "FULANO " + c, "valorRemuneracaoBruta": 5000.0,
                             "valorRemuneracaoLiquida": 4000.0}} for c in corpo["cargoAtual"]]
    return {"totalHits": len(hits), "hits": hits}


class TestMenu(unittest.TestCase):
    def test_consultas_dos_submenus(self):
        # Câmara de Saltinho: "Pessoal" sem consulta própria, as consultas em "Pessoal > Servidores"
        menu = [{"nome": "Pessoal", "consultas": [], "subMenus": [
            {"nome": "Servidores", "consultas": [{"id": 7, "tipo": "CONSULTA_PADRAO",
                                                  "titulo": "Servidores e Remunerações"}], "subMenus": []}]}]
        self.assertEqual([c["id"] for c in betha.consultas_do_menu(menu)], [7])
        b = BethaFalso([("/menu", menu)] + consulta(7, ["11/2026"], ["VEREADOR"], _busca_com_cargo))
        linhas, resumo = betha.coletar(CAMARA, 12, b)
        self.assertEqual(resumo["consulta"], 7)
        self.assertEqual([(x.mandato, x.competencia) for x in linhas], [("vereador", "2026-11")])

    def test_agrupador_so_quando_nao_ha_consulta_comum(self):
        menu = [{"nome": "Servidores", "consultas": [
            {"id": 8, "tipo": "AGRUPADOR", "titulo": "Folha de Pagamento"},
            {"id": 9, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações"}]}]
        b = BethaFalso([("/menu", menu)] + consulta(9, ["11/2026"], ["VEREADOR"], _busca_com_cargo)
                       + consulta(8, ["11/2026"], ["VEREADOR"], _busca_com_cargo))
        self.assertEqual(betha.coletar(CAMARA, 12, b)[1]["consulta"], 9)
        # sem meses na consulta comum (portal novo, vazio), vale a agrupada
        b = BethaFalso([("/menu", menu)] + consulta(9, [], [], _busca_com_cargo)
                       + consulta(8, ["11/2026"], ["VEREADOR"], _busca_com_cargo))
        self.assertEqual(betha.coletar(CAMARA, 12, b)[1]["consulta"], 8)


class TestAgrupadaSemCargoNaLinha(unittest.TestCase):
    def test_pede_um_cargo_por_vez(self):
        # Câmara de Candiota: a busca filtra pelo cargo, mas a linha não traz o campo cargoAtual
        def busca(corpo):
            cargos = corpo["cargoAtual"]
            hits = [{"sourceAsMap": {"nomeServidor": "VEREADOR TESTE " + c, "valorRemuneracaoBruta": 9000.0,
                                     "valorRemuneracaoLiquida": 7000.0}} for c in cargos]
            return {"totalHits": len(hits), "hits": hits}

        menu = [{"nome": "Servidores", "consultas": [{"id": 5, "tipo": "AGRUPADOR", "titulo": "Folha de Pagamento"}]}]
        b = BethaFalso([("/menu", menu)]
                       + consulta(5, ["12/2026", "11/2026"], ["Vereador", "Presidente da Câmara", "Contador"], busca))
        linhas, _ = betha.coletar(CAMARA, 1, b)
        self.assertEqual(sorted(x.cargo for x in linhas), ["Presidente da Câmara", "Vereador"])
        self.assertEqual({(x.competencia, x.bruto, x.liquido) for x in linhas}, {("2026-12", 9000.0, 7000.0)})
        buscas = [c for p, c in b.pedidos if p.startswith("/busca-textual/5?")]
        self.assertEqual(buscas[1:], [{"competencia": ["12/2026"], "cargoAtual": ["Vereador"]},
                                      {"competencia": ["12/2026"], "cargoAtual": ["Presidente da Câmara"]}])


class TestIncorporacao(unittest.TestCase):
    def test_link_de_incorporacao_vira_consulta(self):
        # Prefeitura de Lucas do Rio Verde: o site põe num iframe #/<portal>/incorporacao/NjQ0 (base64 de "644")
        codigo = base64.b64encode(b"644").decode()
        orgao = {"ibge": "5105259", "uf": "MT", "municipio": "Lucas do Rio Verde", "orgao": "prefeitura",
                 "link": f"https://transparencia.betha.cloud/#/abc==/incorporacao/{codigo}"}
        b = BethaFalso([("/menu", [{"nome": "Dados Abertos", "consultas": []}]),
                        ("/incorporacao/644", {"id": 644, "consulta": {"id": 29513, "tipo": "CONSULTA_PADRAO"}})]
                       + consulta(29513, ["11/2026"], ["PREFEITO MUNICIPAL", "VICE-PREFEITO"], _busca_com_cargo))
        linhas, resumo = betha.coletar(orgao, 12, b)
        self.assertEqual(resumo["consulta"], 29513)
        self.assertEqual(sorted(x.mandato for x in linhas), ["prefeito", "vice-prefeito"])

    def test_link_sem_incorporacao(self):
        self.assertIsNone(BethaFalso([]).incorporada("abc==", "https://transparencia.betha.cloud/#/abc==/consulta/1"))


class TestCargoDoVinculo(unittest.TestCase):
    """Câmara de Ribeirão das Neves (consulta 61541, 14/12/2026): sem cargo; o vínculo traz o mandato."""

    FILTROS_V = [{"key": "competencia", "label": "Competência"}, {"key": "nome", "label": "Nome"},
                 {"key": "vinculoEmpregaticio", "label": "Vínculo"}]

    def menu_e_consulta(self, vinculos):
        def busca(corpo):
            hits = [{"sourceAsMap": {"vinculoEmpregaticio": v, "nome": "FULANO " + v, "competencia": "11/2026",
                                     "valorRemuneracaoBruta": 20864.78, "valorRemuneracaoLiquida": 12232.66}}
                    for v in corpo["vinculoEmpregaticio"]]
            return {"totalHits": len(hits), "hits": hits}

        return [("/consulta/61541/filtros", self.FILTROS_V), ("/consulta/61541/tabular", COLUNAS),
                ("/busca-textual/61541/filtro/competencia/", {"buckets": [{"id": "11/2026"}]}),
                ("/busca-textual/61541/filtro/vinculoEmpregaticio/", {"buckets": [{"id": v} for v in vinculos]}),
                ("/busca-textual/61541?", busca)]

    def test_vinculo_vira_cargo(self):
        menu = [{"nome": "Pessoal", "consultas": [
            {"id": 61541, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações CMRN"}]}]
        b = BethaFalso([("/menu", menu)] + self.menu_e_consulta(
            ["Agentes Políticos Legislativo", "Agentes Políticos Legis Pres", "Efetivo", "Comissionado"]))
        linhas, resumo = betha.coletar(dict(CAMARA, link="https://transparencia.betha.cloud/#/abc==/consulta/61541"),
                                       12, b)
        self.assertEqual(resumo["consulta"], 61541)
        self.assertEqual(sorted((x.cargo, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("PRESIDENTE DA CAMARA", "vereador", 20864.78, 12232.66),
                          ("VEREADOR", "vereador", 20864.78, 12232.66)])
        buscas = [c for p, c in b.pedidos if p.startswith("/busca-textual/61541?")]
        self.assertEqual(buscas, [{"competencia": ["11/2026"], "vinculoEmpregaticio": [
            "Agentes Políticos Legislativo", "Agentes Políticos Legis Pres"]}])

    def test_consulta_com_cargo_vem_antes(self):
        # a consulta com cargo continua na frente, mesmo com a do vínculo melhor colocada no menu
        menu = [{"nome": "Pessoal", "consultas": [
            {"id": 61541, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações"},
            {"id": 9, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores Públicos - Remuneração"}]}]
        b = BethaFalso([("/menu", menu)] + self.menu_e_consulta(["Agentes Políticos Legislativo"])
                       + consulta(9, ["11/2026"], ["VEREADOR"], _busca_com_cargo))
        self.assertEqual(betha.coletar(CAMARA, 12, b)[1]["consulta"], 9)

    def test_vinculo_sem_mandato_nao_serve(self):
        menu = [{"nome": "Pessoal", "consultas": [
            {"id": 61541, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações"}]}]
        b = BethaFalso([("/menu", menu)] + self.menu_e_consulta(["Efetivo", "Comissionado"]))
        with self.assertRaises(betha.SemConsulta):
            betha.coletar(CAMARA, 12, b)


class TestMaisDeMilValores(unittest.TestCase):
    def test_junta_max_e_min(self):
        # Prefeitura de Itaguaí (consulta 372146, 14/12/2026): 1.568 cargos; o MAX traz de Z para C e para em 1.000.
        maxi = {"count": 4, "buckets": [{"id": "ZELADOR ESCOLAR"}, {"id": "SUBSECRETARIO DE GOVERNO"}]}
        mini = {"count": 4, "buckets": [{"id": "1105-PREFEITO"}, {"id": "1773-VICE PREFEITO"},
                                        {"id": "SUBSECRETARIO DE GOVERNO"}]}
        b = BethaFalso([("/busca-textual/1/filtro/cargoAtual/MAX", maxi),
                        ("/busca-textual/1/filtro/cargoAtual/MIN", mini)])
        self.assertEqual(b.valores("p", 1, "cargoAtual"),
                         ["ZELADOR ESCOLAR", "SUBSECRETARIO DE GOVERNO", "1105-PREFEITO", "1773-VICE PREFEITO"])

    def test_sem_count_nao_pede_min(self):
        b = BethaFalso([("/busca-textual/1/filtro/cargoAtual/MAX", {"buckets": [{"id": "VEREADOR"}]})])
        self.assertEqual(b.valores("p", 1, "cargoAtual"), ["VEREADOR"])
        self.assertEqual(len(b.pedidos), 1)


if __name__ == "__main__":
    unittest.main()
