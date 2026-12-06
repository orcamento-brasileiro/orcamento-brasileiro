"""Robô do portal da Hadron Tech (Piauí), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import hadrontech as ht

HOJE = date(2026, 12, 6)
CAMARA = {"uf": "PI", "municipio": "Alvorada do Gurguéia", "orgao": "camara", "ibge": "2200459",
          "link": "https://transparencia.alvoradadogurgueia.pi.leg.br/public/human-resources"}
ELEITOS = [("PREFEITO", "JOÃO PREFEITO"), ("VEREADOR", "ANA DE SOUSA"), ("VEREADOR", "BRUNO LIMA")]


def item(nome, tipo, bruto, liquido):
    return {"uuid": "x", "nome_servidor": nome, "matricula": "***0**", "tipo_folha": {"descricao": tipo},
            "remuneracao_total": bruto, "remuneracao_liquida": liquido}


class SessaoFalsa:
    def __init__(self, folhas, por_pagina=2):
        self.folhas, self.por_pagina, self.urls = folhas, por_pagina, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        dados = self.folhas.get((int(q["ano"]), int(q["mes"])), [])
        n = int(q["page"])
        ultima = max(1, -(-len(dados) // self.por_pagina))
        corpo = {"data": dados[(n - 1) * self.por_pagina:n * self.por_pagina],
                 "meta": {"last_page": ultima, "ultima_competencia": {"ano": 2026, "mes": 3}}}
        return 200, "application/json", json.dumps(corpo).encode()


class TestHadronTech(unittest.TestCase):
    def test_api(self):
        self.assertEqual(ht.api(CAMARA["link"]), "https://api.transparencia.alvoradadogurgueia.pi.leg.br")

    def test_camara_pelo_nome(self):
        s = SessaoFalsa({(2026, 3): [item("Ana de Sousa", "Normal", 4000, 2032.09),
                                     item("ANA DE SOUSA", "13º Salário", 4000, 4000),
                                     item("BRUNO LIMA", "Normal", 5175, 3077.24),
                                     item("BRUNO LIMA", "Normal", 0, 0),   # matrícula zerada
                                     item("JOSE ASSESSOR", "Normal", 1621, 1499.43)]})
        with mock.patch.object(ht, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = ht.coletar(CAMARA, 12, s, hoje=HOJE)
        self.assertTrue(s.urls[0].startswith(
            "https://api.transparencia.alvoradadogurgueia.pi.leg.br/v1/gestao-pessoal/folha-pagamento?ano=2026&mes=12"))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-03", "vereador", "Ana de Sousa", "VEREADOR (pelo nome, TSE 2024)", 4000.0, 2032.09),
                          ("2026-03", "vereador", "BRUNO LIMA", "VEREADOR (pelo nome, TSE 2024)", 5175.0, 3077.24)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-03", 1))

    def test_sem_folha_recente(self):
        with mock.patch.object(ht, "eleitos_2024", return_value=ELEITOS):
            with self.assertRaisesRegex(SemConsulta, "03/2026"):
                ht.coletar(CAMARA, 12, SessaoFalsa({}), hoje=HOJE)

    def test_sem_eleitos(self):
        with mock.patch.object(ht, "eleitos_2024", return_value=[]):
            with self.assertRaises(SemConsulta):
                ht.coletar(CAMARA, 12, SessaoFalsa({}), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
