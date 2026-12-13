"""Robô de Curitiba (exportação CSV do Meta4), sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.robos import curitiba as cb

CAB = ("Nome;Cargo;Lotação;Remuneração Bruta;Remuneração Líquida;CPF;Origem;")
ELEITOS = {"EDUARDO PIMENTEL SLAVIERO": "PREFEITO",
           "PAULO EDUARDO LIMA MARTINS": "VICE-PREFEITO"}
PREF = {"uf": "PR", "municipio": "Curitiba", "orgao": "prefeitura", "ibge": "4106902", "link": cb.CONSULTA}


def csv(*linhas: str) -> str:
    return "\r\n".join([CAB, *linhas, ""])


class TestCuritiba(unittest.TestCase):
    def test_acha_prefeito_e_vice_e_escolhe_a_linha_do_mandato(self):
        texto = csv(
            "EDUARDO PIMENTEL SLAVIERO;PREFEITO;GABINETE DO PREFEITO;R$ 29.720,83;R$ 21.896,40;111;",
            # o vice aparece também como secretário no mesmo mês: fica a linha do gabinete do vice
            "PAULO EDUARDO LIMA MARTINS;SECRETARIO MUNICIPAL;SECRETARIA MUNICIPAL X;R$ 30.000,00;R$ 22.000,00;222;",
            "PAULO EDUARDO LIMA MARTINS;CEDIDO DE OUTROS ORGÃOS;GABINETE DO VICE-PREFEITO;R$ 24.915,59;R$ 17.500,60;222;",
            # não é eleito, mesmo com cargo que parece mandato
            "LEANDRO CAMPOS PEREIRA;PREFEITO REGIONAL;REGIONAL X;R$ 14.196,14;R$ 7.389,86;333;",
        )
        achados = {x["cargo_tse"]: x for x in cb.eleitos_do_csv(texto, ELEITOS)}
        self.assertEqual(set(achados), {"PREFEITO", "VICE-PREFEITO"})
        self.assertEqual(achados["PREFEITO"]["nome"], "EDUARDO PIMENTEL SLAVIERO")
        self.assertEqual(achados["PREFEITO"]["bruto"], 29720.83)
        self.assertEqual(achados["PREFEITO"]["liquido"], 21896.40)
        self.assertEqual(achados["VICE-PREFEITO"]["cargo_portal"], "CEDIDO DE OUTROS ORGÃOS")
        self.assertEqual(achados["VICE-PREFEITO"]["bruto"], 24915.59)
        self.assertEqual(achados["VICE-PREFEITO"]["liquido"], 17500.60)

    def test_prefere_o_cargo_do_mandato_quando_o_mesmo_nome_repete(self):
        texto = csv(
            "EDUARDO PIMENTEL SLAVIERO;ASSESSOR;SECRETARIA X;R$ 1.000,00;R$ 800,00;111;",
            "EDUARDO PIMENTEL SLAVIERO;PREFEITO;GABINETE DO PREFEITO;R$ 29.720,83;R$ 21.896,40;111;",
        )
        x = cb.eleitos_do_csv(texto, {"EDUARDO PIMENTEL SLAVIERO": "PREFEITO"})[0]
        self.assertEqual(x["cargo_portal"], "PREFEITO")
        self.assertEqual(x["bruto"], 29720.83)

    def test_cpf_nao_e_lido(self):
        texto = csv("EDUARDO PIMENTEL SLAVIERO;PREFEITO;GABINETE DO PREFEITO;R$ 29.720,83;R$ 21.896,40;999.999.999-99;")
        x = cb.eleitos_do_csv(texto, {"EDUARDO PIMENTEL SLAVIERO": "PREFEITO"})[0]
        self.assertNotIn("cpf", x)
        self.assertEqual(cb.linhas_do_csv(texto)[0]["nome"], "EDUARDO PIMENTEL SLAVIERO")

    def test_valores_em_reais(self):
        self.assertEqual(cb._num("R$ 29.720,83"), 29720.83)
        self.assertEqual(cb._num("1.234"), 1234.0)
        self.assertEqual(cb._num("4097,5"), 4097.5)
        self.assertEqual(cb._num("1234.56"), 1234.56)
        self.assertIsNone(cb._num(""))

    def test_mes_anterior_atravessa_o_ano(self):
        self.assertEqual(cb._mes_anterior(2026, 11), (2026, 10))
        self.assertEqual(cb._mes_anterior(2026, 1), (2025, 12))

    def test_linha_guarda_o_cargo_do_tse(self):
        linha = cb._linha(PREF, "2026-11", {"nome": "PAULO EDUARDO LIMA MARTINS", "cargo_tse": "VICE-PREFEITO",
                                            "cargo_portal": "CEDIDO DE OUTROS ORGÃOS", "bruto": 24915.59,
                                            "liquido": 17500.60}, "2026-12-13")
        self.assertEqual(linha.empresa, "curitiba")
        self.assertEqual(linha.mandato, "vice-prefeito")
        self.assertEqual(linha.cargo, "VICE-PREFEITO")
        self.assertEqual(linha.competencia, "2026-11")
        self.assertEqual(linha.bruto, 24915.59)
        self.assertEqual(linha.situacao, "ATIVO")

    def test_colunas_diferentes_viram_sem_consulta(self):
        from orcamento_pipeline.folha_municipal.comum import SemConsulta

        with self.assertRaises(SemConsulta):
            cb.linhas_do_csv("Nome;Outra;Coisa;\nFULANO;1;2;\n")


if __name__ == "__main__":
    unittest.main()
