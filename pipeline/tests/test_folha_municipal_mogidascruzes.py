"""Robô da Prefeitura de Mogi das Cruzes, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import mogidascruzes as mc

ORGAO = {"uf": "SP", "municipio": "Mogi das Cruzes", "orgao": "prefeitura", "ibge": "3530607"}
HOJE = date(2026, 12, 5)


def reg(nome, cargo, tipo, bruto, liquido, ano, mes, ident=1):
    return {"idfunselec": ident, "tipo_folha": tipo, "matricula": "1/0", "nome": nome, "cargo": cargo,
            "situacao": "Ativo", "tipocontrato": "Eleitos", "ano": ano, "mes": mes, "bruto": bruto, "desconto": "0.00",
            "liquido": liquido}


FOLHA = {(2026, 11): [reg("MARIA LUISA PICCOLOMINI BERTAIOLLI", "PREFEITO MUNICIPAL", "Folha de Pagamento Mensal",
                          "30941.34", "38095.52", 2026, 11, ident=4700947),
                      reg("ASSESSOR", "ASSESSOR DE GABINETE DO PREFEITO", "Folha de Pagamento Mensal", "6883.13",
                          "5161.44", 2026, 11)],
         (2026, 10): [reg("MARIA LUISA PICCOLOMINI BERTAIOLLI", "PREFEITO MUNICIPAL", "Folha de Pagamento Mensal",
                          "30941.34", "22624.85", 2026, 10),
                      reg("MARCELLO DELASCIO CUSATIS", "VICE-PREFEITO", "Folha de Pagamento Mensal", "25957.50",
                          "19011.57", 2026, 10),
                      reg("MARCELLO DELASCIO CUSATIS", "VICE-PREFEITO", "Adiantamento Salarial", "7000.00", "7000.00",
                          2026, 10)]}
DETALHE = {"results": [{"desnoverba": "I.N.S.S.", "valorverba": "-988.07"},
                       {"desnoverba": "IMPOSTO DE RENDA", "valorverba": "-7328.42"},
                       {"desnoverba": "SUBSIDIO", "valorverba": "30941.34"}]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if url.startswith(mc.DETALHE):
            return json.dumps(DETALHE)
        regs = FOLHA.get((int(q["ano"]), int(q["mes"])), [])
        return json.dumps({"count": len(regs), "next": None, "results": regs})


class TestMogiDasCruzes(unittest.TestCase):
    def test_folha_mensal_do_prefeito_e_do_vice(self):
        s = SessaoFalsa()
        linhas, resumo = mc.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2026-10", "prefeito", "MARIA LUISA PICCOLOMINI BERTAIOLLI", 30941.34, 22624.85),
                          ("2026-10", "vice-prefeito", "MARCELLO DELASCIO CUSATIS", 25957.5, 19011.57),
                          ("2026-11", "prefeito", "MARIA LUISA PICCOLOMINI BERTAIOLLI", 30941.34, 22624.85)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # o filtro do portal é por cargo; o líquido maior que o bruto (11/2026) vem do detalhe da folha
        self.assertTrue(all("cargo=PREFEIT" in u for u in s.pedidos if u.startswith(mc.API)))
        self.assertEqual([u for u in s.pedidos if u.startswith(mc.DETALHE)], [mc.DETALHE + "?idfunselec=4700947"])

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            mc.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
