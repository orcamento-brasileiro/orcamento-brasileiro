"""Robô dos portais de Fortaleza (Prefeitura e Câmara), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fortaleza as fo

PREF = {"uf": "CE", "municipio": "Fortaleza", "orgao": "prefeitura", "ibge": "2304400",
        "link": "https://dados.fortaleza.ce.gov.br/dataset/servidores"}
CAM = PREF | {"orgao": "camara", "link": "https://portaltransparencia.cmfor.ce.gov.br/servidores/remuneracao"}

CAB = ("01-ANO;02-MES;03-ORGAO/ENTIDADE;04-SERVIDOR;05-TIPO DE VINCULO;11-SITUACAO FUNCIONAL;15-CARGO;"
       "16-CARGA HORARIA SEMANAL;18-PROVENTOS;19-DESCONTOS;20-LIQUIDO")


def csv_mes(ano, mes, linhas):
    return "\r\n".join([CAB] + [f"{ano};{mes};GAB;{n:<40};Cargo;Ativo   ;{c:<20};40;{p};0;{l}"
                                for n, c, p, l in linhas])


class ClienteFalso:
    def __init__(self, respostas: dict):
        self.r, self.pedidos = respostas, []

    def json(self, url):
        self.pedidos.append(url)
        for k, v in self.r.items():
            if isinstance(k, str) and url.endswith(k):
                return v
        p = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(p.query))
        return self.r.get(("lista", q.get("ano"), q.get("mes"), q.get("page")), {"data": [], "pagination": {}})

    def texto(self, url):
        self.pedidos.append(url)
        return self.r[url]


class TestPrefeitura(unittest.TestCase):
    def test_csv_mensal_so_prefeito_e_vice(self):
        url = "https://dados.fortaleza.ce.gov.br/dataset/x/resource/y/download/relacao_{}.csv"
        pacote = {"result": {"resources": [{"url": url.format("202610")}, {"url": url.format("202611")},
                                           {"url": "https://x/outro.pdf"}]}}
        c = ClienteFalso({
            fo.CKAN: pacote,
            url.format("202611"): csv_mes(2026, 11, [("EVANDRO SA BARRETO LEITAO", "PREFEITO", "31470,58", "22379,13"),
                                                     ("GABRIELLA PEQUENO", "VICE PREFEITO", "28323,52", "20160,45"),
                                                     ("FULANO", "EX-PREFEITO", "20000,00", "15000,00"),
                                                     ("BELTRANO", "EX-VEREADOR", "9000,00", "8000,00"),
                                                     ("CICLANO", "AGENTE ADMINISTRATI", "3000,00", "2500,00")]),
            url.format("202610"): csv_mes(2026, 10, [("EVANDRO SA BARRETO LEITAO", "PREFEITO", "31470,58", "22379,13")]),
        })
        linhas, resumo = fo.coletar(PREF, 12, c)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "EVANDRO SA BARRETO LEITAO", 31470.58, 22379.13),
                          ("2026-11", "vice-prefeito", "GABRIELLA PEQUENO", 28323.52, 20160.45),
                          ("2026-10", "prefeito", "EVANDRO SA BARRETO LEITAO", 31470.58, 22379.13)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(linhas[0].situacao, "Ativo")

    def test_sem_csv(self):
        with self.assertRaises(SemConsulta):
            fo.coletar(PREF, 12, ClienteFalso({fo.CKAN: {"result": {"resources": []}}}))


class TestCamara(unittest.TestCase):
    def test_lista_e_detalhe(self):
        cpf = "0***409****"
        h = fo.hash_servidor(cpf, "ADRIANA GERONIMO VIEIRA SILVA")
        self.assertEqual(len(h), 32)
        ver = {"nome": "ADRIANA GERONIMO VIEIRA SILVA", "cpf": cpf, "categoria": "Vereadores",
               "cargo": "VEREADOR (A)", "ano": 2026, "mes": 10}
        assessor = {"nome": "ASSESSOR X", "cpf": "1***111****", "categoria": "Assessores",
                    "cargo": "ASSESSOR PARLAMENTAR"}
        c = ClienteFalso({
            "/ultimo-periodo": {"ano": 2026, "mes": 10},
            ("lista", "2026", "10", "1"): {"data": [assessor, ver], "pagination": {"page": 1, "pageCount": 1}},
            ("lista", "2026", "9", "1"): {"data": [ver], "pagination": {"page": 1, "pageCount": 1}},
            f"/2026/10/{h}": {"proventos": [{"evento": "SUBSIDIO", "valor": 26080.98}],
                              "descontos": [{"evento": "INSS", "valor": 988.07}, {"evento": "IRRF", "valor": 5887.54}]},
            f"/2026/9/{h}": {"proventos": [{"evento": "SUBSIDIO", "valor": 26080.98}], "descontos": []},
        })
        linhas, resumo = fo.coletar(CAM, 12, c)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ADRIANA GERONIMO VIEIRA SILVA", 26080.98, 19205.37),
                          ("2026-09", "vereador", "ADRIANA GERONIMO VIEIRA SILVA", 26080.98, 26080.98)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # o detalhe só é pedido para os vereadores, e nada do CPF fica na linha
        self.assertFalse(any(fo.hash_servidor("1***111****", "ASSESSOR X") in u for u in c.pedidos))
        self.assertFalse(any(cpf in str(vars(x)) for x in linhas))


if __name__ == "__main__":
    unittest.main()
