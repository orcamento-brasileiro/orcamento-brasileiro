"""Robô do portal antigo (GeneXus) da Ábaco, sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import abacoantigo as ab
from orcamento_pipeline.folha_municipal.robos.asp import Pagina


PAGINA = """<input name="GXState" value='{}'/><select name="W0015vFILTROSITFUNCIONAL"></select>"""


def linha_tipo(mes, ano, nome, cargo, bruto, liquido):
    r = [""] * 19
    r[1], r[2], r[5], r[8], r[11], r[14], r[17] = mes, ano, nome, cargo, "EM EXERCÍCIO", bruto, liquido
    return r


class TestAbacoAntigo(unittest.TestCase):
    def test_cifra_igual_a_do_navegador(self):
        # par visto no navegador: chave GX_AJAX_KEY da página e o texto cifrado na URL do evento
        self.assertEqual(ab.cifrar("5EFF127132126E78FFFFFFFF49FF40FF", "gxfullajaxEvt"),
                         "8397b200fc0fa4451bbdf2bd24f9475e")

    def test_grade_por_tipo_so_do_mes(self):
        g = [linha_tipo("11", "2026", "FULANO", "PREFEITO", "27000.00", "19743.48"),
             linha_tipo("10", "2026", "FULANO", "PREFEITO", "27000.00", "19767.38"),
             ["curta"]]
        self.assertEqual(ab.linhas_por_tipo(g, 2026, 11),
                         [{"nome": "FULANO", "cargo": "PREFEITO", "situacao": "EM EXERCÍCIO", "bruto": "27000.00",
                           "liquido": "19743.48"}])

    def test_grade_lida_do_campo_da_pagina(self):
        texto = """<input type="hidden" name="W0015Grid1ContainerDataV" value='[[&quot;1&quot;,&quot;11&quot;]]'/>"""
        self.assertEqual(ab.grade(texto), [["1", "11"]])
        self.assertEqual(ab.prefixo(Pagina(PAGINA, "u"), "vFILTROSITFUNCIONAL"),
                         "W0015")

    def test_resposta_ajax_por_cargo(self):
        r = {"gxValues": [{"AV1": 1, "AV12SdtCargo": [
            {"PessoaNome": "AIRTON ", "CargoDsc": "PREFEITO", "RemuneracaoBruta": 30737.32,
             "RemuneracaoLiquida": 22476.94, "RemuneracaoAno": 2026, "RemuneracaoMes": 10},
            {"PessoaNome": "TOTAL", "IsTotalizador": True, "RemuneracaoAno": 2026, "RemuneracaoMes": 10},
            {"PessoaNome": "OUTRO", "CargoDsc": "PREFEITO", "RemuneracaoAno": 2026, "RemuneracaoMes": 9}]}]}
        self.assertEqual(ab.linhas_por_cargo(r, 2026, 10),
                         [{"nome": "AIRTON", "cargo": "PREFEITO", "bruto": 30737.32, "liquido": 22476.94}])

    def test_link_fora_do_portal(self):
        with self.assertRaises(SemConsulta):
            ab.coletar({"uf": "SP", "municipio": "X", "orgao": "prefeitura", "link": "https://x.gov.br/"}, 12)


if __name__ == "__main__":
    unittest.main()
