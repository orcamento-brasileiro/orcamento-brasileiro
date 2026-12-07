"""Robô dos portais da Prefeitura e da Câmara de João Pessoa, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.robos import joaopessoa as jp

PREF = {"uf": "PB", "municipio": "João Pessoa", "orgao": "prefeitura", "ibge": "2507507",
        "link": "https://transparencia.joaopessoa.pb.gov.br/#/servidores/listagem"}
CAM = {**PREF, "orgao": "camara", "link": "https://joaopessoa.pb.leg.br/transparencia/recursos-humanos/"}
HOJE = date(2026, 12, 5)


def reg(nome, cargo, mes, bruto, liquido):
    return {"id": 1, "nome_servidor": nome, "matricula": "1", "cpf_servidor": "XXX000000XX", "cargo": cargo,
            "liquido": liquido, "bruto": bruto, "mes_ano_referencia": f"{mes}-01", "tipo_contratacao": "Eletivos"}


API = {(2026, "PREFEITO"): [reg("LEOPOLDO DE ARAUJO BEZERRA CAVALCANTI", "PREFEITO", "2026-10", 34000, 24946.64),
                            reg("CICERO DE LUCENA FILHO", "PREFEITO", "2026-07", 34000, 24842.36)],
       (2026, "VICE-PREFEITO"): []}

LINHA = ("<tr><td>{}</td><td>{}</td><td></td><td>{}</td><td>30H</td><td>01/01/2025</td><td>R$ {}</td></tr>")
TABELA = ("<table><thead><tr><th>NOME</th><th>CARGO</th></tr></thead><tbody>"
          + LINHA.format("FULANO DE TAL", "V E R E A D O R", "ELETIVO", "26.000,00")
          + LINHA.format("BELTRANO", "PRESIDENTE", "ELETIVO", "32.000,00")
          + LINHA.format("CICRANO", "V E R E A D O R", "EFETIVO EM CARGO ELETIVO", "26.000,00")
          + LINHA.format("ASSESSOR", "ASSESSOR DE VEREADOR", "CARGO COMISSIONADO", "5.000,00")
          + "</tbody></table>")


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if url.startswith(jp.API):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            d = API.get((int(q["ano"]), q["cargo"]), [])
            return json.dumps({"result": d, "result_length": [{"total": len(d)}]})
        if url == jp.CAMARA:
            return TABELA if form["data"] in ("102026", "092026") else "<table><tbody></tbody></table>"
        return ""


class TestJoaoPessoa(unittest.TestCase):
    def test_prefeitura(self):
        s = SessaoFalsa()
        linhas, resumo = jp.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "LEOPOLDO DE ARAUJO BEZERRA CAVALCANTI", 34000.0, 24946.64),
                          ("2026-07", "prefeito", "CICERO DE LUCENA FILHO", 34000.0, 24842.36)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual({urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["cargo"][0] for u, _ in s.pedidos},
                         {"PREFEITO", "VICE-PREFEITO"})
        self.assertFalse(any("cpf" in str(vars(x)).lower() for x in linhas))

    def test_camara_so_vereadores(self):
        linhas, resumo = jp.coletar(CAM, 12, SessaoFalsa(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas[:3]],
                         [("2026-10", "vereador", "FULANO DE TAL", "VEREADOR", 26000.0, None),
                          ("2026-10", "vereador", "BELTRANO", "VEREADOR - PRESIDENTE", 32000.0, None),
                          ("2026-10", "vereador", "CICRANO", "VEREADOR", 26000.0, None)])
        self.assertEqual(len(linhas), 6)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))


if __name__ == "__main__":
    unittest.main()
