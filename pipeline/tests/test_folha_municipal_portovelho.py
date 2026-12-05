"""Robô do portal da Prefeitura de Porto Velho, sem rede."""

from __future__ import annotations

import json
import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portovelho as pvh

ORGAO = {"uf": "RO", "municipio": "Porto Velho", "orgao": "prefeitura", "ibge": "1100205",
         "link": "https://transparencia.portovelho.ro.gov.br/el/folha-pagamento"}
HOJE = date(2026, 12, 5)


def pessoa(matricula, nome, cargo):
    return {"matricula": matricula, "nome": nome, "cargo": cargo, "regime": "MANDATO ELETIVO", "situacao": "Ativo",
            "cpf": "000.000.000-00"}


def mes(bruto, liquido):
    v = lambda x: {"descricao": "", "valor": {"value": x, "formatted": "", "brl": ""}, "verbas": []}  # noqa: E731
    return {"valor_rem01": v(bruto), "valor_rem07": v(bruto), "valor_rem12": v(round(bruto - liquido, 2)),
            "valor_rem13": v(liquido)}


LISTA = [pessoa("10078092", "LEONARDO BARRETO DE MORAES", "PREFEITO DO MUNICIPIO DE PORTO"),
         pessoa("10078093", "MAGNA DOS ANJOS QUEIROZ", "VICE-PREFEITO"),
         pessoa("01006403", "CONSELHEIRA", "CONSELHEIRO TUTELAR")]
REM = {"10078092": {"Outubro": mes(39671.75, 29091.9), "Novembro": mes(39671.75, 29091.9)},
       "10078093": {"Outubro": mes(31544.14, 23199.38), "Novembro": mes(31544.14, 23199.38)}}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if "/meses/" in url:
            return json.dumps({"data": [{"mes": "11"}, {"mes": "10"}]} if url.endswith("/2026") else {"data": []})
        if "/movimentacoes/" in url:
            return json.dumps({"data": LISTA, "meta": {"last_page": 1}})
        m = re.search(r"/remuneracao/\d+/(\d+)/(\d+)/(\d+)$", url)
        return json.dumps({"data": {"nome": "x", "remuneracao": REM.get(m.group(1), {})}})


class TestPortoVelho(unittest.TestCase):
    def test_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = pvh.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "LEONARDO BARRETO DE MORAES", 39671.75, 29091.9),
                          ("2026-11", "vice-prefeito", "MAGNA DOS ANJOS QUEIROZ", 31544.14, 23199.38),
                          ("2026-10", "prefeito", "LEONARDO BARRETO DE MORAES", 39671.75, 29091.9),
                          ("2026-10", "vice-prefeito", "MAGNA DOS ANJOS QUEIROZ", 31544.14, 23199.38)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # a remuneração de cada um é pedida uma vez por ano; a do conselheiro tutelar, nunca
        rem = [u for u in s.pedidos if "/remuneracao/" in u]
        self.assertEqual(sorted(u.split("/")[-3] for u in rem), ["10078092", "10078093"])
        self.assertTrue(all("vinculo=MANDATO+ELETIVO" in u for u in s.pedidos if "/movimentacoes/" in u))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            pvh.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
