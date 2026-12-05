"""Robô do portal da Prefeitura de Sobral, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sobral as sb

ORGAO = {"uf": "CE", "municipio": "Sobral", "orgao": "prefeitura", "ibge": "2312908",
         "link": "https://transparencia.sobral.ce.gov.br/servidores"}
CARGOS = [{"CARCOD": "1256", "CARNOME": "CHEFE GAB DO PREFEITO"}, {"CARCOD": "515", "CARNOME": "PREFEITO"},
          {"CARCOD": "514", "CARNOME": "VICE-PREFEITO"}]
PREFEITO = {"CODIGO": "48665", "NOME": "OSCAR SPINDOLA RODRIGUES JUNIOR", "CARGO": "PREFEITO", "SITUACAO": "ATIVO",
            "SALARIO_LIQUIDO": "13.425,13", "CPF": "000.000.000-00"}
EVENTOS = [{"FFIVALOR": "18252.07", "FFICLASS": "1", "EVEDESCRICAO": "SUBSIDIO"},
           {"FFIVALOR": "988.07", "FFICLASS": "4", "EVEDESCRICAO": "INSS"},
           {"FFIVALOR": "3838.87", "FFICLASS": "4", "EVEDESCRICAO": "IRRF"}]


class SessaoFalsa:
    def __init__(self):
        self.corpos = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.corpos.append((url.rsplit("/", 1)[1], json_corpo))
        c = json_corpo or {}
        if url.endswith("getCargos"):
            d = CARGOS
        elif "id" in c:   # o contracheque
            d = {"mes_base": f"{c['mes']}/{c['ano']}", "data": [PREFEITO], "descontos": EVENTOS}
        else:
            publicado = (c["ano"], c["mes"]) in ((2026, 11), (2026, 10))
            dados = [PREFEITO] if publicado and c["cargo"] == "515" else []
            d = {"mes_base": f"{c['mes']}/{c['ano']}", "data": dados, "total": len(dados)}
        return 200, "application/json", json.dumps(d).encode()


class TestSobral(unittest.TestCase):
    def test_lista_por_cargo_e_contracheque(self):
        s = SessaoFalsa()
        linhas, resumo = sb.coletar(ORGAO, 2, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "OSCAR SPINDOLA RODRIGUES JUNIOR", 18252.07, 13425.13),
                          ("2026-10", "prefeito", "OSCAR SPINDOLA RODRIGUES JUNIOR", 18252.07, 13425.13)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        listas = [c for a, c in s.corpos if a == "pesquisar" and "cargo" in c]
        self.assertEqual({c["cargo"] for c in listas}, {"515", "514"})
        detalhes = [c for a, c in s.corpos if a == "pesquisar" and "id" in c]
        self.assertTrue(all(c["fficomcod"] == c["mes"] for c in detalhes))   # só a folha mensal

    def test_valores(self):
        self.assertEqual(sb.valores(EVENTOS, 13425.13), (18252.07, 13425.13))
        # proventos que não fecham com o líquido: vale líquido + descontos
        self.assertEqual(sb.valores(EVENTOS + [{"FFIVALOR": "500", "FFICLASS": "1"}], 13425.13), (18252.07, 13425.13))
        self.assertEqual(sb.valores([], 100.0), (None, 100.0))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            sb.coletar({**ORGAO, "orgao": "camara"}, 2, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
