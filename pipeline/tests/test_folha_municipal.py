"""Testes da folha municipal (folha_municipal/), sem rede: quem é eleito pelo cargo, a empresa pelo link e o robô da
Betha com respostas gravadas.

    uv run python -m unittest tests.test_folha_municipal
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.robos import betha
from orcamento_pipeline.folha_municipal.comum import mandato
from orcamento_pipeline.folha_municipal.mapa import _tipo_e_cidade, empresa_do_link


class Mandato(unittest.TestCase):
    def test_eleitos(self):
        casos = {
            "PREFEITO": "prefeito", "PREFEITO MUNICIPAL": "prefeito", "PREFEITO - 174": "prefeito",
            "PREFEITO(A)": "prefeito", "PREFEITA MUNICIPAL": "prefeito", "PREFEITO EM EXERCÍCIO": "prefeito",
            "VICE - PREFEITO": "vice-prefeito", "VICE PREFEITO - 110": "vice-prefeito", "VICE-PREFEITA": "vice-prefeito",
            "VEREADOR": "vereador", "VEREADORES": "vereador", "VEREADORA": "vereador",
            "VEREADOR - PRESIDENTE - MANDATO 2025/2028": "vereador", "PRESIDENTE DA CÂMARA": "vereador",
            # com o código do cargo na frente (Betha, Núcleo Gov e outros)
            "1 - PREFEITO MUNICIPAL": "prefeito", "27-11-PREFEITO(A)": "prefeito", "4800 - PREFEITO": "prefeito",
            "28-12-VICE-PREFEITO": "vice-prefeito", "2-1246 - VICE-PREFEITO MUNICIPAL": "vice-prefeito",
            "0175 - VICE-PREFEITO": "vice-prefeito", "98  VICEPREFEITO": "vice-prefeito", "26-VEREADOR": "vereador",
            "90-90 - Vereador": "vereador", "2 - VEREADOR (A)": "vereador", "1-1008 - Vereador": "vereador",
        }
        for cargo, esperado in casos.items():
            self.assertEqual(mandato(cargo), esperado, cargo)

    def test_nao_eleitos(self):
        for cargo in ["SECRETARIO DO PREFEITO", "CHEFE DE GABINETE DO PREFEITO", "ASSESSOR PARLAMENTAR",
                      "ASSESSOR DE VEREADOR", "MOTORISTA DO VICE-PREFEITO", "SECRETARIO MUNICIPAL - 3",
                      "GABINETE DO VICE - PREFEITO", "PRESIDENTE DE COMISSAO DE LICITACAO",
                      "4-CC 02 - Sub-Prefeito", "80 - CH GABINETE PREFEITO", "2-63 - DIRETOR PRESIDENTE DO ANDRADAS PREV",
                      "124-1201-MOTORISTA DO GABINETE DO PREFEITO", "87 - SUB-PREFEITO", "2-3055 - SECRET. ADM. CAMARA"]:
            self.assertIsNone(mandato(cargo), cargo)


class Mapa(unittest.TestCase):
    def test_empresa_do_link(self):
        casos = {
            "https://transparencia.betha.cloud/#/wqB5jmaM9gOqTR6Nwhpxgw==/consulta/73207": "betha",
            "https://camarafeijo.megasofttransparencia.com.br/orgaos-e-servidores/servidor?ano=2026": "megasoft",
            "http://200.1.2.3:8079/transparencia/": "fiorilli",
            "https://brusque.atende.net/transparencia/": "ipm",
            "https://xapuri.ac.leg.br/transparencia/remuneracao/": "site-camara",
            "https://transparencia.riobranco.ac.gov.br/servidor/": "site-proprio",
            "https://drive.google.com/file/d/abc": "print",
            "https://transparencia.fatorsistemas.com.br/x": "fator",
            "https://portal.algumaempresa.com.br/folha": "outra:algumaempresa.com.br",
            None: "sem-link",
        }
        for link, esperado in casos.items():
            self.assertEqual(empresa_do_link(link), esperado, link)

    def test_tipo_e_cidade(self):
        self.assertEqual(_tipo_e_cidade("Prefeitura Municipal de Manoel Urbano"), ("prefeitura", "Manoel Urbano"))
        self.assertEqual(_tipo_e_cidade("Câmara Municipal de Mâncio Lima"), ("camara", "Mâncio Lima"))
        self.assertEqual(_tipo_e_cidade("Consórcio Intermunicipal de Saúde"), (None, None))


class BethaFalso(betha.Betha):
    """Responde como a API da Betha, com um portal que tem a folha geral e uma só da Educação."""

    def __init__(self, respostas):
        super().__init__(http=None)
        self.respostas, self.pedidos = respostas, []

    def api(self, portal, caminho, corpo=None):
        self.pedidos.append((caminho, corpo))
        for prefixo, resp in self.respostas:
            if caminho.startswith(prefixo):
                return resp(corpo) if callable(resp) else resp
        raise ConnectionError(f"410 {caminho}")


CAMPOS = [{"key": "cargoAtual", "label": "Cargo"}, {"key": "competencia", "label": "Competência"},
          {"key": "nomeServidor", "label": "Nome do servidor"}, {"key": "situacao", "label": "Situação"}]
COLUNAS = [{"key": "valorRemuneracaoBruta", "label": "Remuneração bruta"},
           {"key": "valorRemuneracaoLiquida", "label": "Remuneração líquida"}]


def _busca(corpo):
    cargos = set(corpo["cargoAtual"])
    linhas = [{"cargoAtual": "PREFEITO", "nomeServidor": "FULANO", "valorRemuneracaoBruta": 18000.0,
               "valorRemuneracaoLiquida": 13000.5, "situacao": "Trabalhando"},
              {"cargoAtual": "VICE - PREFEITO", "nomeServidor": "BELTRANA", "valorRemuneracaoBruta": "9.000,00",
               "valorRemuneracaoLiquida": None, "situacao": "Trabalhando"}]
    hits = [{"sourceAsMap": r} for r in linhas if r["cargoAtual"] in cargos]
    return {"totalHits": len(hits), "hits": hits}


class Betha(unittest.TestCase):
    def setUp(self):
        self.b = BethaFalso([
            ("/menu", [{"consultas": [
                {"id": 2, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações - Educação"},
                {"id": 1, "tipo": "CONSULTA_PADRAO", "titulo": "Servidores e Remunerações"},
                {"id": 3, "tipo": "LINK", "titulo": "Remuneração (site antigo)"}]}]),
            ("/consulta/1/filtros", CAMPOS), ("/consulta/1/tabular", COLUNAS),
            ("/consulta/2/filtros", CAMPOS), ("/consulta/2/tabular", COLUNAS),
            ("/busca-textual/1/filtro/competencia/", {"buckets": [{"id": m} for m in
                                                                 ["10/2026", "11/2026", "09/2026", "12/2025"]]}),
            ("/busca-textual/2/filtro/competencia/", {"buckets": [{"id": "11/2026"}]}),
            ("/busca-textual/1/filtro/cargoAtual/", {"buckets": [{"id": x} for x in
                                                                ["PREFEITO", "VICE - PREFEITO", "SECRETARIO DO PREFEITO",
                                                                 "PROFESSOR"]]}),
            ("/busca-textual/1?", _busca),
        ])
        self.orgao = {"ibge": "1200336", "uf": "AC", "municipio": "Manoel Urbano", "orgao": "prefeitura",
                      # o link do PNTP aponta para a consulta da Educação; a geral do menu deve vencer
                      "link": "https://transparencia.betha.cloud/#/abc==/consulta/2"}

    def test_coleta(self):
        linhas, resumo = betha.coletar(self.orgao, 2, self.b)
        self.assertEqual(resumo["consulta"], 1)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual({x.competencia for x in linhas}, {"2026-11", "2026-10"})
        vice = [x for x in linhas if x.mandato == "vice-prefeito"][0]
        self.assertEqual((vice.nome, vice.bruto, vice.liquido), ("BELTRANA", 9000.0, None))
        self.assertTrue(vice.fonte.endswith("#/abc==/consulta/1"))

    def test_so_pede_cargos_de_mandato(self):
        betha.coletar(self.orgao, 1, self.b)
        buscas = [c for p, c in self.b.pedidos if p.startswith("/busca-textual/1?")]
        self.assertEqual(buscas, [{"competencia": ["11/2026"], "cargoAtual": ["PREFEITO", "VICE - PREFEITO"]}])

    def test_consulta_so_com_liquido(self):
        # Câmara de Guarulhos: a consulta não tem a coluna do bruto, só a do líquido
        b = BethaFalso([(p, r) for p, r in self.b.respostas if p != "/consulta/1/tabular"]
                       + [("/consulta/1/tabular", COLUNAS[1:])])
        linhas, resumo = betha.coletar(self.orgao, 1, b)
        self.assertEqual(resumo["consulta"], 1)
        pref = [x for x in linhas if x.mandato == "prefeito"][0]
        self.assertEqual((pref.bruto, pref.liquido), (None, 13000.5))

    def test_codigo_antes_do_cargo(self):
        b = BethaFalso([(p, r) for p, r in self.b.respostas if not p.startswith("/busca-textual/1/filtro/cargoAtual/")]
                       + [("/busca-textual/1/filtro/cargoAtual/", {"buckets": [{"id": "1 - PREFEITO MUNICIPAL"},
                                                                               {"id": "80 - CH GABINETE PREFEITO"}]})])
        betha.coletar(self.orgao, 1, b)
        buscas = [c for p, c in b.pedidos if p.startswith("/busca-textual/1?")]
        # como o cargo pedido não volta nas linhas, o robô procura para trás; em toda busca só vai o cargo de mandato
        self.assertTrue(buscas)
        self.assertEqual({tuple(c["cargoAtual"]) for c in buscas}, {("1 - PREFEITO MUNICIPAL",)})

    def test_link_sem_portal(self):
        with self.assertRaises(betha.SemConsulta):
            betha.ler_link("https://transparencia.betha.cloud/")


if __name__ == "__main__":
    unittest.main()
