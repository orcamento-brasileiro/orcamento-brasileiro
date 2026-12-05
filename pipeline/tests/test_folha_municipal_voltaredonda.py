"""Robô do portal da Prefeitura de Volta Redonda, sem rede."""

from __future__ import annotations

import gzip
import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import voltaredonda as vr

ORGAO = {"uf": "RJ", "municipio": "Volta Redonda", "orgao": "prefeitura", "ibge": "3306305",
         "link": "https://www2.voltaredonda.rj.gov.br/transparencia/mod/_funcionarios/"}
FILTROS = {"cargos": ["ACUPUNTURISTA", "AGENTE POLITICO", "PREFEITO", "VICE-PREFEITO"],
           "competencias": ["2026-09", "2026-10"]}


def reg(nome, cargo, valor, comp):
    return {"CPF": "***.123.456-**", "MATRICULA": "1", "NOME": nome, "CARGO": cargo, "REMUNERACAO": valor,
            "COMPETENCIA": comp, "SITUACAO": "EM EXERCICIO"}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("get-filtros.php"):
            return gzip.decompress(gzip.compress(json.dumps(FILTROS).encode()))
        if url.endswith("get-funcionarios.php"):
            c, comp = form["cargo"], form["competencia"]
            dados = {("PREFEITO", "2026-10"): [reg("ANTONIO F. NETO", "PREFEITO / PREFEITO", "17.440,00", comp),
                                               reg("FULANO SUB", "CARGO EM COMISSAO / SUBPREFEITO", "13.048,00", comp)],
                     ("VICE-PREFEITO", "2026-10"): [reg("SEBASTIAO F. D. SOUZA", "VICE-PREFEITO / VICE-PREFEITO",
                                                        "15.873,00", comp)],
                     ("PREFEITO", "2026-09"): [reg("ANTONIO F. NETO", "PREFEITO / PREFEITO", "17.440,00", comp)]}
            d = dados.get((c, comp), [])
            return json.dumps({"draw": 1, "recordsFiltered": len(d), "data": d}).encode()
        return b"<html></html>"


class TestVoltaRedonda(unittest.TestCase):
    def test_coleta_so_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = vr.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto) for x in linhas],
                         [("2026-10", "prefeito", "ANTONIO F. NETO", 17440.0),
                          ("2026-10", "vice-prefeito", "SEBASTIAO F. D. SOUZA", 15873.0),
                          ("2026-09", "prefeito", "ANTONIO F. NETO", 17440.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # só os cargos de mandato foram pedidos
        self.assertEqual({f["cargo"] for u, f in s.pedidos if f}, {"PREFEITO", "VICE-PREFEITO"})
        self.assertFalse(any("CPF" in vars(x) for x in linhas))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            vr.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
