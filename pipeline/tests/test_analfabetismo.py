"""Analfabetismo (analfabetismo.py): a conta por faixa de idade e a cópia versionada."""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline import analfabetismo as a


def resposta(ano: str, *series: tuple[str, str, dict[str, str]]) -> list[dict]:
    """Uma resposta da API: (alfabetização, idade, {lugar: valor})."""
    return [{"resultados": [
        {"classificacoes": [{"id": "287", "categoria": {idade: ""}}, {"id": "59", "categoria": {alfabetizacao: ""}}],
         "series": [{"localidade": {"id": k}, "serie": {ano: v}} for k, v in valores.items()]}
        for alfabetizacao, idade, valores in series]}]


class SomarFaixa(unittest.TestCase):
    def test_soma_as_idades_e_tira_as_alfabetizadas(self):
        r = resposta("2010", (a.TOTAL, "93086", {"1": "100"}), (a.ALFABETIZADAS, "93086", {"1": "90"}),
                     (a.TOTAL, "93087", {"1": "50"}), (a.ALFABETIZADAS, "93087", {"1": "45"}))
        self.assertEqual(a.somar_faixa(r, "2010"), {"1": [150, 15]})

    def test_traco_e_zero_e_cidade_sem_censo_fica_de_fora(self):
        r = resposta("2010", (a.TOTAL, "6653", {"1": "-", "2": "..."}), (a.ALFABETIZADAS, "6653", {"1": "-", "2": "..."}))
        self.assertEqual(a.somar_faixa(r, "2010"), {"1": [0, 0]})

    def test_valor_omitido_nao_vira_zero(self):
        with self.assertRaises(ValueError):
            a.somar_faixa(resposta("2022", (a.TOTAL, "3000", {"1": "X"})), "2022")


class CopiaVersionada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(a.REFERENCIA.read_text(encoding="utf-8"))

    def test_todas_as_cidades_e_estados(self):
        censo, pnad = self.doc["censo"], self.doc["pnad"]
        self.assertEqual((len(censo["mun"]), len(censo["uf"]), len(pnad["uf"])), (5570, 27, 27))
        self.assertTrue(all("2022" in x for x in censo["mun"].values()))
        self.assertEqual(sum("2010" not in x for x in censo["mun"].values()), 5)   # as instaladas em 2013

    def test_as_cidades_somam_o_estado_e_os_estados_somam_o_brasil(self):
        censo = self.doc["censo"]
        for ano in a.CENSOS:
            for uf, linha in censo["uf"].items():
                cidades = [x[ano] for k, x in censo["mun"].items() if k[:2] == uf and ano in x]
                self.assertEqual([sum(v) for v in zip(*cidades)], linha[ano], (uf, ano))
            self.assertEqual([sum(v) for v in zip(*(x[ano] for x in censo["uf"].values()))], censo["br"][ano])

    def test_brasil_igual_ao_que_o_ibge_divulgou(self):
        br = self.doc["censo"]["br"]
        self.assertAlmostEqual(a.taxa(br["2010"]), 0.096, delta=0.0005)
        self.assertAlmostEqual(a.taxa(br["2022"]), 0.070, delta=0.0005)
        pnad = self.doc["pnad"]
        self.assertEqual(pnad["br"]["taxa"][pnad["anos"].index(2022)], 5.6)


if __name__ == "__main__":
    unittest.main()
