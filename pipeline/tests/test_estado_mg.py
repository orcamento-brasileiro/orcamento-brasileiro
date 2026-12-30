"""Gasto de Minas por município (estado_mg.py): o programa recusa a fonte quando as listas de nomes vêm incompletas."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline import estado_mg as mg

IBGE = {"BELO HORIZONTE": "3106200", "UBERLANDIA": "3170206"}
LISTAS = {
    "dm_municipio_plan": [{"id_municipio": "1", "nome": "BELO HORIZONTE"}, {"id_municipio": "2", "nome": "UBERLÂNDIA"},
                          {"id_municipio": "9", "nome": "DIVERSOS MUNICÍPIOS - ESTADUAL"}],
    "dm_funcao_plan": [{"id_funcao": "10", "cd_funcao": "10", "nome": "SAÚDE"}, {"id_funcao": "12", "cd_funcao": "12", "nome": "EDUCAÇÃO"}],
    "dm_programa_plan": [{"id_programa": "1", "nome": "PROGRAMA"}],
    "dm_orgao_plan": [{"id_orgao": "1", "nome": "ORGAO"}],
}


def gasto(municipio: str, funcao: str, valor: float) -> dict:
    return {"ano_ppag": "2025", "vr_realizado": str(valor), "id_tipo_orcam": "1", "id_tipo_acao": "1",
            "id_municipio": municipio, "id_funcao": funcao, "id_programa": "1", "id_orgao": "1"}


GASTOS = [gasto("1", "10", 60e9), gasto("2", "12", 40e9), gasto("9", "12", 20e9)]


class FonteIncompleta(unittest.TestCase):
    def conferir(self, gastos=GASTOS, **trocas):
        tabelas = {**LISTAS, "ft_plan_acao_ppag": gastos, **trocas}
        with mock.patch.object(mg, "ler", lambda nome: iter(tabelas[nome])):
            mun, tot, _ = mg.resumir(2025, IBGE)
        mg.conferir(2025, mun, tot)
        return mun, tot

    def test_fonte_inteira_passa(self):
        mun, tot = self.conferir()
        self.assertEqual(set(mun), {"3106200", "3170206"})
        self.assertEqual(tot["sem_municipio"], 0)
        self.assertEqual(tot["diversos_estado"], 20e9)

    def test_lista_de_municipios_com_uma_linha_para(self):
        with self.assertRaisesRegex(SystemExit, "município que não está na lista"):
            self.conferir(dm_municipio_plan=LISTAS["dm_municipio_plan"][:1])

    def test_lista_de_areas_com_uma_linha_para(self):
        with self.assertRaisesRegex(SystemExit, "área que não está na lista"):
            self.conferir(dm_funcao_plan=LISTAS["dm_funcao_plan"][:1])

    def test_pouco_dinheiro_sem_nome_nao_para(self):
        self.conferir([*GASTOS, gasto("777", "10", 0.2e9), gasto("1", "99", 0.2e9)])

    def test_ano_incompleto_para(self):
        with self.assertRaisesRegex(SystemExit, "ano incompleto"):
            self.conferir([gasto("1", "10", 5e9)])


if __name__ == "__main__":
    unittest.main()
