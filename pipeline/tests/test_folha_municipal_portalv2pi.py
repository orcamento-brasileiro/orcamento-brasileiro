"""Testes do robô do Portal da Transparência v2 (Piauí), sem rede: a lista do mês e o detalhe de cada linha.

    uv run -q python -m unittest tests.test_folha_municipal_portalv2pi
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portalv2pi as v2

PREF = {"ibge": "2203255", "uf": "PI", "municipio": "Curralinhos", "orgao": "prefeitura",
        "link": "https://transparencia.curralinhos.pi.gov.br/v2/servidores/123"}
CAMARA = {"ibge": "2201200", "uf": "PI", "municipio": "Barras", "orgao": "camara",
          "link": "https://barras.pi.leg.br/"}
MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
       "Novembro", "Dezembro"]


class Sessao:
    """Folha publicada de setembro e outubro de 2026; o detalhe traz o bruto e o tipo de folha."""

    def __init__(self, linhas_mes):
        self.linhas_mes = linhas_mes
        self.urls = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urlsplit(url)
        if u.path.endswith("/servidores.json"):
            q = parse_qs(u.query)
            filtro = dict(c[0].split("=", 1) for c in json.loads(q["filter"][0]))
            ano, mes = int(filtro["q[ano]"]), int(filtro["q[mes]"])
            dados = [dict(x, ano=ano, mes=MES[mes - 1]) for x in self.linhas_mes.get((ano, mes), [])]
            skip, take = int(q["skip"][0]), int(q["take"][0])
            corpo = {"data": dados[skip:skip + take], "totalCount": len(dados)}
        else:
            i = int(u.path.rsplit("/", 1)[1].split(".")[0])
            corpo = {"table": {"id": i, "cpfServidor": "123.4**.***-**", "remuneracaoTotal": "R$ 14000,00",
                               "remuneracaoLiquida": "R$ 10342,38", "tipoFolha": "13º" if i == 99 else "Normal"}}
        return 200, "application/json", json.dumps(corpo).encode()


def linha(i, nome, cargo):
    return {"id": i, "matricula": str(i), "nomeServidor": nome, "nomeDoCargo": cargo, "remuneracaoLiquida": "1.00"}


class TesteV2(unittest.TestCase):
    def test_base(self):
        self.assertEqual(v2.base(PREF), "https://transparencia.curralinhos.pi.gov.br")
        self.assertEqual(v2.base(CAMARA), "https://transparencia.barras.pi.leg.br")

    def test_competencia(self):
        self.assertEqual(v2.competencia(2026, "Março"), "2026-03")
        self.assertEqual(v2.competencia(2026, "10"), "2026-10")
        self.assertIsNone(v2.competencia(2025, "13º salário"))

    def test_conserta(self):
        self.assertEqual(v2.conserta("MARIA DA CONCEIУ\x87У\x83O  COSTA"), "MARIA DA CONCEIÇÃO COSTA")

    def test_de_mandato(self):
        self.assertEqual(v2.de_mandato(PREF, "VICE - PREFEITO", "X", set()), "vice-prefeito")
        self.assertIsNone(v2.de_mandato(PREF, "ASSESSOR DO PREFEITO", "X", set()))
        self.assertEqual(v2.de_mandato(CAMARA, "VEREADORA PRESIDENTE", "X", set()), "vereador")
        self.assertEqual(v2.de_mandato(CAMARA, "PRESIDENTE", "ANA SILVA", {"ANA SILVA"}), "vereador")
        self.assertIsNone(v2.de_mandato(CAMARA, "PRESIDENTE", "ANA SILVA", set()))

    def test_coletar_prefeitura(self):
        s = Sessao({(2026, 10): [linha(1, "EVERARDO LIMA", "PREFEITO"), linha(2, "JOAO", "ASSESSOR DO PREFEITO"),
                                 linha(99, "EVERARDO LIMA", "PREFEITO")],
                    (2026, 9): [linha(3, "EVERARDO LIMA", "PREFEITO")]})
        linhas, resumo = v2.coletar(PREF, 2, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.competencia, x.bruto, x.liquido, x.mandato) for x in linhas],
                         [("EVERARDO LIMA", "2026-10", 14000.0, 10342.38, "prefeito"),
                          ("EVERARDO LIMA", "2026-09", 14000.0, 10342.38, "prefeito")])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # só o detalhe das linhas de mandato é aberto (o do assessor não)
        self.assertFalse(any(u.endswith("/2.json") for u in s.urls))
        self.assertFalse(any("cpf" in str(x).lower() for x in linhas))

    def test_sem_folha(self):
        with self.assertRaises(SemConsulta):
            v2.coletar(PREF, 2, Sessao({}), hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
