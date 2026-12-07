"""Testes do robô da Fintel, sem rede: o endereço da API, a entidade e o cargo pelo nome (TSE 2024).

    uv run -q python -m unittest tests.test_folha_municipal_fintel
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fintel

CAMARA = {"ibge": "3303609", "uf": "RJ", "municipio": "Paracambi", "orgao": "camara",
          "link": "https://paracambi.fintel.com.br/remuneracaoServidores/entidade/3"}
PREF = {**CAMARA, "orgao": "prefeitura", "link": "https://paracambi.fintel.com.br/"}
ELEITOS = [("PREFEITO", "ANDRE LUIZ RAMALHO CECILIANO"), ("VICE-PREFEITO", "FULANO DE TAL"),
           ("VEREADOR", "GUILHERME PROVENCANO DOS REIS LEAL"), ("VEREADOR", "MARIA DA SILVA")]


class FintelFalsa(fintel.Fintel):
    def __init__(self, folhas):
        self.portal, self._api, self.folhas = "https://paracambi.fintel.com.br", "https://api/", folhas

    def dados(self, rota, form=None):
        if rota == "listarEntidades":
            return [{"cod_entidade": 3, "nom_entidade": "CAMARA MUNICIPAL DE PARACAMBI"},
                    {"cod_entidade": 4, "nom_entidade": "PREFEITURA MUNICIPAL DE PARACAMBI"}]
        if rota.startswith("listarExercicio/"):
            return [{"exercicio": 2026}, {"exercicio": 2025}]
        return self.folhas.get((rota, form["entidade"], form["exercicio"], form["mes"]), [])


class TesteFintel(unittest.TestCase):
    def test_host_da_api(self):
        js = 'x=1,VITE_PSSWD,a="gestao.paracambi.ccanet.com.br",b=2'
        self.assertEqual(fintel.host_da_api(js), "gestao.paracambi.ccanet.com.br")
        with self.assertRaises(SemConsulta):
            fintel.host_da_api("nada aqui")

    def test_escolher_entidade(self):
        ents = FintelFalsa({}).entidades()
        self.assertEqual(fintel.escolher_entidade(ents, "camara", "3")["cod_entidade"], 3)
        self.assertEqual(fintel.escolher_entidade(ents, "prefeitura", None)["cod_entidade"], 4)

    def test_cargo_pelo_nome_aceita_abreviacao(self):
        self.assertTrue(fintel.cargo_pelo_nome("GUILHERME PROVENCANO DOS R LEAL", ELEITOS, {"VEREADOR"})
                        .startswith("VEREADOR"))
        self.assertEqual(fintel.cargo_pelo_nome("ANDRE LUIZ RAMALHO CECILIANO", ELEITOS, {"VEREADOR"}), "")

    def test_coletar_camara(self):
        folhas = {("remuneracaoServidores", "3", 2026, "10"): [
            {"nom_cgm": "GUILHERME PROVENCANO DOS R LEAL", "descricao_cargo": "-", "provento": "9000.00",
             "liquido": "7000.50"},
            {"nom_cgm": "MARIA DA SILVA", "provento": 9000, "liquido": 7100},
            {"nom_cgm": "JOSE ASSESSOR", "provento": 3000, "liquido": 2500}]}
        linhas, resumo = fintel.coletar(CAMARA, 1, FintelFalsa(folhas), ELEITOS, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.competencia, x.bruto) for x in linhas],
                         [("GUILHERME PROVENCANO DOS R LEAL", "vereador", "2026-10", 9000.0),
                          ("MARIA DA SILVA", "vereador", "2026-10", 9000.0)])
        self.assertEqual(linhas[0].liquido, 7000.5)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_coletar_prefeitura_deixa_vereador_de_fora(self):
        folhas = {("remuneracaoServidores", "4", 2026, "11"): [
            {"nom_cgm": "ANDRE LUIZ RAMALHO CECILIANO", "provento": "32249.77", "liquido": "23573.46"},
            {"nom_cgm": "MARIA DA SILVA", "provento": 5000, "liquido": 4000}]}
        linhas, _ = fintel.coletar(PREF, 1, FintelFalsa(folhas), ELEITOS, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in linhas],
                         [("ANDRE LUIZ RAMALHO CECILIANO", "prefeito", 32249.77)])

    def test_sem_eleitos(self):
        with self.assertRaises(SemConsulta):
            fintel.coletar(CAMARA, 1, FintelFalsa({}), [], hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
