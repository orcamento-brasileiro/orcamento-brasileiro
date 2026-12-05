"""Robô do portal da Prefeitura de Cuiabá, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cuiaba

ORGAO = {"uf": "MT", "municipio": "Cuiabá", "orgao": "prefeitura", "ibge": "5103403",
         "link": "http://transparencia.cuiaba.mt.gov.br/portaltransparencia/"}
HOJE = date(2026, 12, 5)


def reg(nome, cargo, mes, tipo, bruto, liquido):
    return {"FolhaNome": nome + "   ", "FolhaCPF": "***.000.000-**", "FolhaCargo": cargo, "FolhaAno": 2026,
            "FolhaMes": mes, "FolhaCompetencia": f"{mes:2d} / 2026", "FolhaTipo": tipo, "FolhaVlrBruta": bruto,
            "FolhaVlrLiquida": liquido, "FolhaSituacaoFunc": 5, "FolhaSituacaoDsc": "EM EXERCÍCIO"}


REGS = [reg("ABILIO JACQUES BRUNINI MOUMER", "PREFEITO (A) 100%", 11, "C", "18000.00", "18000.00"),
        reg("ABILIO JACQUES BRUNINI MOUMER", "PREFEITO (A) 100%", 11, "N", "36356.79", "26655.33"),
        reg("VANIA GARCIA ROSA", "VICE-PREFEITO", 11, "N", "19827.14", "14619.19"),
        reg("FULANO", "CONSELHEIRO TUTELAR", 11, "N", "5000.00", "4000.00"),
        reg("ABILIO JACQUES BRUNINI MOUMER", "PREFEITO (A) 100%", 10, "N", "36356.79", "26655.33")]


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def multipart(self, url, partes):
        pag, filtros = json.loads(partes["pagination"]), json.loads(partes["filters"])
        self.pedidos.append((pag["currentPage"], filtros))
        regs = REGS if filtros["FolhaAno"] == "2026" else []
        ini = pag["currentPage"] * 2           # páginas de 2 para testar a paginação
        return json.dumps([{"totalRecords": len(regs), "registers": regs[ini:ini + 2]}]).encode()


class TestCuiaba(unittest.TestCase):
    def test_so_a_folha_normal_dos_eleitos(self):
        s = SessaoFalsa()
        linhas, resumo = cuiaba.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "ABILIO JACQUES BRUNINI MOUMER", 36356.79, 26655.33),
                          ("2026-11", "vice-prefeito", "VANIA GARCIA ROSA", 19827.14, 14619.19),
                          ("2026-10", "prefeito", "ABILIO JACQUES BRUNINI MOUMER", 36356.79, 26655.33)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertTrue(all(f["FolhaSituacaoFunc"] == "5" and f["FolhaCPF"] == "" for _, f in s.pedidos))
        self.assertEqual([p for p, f in s.pedidos if f["FolhaAno"] == "2026"], [0, 1, 2])

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            cuiaba.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
