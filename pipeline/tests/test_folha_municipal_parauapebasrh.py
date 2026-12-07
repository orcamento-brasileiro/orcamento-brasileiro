"""Robô do Transparência RH de Parauapebas (payload RSC do Next.js), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import parauapebasrh as pb

ORGAO = {"uf": "PA", "municipio": "Parauapebas", "orgao": "prefeitura", "ibge": "1505536",
         "link": "https://transparenciarh.parauapebas.pa.gov.br/"}
J = dict(separators=(",", ":"), ensure_ascii=False)
CARGOS = ["AGENTE ADMINISTRATIVO", "PREFEITO", "VICE PREFEITO", "VEREADOR"]


def rsc(conteudo):
    return ('1:["$","div",null,{}]\n2:' + json.dumps(["11/2026", "10/2026"], **J) + "\n3:" + json.dumps(CARGOS, **J)
            + '\n4:{"tabela":{"content":' + json.dumps(conteudo, **J) + "}}\n")


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        comp, cargo = q.get("competencia"), q.get("cargo")
        dados = []
        if comp in ("10/2026", "09/2026") and cargo == "PREFEITO":
            dados = [{"competencia": comp, "nome": "AURELIO", "totalRemuneracaoBruta": 24098.03,
                      "totalRemuneracaoLiquida": 18555.0}]
        return rsc(dados)


class TestParauapebas(unittest.TestCase):
    def test_partes_do_payload(self):
        t = rsc([{"nome": "A", "totalRemuneracaoBruta": 1}])
        self.assertEqual(pb.cargos(t), CARGOS)
        self.assertEqual(pb.conteudo(t), [{"nome": "A", "totalRemuneracaoBruta": 1}])

    def test_coleta_pede_so_cargos_da_prefeitura(self):
        s = SessaoFalsa()
        linhas, resumo = pb.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "AURELIO", 24098.03, 18555.0),
                          ("2026-09", "prefeito", "AURELIO", 24098.03, 18555.0)])
        cargos = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)).get("cargo") for u in s.urls}
        self.assertEqual(cargos - {None}, {"PREFEITO", "VICE PREFEITO"})

    def test_camara_fora(self):
        with self.assertRaises(SemConsulta):
            pb.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
