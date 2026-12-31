"""Testes da conta das prefeituras (quem ganha mais que o prefeito), sem rede.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline import supersalarios_municipios as sm

MESES = ["202601", "202602", "202603", "202604"]
ENTES = [{"ente": "Areia", "cod_ibge": 2501104, "esfera": "M", "uf": "PB"}, {"ente": "Patos", "cod_ibge": 2510808, "esfera": "M", "uf": "PB"}]


def linha(mun, mes, cargo, valor, matricula, tipo="Efetivo"):
    return {"nome_municipio": mun, "codigo_unidade_gestora": "1", "descricao_unidade_gestora": f"Prefeitura Municipal de {mun}",
            "cpf_cnpj": "***.000.000-**", "tipo_cargo": tipo, "descricao_cargo": cargo, "valor_vantagem": valor, "matricula": matricula, "ano_mes": mes}


def conta(linhas):
    with mock.patch.object(sm, "_linhas", side_effect=lambda ano: linhas if ano == 2026 else []), \
         mock.patch.object(sm, "MINIMO_MUNICIPIOS", 1), mock.patch.object(sm.c, "baixar_entes", return_value=ENTES):
        return sm.montar(sm.carregar(date(2026, 5, 1)))


class TestSubsidio(unittest.TestCase):
    def test_mediana_dos_meses_da_conta(self):
        self.assertEqual(sm.subsidio({"a": 20000, "b": 20000, "c": 30000, "fora": 1}, {"a": 10000}, {"a", "b", "c"}), 20000)

    def test_sem_prefeito_na_folha(self):
        self.assertIsNone(sm.subsidio({"fora": 20000}, {"a": 10000}, {"a"}))

    def test_abaixo_do_vice_o_mes_esta_incompleto(self):
        self.assertIsNone(sm.subsidio({"a": 7096.77}, {"a": 6451.61, "b": 10000, "c": 10000}, {"a", "b", "c"}))

    def test_poucos_meses_com_o_salario_inteiro_valem(self):
        self.assertEqual(sm.subsidio({"c": 36114.25}, {"a": 24152.45, "b": 24152.45, "c": 24152.45}, {"a", "b", "c"}), 36114.25)

    def test_sem_vice_na_folha_vale_o_do_prefeito(self):
        self.assertEqual(sm.subsidio({"a": 14000}, {}, {"a"}), 14000)


class TestMeses(unittest.TestCase):
    def test_mes_com_a_folha_pela_metade_nao_conta(self):
        vinculos = {(f"M{i}", m): 100 for i in range(sm.MINIMO_MUNICIPIOS + 10) for m in ("2026-08", "2026-09", "2026-10", "2026-11")}
        for i in range(11):
            vinculos[(f"M{i}", "2026-11")] = 6   # só a câmara mandou a folha do mês
        self.assertEqual(sm.meses_completos(vinculos), ["2026-08", "2026-09", "2026-10"])

    def test_no_maximo_doze_meses(self):
        vinculos = {(f"M{i}", f"2025-{m:02d}"): 50 for i in range(sm.MINIMO_MUNICIPIOS) for m in range(1, 12)}
        vinculos |= {(f"M{i}", f"2026-{m:02d}"): 50 for i in range(sm.MINIMO_MUNICIPIOS) for m in range(1, 4)}
        meses = sm.meses_completos(vinculos)
        self.assertEqual((len(meses), meses[0], meses[-1]), (12, "2025-03", "2026-03"))


class TestConta(unittest.TestCase):
    def test_interino_de_alguns_dias_nao_vira_o_teto_da_cidade(self):
        linhas = []
        for m in MESES:
            linhas += [linha("Areia", m, "00000020 - VICEPREFEITO", "10.000", "v", "Eletivos"),
                       linha("Patos", m, "PREFEITO", "20.000", "p", "Eletivos"), linha("Patos", m, "VICE-PREFEITO", "10.000", "v", "Eletivos")]
            linhas += [linha(mun, m, "MEDICO", valor, f"m{i}") for i in range(6) for mun, valor in (("Areia", "9.000"), ("Patos", "21.000,50"))]
        linhas.append(linha("Areia", MESES[-1], "00005999 - PREFEITO INTERINO", "7.096,77", "i", "Eletivos"))
        doc = conta(linhas)
        self.assertEqual(doc["sem_prefeito"], ["Areia"])
        self.assertEqual(list(doc["municipios"]), ["2510808"])
        self.assertEqual(doc["municipios"]["2510808"]["prefeito"], 20000)
        self.assertEqual((doc["total"]["acima"], doc["total"]["excesso"], doc["total"]["municipios"]), (6, round(6 * 4 * 1000.5), 1))


if __name__ == "__main__":
    unittest.main()
