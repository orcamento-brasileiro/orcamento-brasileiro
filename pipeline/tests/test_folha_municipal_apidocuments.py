"""Testes do robô do portal com `api/documents.php` (Câmara de Santa Cruz de Goiás), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_apidocuments
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.robos import apidocuments as ad

HOJE = date.today()
CAM = {"ibge": "5219605", "uf": "GO", "municipio": "Santa Cruz de Goiás", "orgao": "camara", "empresa": "api-documents",
       "link": "https://transparencia.santacruzdegoias.go.leg.br/"}


def item(i, nome, cargo):
    return {"id": i, "title": nome, "description": cargo,
            "extraFields": [{"label": "CPF", "value": "xxx.494.571-xx"}],
            "displayFields": {"nome": nome, "cargo": cargo, "vinculo": "Vereador", "totalProventos": 6858.72,
                              "totalDescontos": 3492.73, "totalLiquido": 3365.99}}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url, **kw):
        self.urls.append(url)
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        itens = []
        if (int(q["year"]), int(q["month"])) == (HOJE.year, HOJE.month):
            itens = [item(1, "ERLANE", "VEREADOR PRESIDENTE"), item(2, "ELY", "VEREADOR")]
        return 200, "application/json", json.dumps({"page": 1, "total": len(itens), "items": itens}).encode()


class TestApiDocuments(unittest.TestCase):
    def test_sem_cpf(self):
        r = ad.linhas([item(1, "ERLANE", "VEREADOR PRESIDENTE")])
        self.assertNotIn("494", json.dumps(r))

    def test_mes_zerado_nao_conta(self):
        it = item(1, "ERLANE", "VEREADOR")
        it["displayFields"] |= {"totalProventos": 0, "totalLiquido": 0}
        self.assertEqual(ad.linhas([it]), [])

    def test_coletar(self):
        s = SessaoFalsa()
        linhas, resumo = ad.coletar(CAM, 1, s)
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("ELY", "vereador", 6858.72, 3365.99), ("ERLANE", "vereador", 6858.72, 3365.99)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
