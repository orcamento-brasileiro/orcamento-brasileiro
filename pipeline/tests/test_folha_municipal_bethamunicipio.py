"""Testes do robô bethamunicipio (portal Betha do município inteiro), sem rede: o robô betha é trocado por um falso."""

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import bethamunicipio

CAMARA = {"ibge": "4216305", "uf": "SC", "municipio": "São João Batista", "orgao": "camara",
          "link": "https://transparencia.betha.cloud/#/abc==/consulta/30496"}


def linha(mandato, nome, cargo):
    return Linha(ibge=4216305, uf="SC", municipio="São João Batista", orgao="camara", empresa="betha",
                 mandato=mandato, nome=nome, cargo=cargo, competencia="2026-10", bruto=100.0, liquido=80.0,
                 situacao="", fonte="x", coletado_em="2026-12-06")


class TestBethaMunicipio(unittest.TestCase):
    def test_fica_so_com_os_mandatos_do_orgao(self):
        linhas = [linha("prefeito", "P", "14 - PREFEITO MUNICIPAL"), linha("vereador", "V", "10 - VEREADOR"),
                  linha("vereador", "Q", "6 - PRESIDENTE DA CAMARA")]
        resumo = {"consulta": 30496, "meses_publicados": 1, "ultimo_mes": "2026-10", "cargos": "..."}
        with mock.patch.object(bethamunicipio.betha, "coletar", return_value=(linhas, resumo)):
            out, r = bethamunicipio.coletar(CAMARA, 12)
        self.assertEqual([x.nome for x in out], ["V", "Q"])
        self.assertEqual({x.empresa for x in out}, {"betha-municipio"})
        self.assertIn("1 linhas de mandato do outro órgão", r["consulta"])
        self.assertEqual(r["cargos"], "10 - VEREADOR; 6 - PRESIDENTE DA CAMARA")

    def test_sem_mandato_do_orgao_fica_sem_consulta(self):
        resumo = {"consulta": 1, "meses_publicados": 12, "ultimo_mes": "2026-12", "cargos": "52-PREFEITO"}
        with mock.patch.object(bethamunicipio.betha, "coletar",
                               return_value=([linha("prefeito", "P", "52-PREFEITO")], resumo)):
            with self.assertRaisesRegex(SemConsulta, "não traz folha de mandato da camara"):
                bethamunicipio.coletar(CAMARA, 12)


if __name__ == "__main__":
    unittest.main()
