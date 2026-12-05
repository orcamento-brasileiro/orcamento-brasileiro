"""Robô do SIGAFI sem rede: respostas falsas do ajaxFolha."""

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sigafi


def item(i, nome, cargo, bruto, liquido, vinculo="Agente político", codigo="170 / 2026"):
    return {"id": str(i), "matricula": "63", "nome": nome, "cargo": cargo, "vinculo": vinculo, "regime": "",
            "lotacao": "GABINETE", "data_admissao": "01/01/2025", "codigo": codigo,
            "valor_bruto": f"{bruto:.8f}", "desconto": f"{bruto - liquido:.8f}", "valor_liquido": f"{liquido:.8f}"}


def folha_camara(ano, mes):
    base = ano * 100 + mes
    itens = [item(base * 10 + 1, "ANA PRESIDENTE", "PRESIDENTE DA CAMARA", 9750.0, 7000.0),
             item(base * 10 + 2, "BETO VICE", "VICE PRESIDENTE DA CAMARA MUNICIPAL", 6500.0, 5138.95),
             item(base * 10 + 3, "CARLA VEREADORA", "VEREADOR", 6500.0, 5151.68),
             item(base * 10 + 4, "DANI ASSESSORA", "CHEFE DE GABINETE DA PRESIDENCIA", 3000.0, 2700.0,
                  "Comissionado de recrutamento amplo"),
             item(base * 10 + 5, "EDU MOTORISTA", "MOTORISTA", 2000.0, 1800.0, "Efetivo")]
    if mes == 12:   # a folha do 13º: a mesma vereadora outra vez, com outro código
        itens.append(item(base * 10 + 6, "CARLA VEREADORA", "VEREADOR", 6500.0, 1901.68, codigo="235 / 2025"))
    return itens


class PortalFalso(sigafi.Sigafi):
    """Câmara com folha publicada até `ultimo` (ano, mês), sem o mês em `vazios`."""

    def __init__(self, ultimo=(2026, 10), vazios=((2026, 8),), folha=folha_camara):
        super().__init__(http=object())
        self.ultimo, self.vazios, self.folha_do_mes, self.pedidos = ultimo, set(vazios), folha, []

    def json(self, url):
        self.pedidos.append(url)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query, keep_blank_values=True)
        assert q["tipo"] == ["todos"], url
        ano, mes, termo = int(q["ano"][0]), int(q["mes"][0]), q["cargo"][0].upper()
        if (ano, mes) > self.ultimo or (ano, mes) in self.vazios:
            return []
        return [i for i in self.folha_do_mes(ano, mes) if termo in i["cargo"].upper()]


ALMENARA = {"uf": "MG", "municipio": "Almenara", "orgao": "camara", "ibge": "3101706",
            "empresa": "outra:sigafi.com.br", "site": "https://www.camaraalmenara.mg.gov.br/",
            "link": "https://camaraalmenara.sigafi.com.br/portal/main/Folha/infoRemuneracaoNominal/?&json=true"
                    "&tipo=todos&title=Remunera%C3%A7%C3%A3o%20Nominal&json=true&&id=MTAzNw=="}


class DataFixa(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


class TestSigafi(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(sigafi, "date", DataFixa)
        p.start()
        self.addCleanup(p.stop)

    def test_coleta_vereadores_dos_ultimos_meses(self):
        portal = PortalFalso()
        linhas, resumo = sigafi.coletar(ALMENARA, 3, portal)
        self.assertEqual(resumo["consulta"], "camaraalmenara.sigafi.com.br")
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)   # 10 e 09/2026; 08/2026 veio vazio
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR; VICE PRESIDENTE DA CAMARA MUNICIPAL")
        self.assertEqual({(x.competencia, x.nome) for x in linhas},
                         {(c, n) for c in ("2026-10", "2026-09")
                          for n in ("ANA PRESIDENTE", "BETO VICE", "CARLA VEREADORA")})
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        ana = next(x for x in linhas if x.nome == "ANA PRESIDENTE" and x.competencia == "2026-10")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         (9750.0, 7000.0, "Agente político", "sigafi"))
        self.assertEqual(ana.ibge, 3101706)
        self.assertEqual(ana.fonte, "https://camaraalmenara.sigafi.com.br/portal/main/Folha/listarFolha/"
                                    "?tipo=todos&mes=10&ano=2026")
        self.assertNotIn("matricula", vars(ana))
        # 12 e 11/2026 sem folha, 10/2026 achado; depois 09 e 08 — 5 meses, um pedido por termo de busca
        self.assertEqual(len(portal.pedidos), 5 * len(sigafi.BUSCA_CARGOS))

    def test_decimo_terceiro_soma_na_mesma_linha(self):
        linhas, resumo = sigafi.coletar(ALMENARA, 1, PortalFalso(ultimo=(2025, 12), vazios=()))
        carla = [x for x in linhas if x.nome == "CARLA VEREADORA"]
        self.assertEqual(len(carla), 1)
        self.assertEqual((carla[0].competencia, carla[0].bruto, carla[0].liquido), ("2025-12", 13000.0, 7053.36))

    def test_virada_do_ano(self):
        linhas, _ = sigafi.coletar(ALMENARA, 3, PortalFalso(ultimo=(2026, 1), vazios=()))
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2025-11", "2025-12", "2026-01"])

    def test_prefeitura(self):
        def folha(ano, mes):
            return [item(1, "ZE PREFEITO", "PREFEITO MUNICIPAL", 20302.06, 14911.37),
                    item(2, "LU VICE", "VICE-PREFEITO", 10151.03, 7551.88),
                    item(3, "MO SECRETARIO", "SECRETARIO MUNICIPAL", 8000.0, 6000.0),
                    item(4, "NI CHEFE", "CHEFE DE GABINETE DO PREFEITO", 5000.0, 4000.0),
                    item(5, "OS VICE", "VICE PRESIDENTE DO CONSELHO", 100.0, 100.0)]
        o = ALMENARA | {"orgao": "prefeitura", "link": "https://palmopolis.sigafi.com.br/portal/main/Folha/listarFolha/"}
        linhas, resumo = sigafi.coletar(o, 1, PortalFalso(folha=folha))
        self.assertEqual(sorted((x.mandato, x.nome) for x in linhas),
                         [("prefeito", "ZE PREFEITO"), ("vice-prefeito", "LU VICE")])
        self.assertEqual(resumo["consulta"], "palmopolis.sigafi.com.br")

    def test_sem_folha_nenhuma(self):
        portal = PortalFalso(ultimo=(2020, 1))
        linhas, resumo = sigafi.coletar(ALMENARA, 12, portal)
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))
        self.assertEqual(len(portal.pedidos), 15 * len(sigafi.BUSCA_CARGOS))

    def test_link_de_outra_empresa(self):
        o = ALMENARA | {"link": "https://www.camaraalmenara.mg.gov.br/transparencia", "site": ""}
        with self.assertRaisesRegex(SemConsulta, "sigafi"):
            sigafi.coletar(o, 1, PortalFalso())

    def test_host_pelo_site(self):
        o = ALMENARA | {"link": "https://x.mg.gov.br/", "site": "cmjordania.sigafi.com.br/portal/"}
        self.assertEqual(sigafi.host(o), "cmjordania.sigafi.com.br")

    def test_resposta_que_nao_e_json(self):
        class Http:
            def chamar(self, url):
                return 200, b"<html>erro</html>"
        with self.assertRaisesRegex(ConnectionError, "não é JSON"):
            sigafi.Sigafi(Http()).folha("x.sigafi.com.br", 2026, 10, "VEREAD")


if __name__ == "__main__":
    unittest.main()
