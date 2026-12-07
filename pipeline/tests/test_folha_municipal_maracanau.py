"""Testes do robô da Prefeitura de Maracanaú, sem rede: a página Vue e as respostas do `/listar`.

    uv run -q python -m unittest tests.test_folha_municipal_maracanau
"""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.robos import maracanau as m

OPCOES = [{"value": "PROFESSOR", "label": "PROFESSOR"}, {"value": "PREFEITO", "label": "PREFEITO"},
          {"value": "VICE-PREFEITO", "label": "VICE-PREFEITO"}]
PAGINA = f"""<b-form-select name="secretaria" :src="[]"></b-form-select>
<b-form-select name="cargo" v-model="cargo" :src="{html.escape(json.dumps(OPCOES))}"></b-form-select>"""


def reg(nome, cargo, bruto, liquido):
    return {"matricula": "1", "nome": nome, "cpf": "***.***.***-**", "situacao": "TRABALHANDO", "cargo": cargo,
            "tipo_pagamento": "Salário", "remuneracao_bruta": bruto, "descontos": "0", "liquido": liquido}


class Falsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        if url == m.BASE:
            return PAGINA
        q = dict(urllib.parse.parse_qsl(url.split("?", 1)[1]))
        if q["mes"] != "11":
            return json.dumps({"last_page": 1, "data": []})
        if q["cargo"] == "PREFEITO":   # duas páginas
            d = [reg("FULANO DE TAL", "PREFEITO", "26000.00", "20692.38")] if q["page"] == "1" else \
                [reg("FULANO DE TAL", "PREFEITO", "1000.00", "900.00")]
            return json.dumps({"last_page": 2, "data": d})
        return json.dumps({"last_page": 1, "data": [reg("BELTRANA", "VICE-PREFEITO", "13000.00", "10000.00")]})


class TestMaracanau(unittest.TestCase):
    def test_cargos(self):
        self.assertEqual(m.cargos(PAGINA), ["PREFEITO", "VICE-PREFEITO"])
        self.assertEqual(m.cargos("<html></html>"), [])

    def test_linhas_sem_cpf(self):
        r = m.linhas({"data": [reg("FULANO DE TAL", "PREFEITO", "26000.00", "20692.38")]})
        self.assertEqual(r, [{"nome": "FULANO DE TAL", "cargo": "PREFEITO", "bruto": "26000.00",
                              "liquido": "20692.38", "situacao": "TRABALHANDO / Salário"}])

    def test_coletar(self):
        s = Falsa()
        linhas, resumo = m.coletar({"ibge": "2307650", "uf": "CE", "municipio": "Maracanaú", "orgao": "prefeitura"},
                                   1, s, hoje=date(2026, 12, 6))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 1))
        self.assertEqual(sorted((x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("prefeito", 1000.0, 900.0), ("prefeito", 26000.0, 20692.38),
                          ("vice-prefeito", 13000.0, 10000.0)])
        self.assertFalse(any("PROFESSOR" in u for u in s.urls))


if __name__ == "__main__":
    unittest.main()
