"""O grupo de cada unidade de saúde: ambulância não é "unidade de urgência", que é só lugar aonde a pessoa vai."""

from __future__ import annotations

import json
import re
import unittest

from orcamento_pipeline.unidades_saude import REFERENCIA, grupo_da_unidade


class GrupoDaUnidade(unittest.TestCase):
    def test_ambulancia_pelo_tipo_do_cadastro(self):
        # o nome engana: há ambulância cadastrada como "pronto atendimento" ou com o nome da base
        for nome in ("AMBULANCIA SAMU 01", "BRAVO 11", "UNIDADE DE PRONTO ATENDIMENTO SAMU", "USA MUNICIPAL DE UBERLANDIA"):
            self.assertEqual(grupo_da_unidade("42", nome), "Ambulância", nome)

    def test_urgencia_e_lugar_aonde_a_pessoa_vai(self):
        self.assertEqual(grupo_da_unidade("73", "UNIDADE DE PRONTO ATENDIMENTO BARREIRO"), "Urgência")
        self.assertEqual(grupo_da_unidade("20", "PRONTO SOCORRO MUNICIPAL"), "Urgência")
        self.assertEqual(grupo_da_unidade("73", "UBS DR SAMUEL CHAIA JACOB"), "Urgência")

    def test_samu_cadastrado_como_pronto_socorro(self):
        self.assertEqual(grupo_da_unidade("21", "SAMU SERVICO DE ATENDIMENTO MOVEL DE URGENCIA"), "Ambulância")

    def test_outros_tipos(self):
        self.assertEqual(grupo_da_unidade("2", "UBS CENTRO"), "Posto ou unidade básica")
        self.assertIsNone(grupo_da_unidade("43", "FARMACIA CENTRAL"))


class Referencia(unittest.TestCase):
    """O arquivo que vai para o site."""

    @classmethod
    def setUpClass(cls):
        cls.mun = json.loads(REFERENCIA.read_text(encoding="utf-8"))["mun"]

    def grupos(self, ibge: str) -> dict[str, int]:
        conta: dict[str, int] = {}
        for u in self.mun[ibge]["unidades"]:
            conta[u[2]] = conta.get(u[2], 0) + 1
        return conta

    def test_uberlandia_e_belo_horizonte_tem_ambulancias_a_parte(self):
        for ibge in ("3170206", "3106200"):
            self.assertGreater(self.grupos(ibge).get("Ambulância", 0), 0, ibge)

    def test_nenhuma_ambulancia_ficou_na_urgencia(self):
        sobrou = [u[1] for v in self.mun.values() for u in v["unidades"]
                  if u[2] == "Urgência" and re.search(r"\bSAMU\b|AMBULANCIA|MOTOLANCIA", u[1])]
        self.assertEqual(sobrou, [])


if __name__ == "__main__":
    unittest.main()
