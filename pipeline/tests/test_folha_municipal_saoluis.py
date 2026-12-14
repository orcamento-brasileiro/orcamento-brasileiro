"""Robô do SIARH de São Luís (MA), sem rede: o CSV do Interactive Report e o captcha SVG."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta, so_letras
from orcamento_pipeline.folha_municipal.robos import saoluis as sl

CAB = ("Lotação;Matricula;Funcionário;Ano;Mês ;Cargo Origem;Nível;Horas Semanais;Cpf;Cargo Comissionado;"
       "Vencimento Base;Proventos;Descontos;Liquido;Admissão;Demissão")

ELEITOS = {so_letras("EDUARDO SALIM BRAIDE"): "PREFEITO",
           so_letras("ESMÊNIA MIRANDA FERREIRA DA SILVA"): "VICE-PREFEITO"}
ORGAO = {"uf": "MA", "municipio": "São Luís", "orgao": "prefeitura", "ibge": "2111300",
         "link": "https://saoluis.giap.com.br/ords/saoluis/f?p=1618:1"}


def linha(nome, cargo, bruto, liq, lot="SEMGOV", cpf="***881893**", comis=""):
    return ";".join(["SEMGOV", "56451", nome, "2026", "11", cargo, "UNICA", "40", cpf, comis, "0,00",
                     bruto, "0,00", liq, "01/12/2008", ""])


def csv(*linhas: str) -> str:
    return "\r\n".join([CAB, *linhas, ""])


class TestSaoLuis(unittest.TestCase):
    def test_codigo_do_svg(self):
        svg = ('<svg><path d="M0 15 L180 5"/><text x="15" y="55">A</text><text x="42" y="55">6</text>'
               '<text x="69" y="55">Z</text><text x="96" y="55">X</text><text x="123" y="55">9</text>'
               '<text x="150" y="55">Y</text><circle cx="1" cy="2"/></svg>')
        self.assertEqual(sl.codigo_do_svg(svg), "A6ZX9Y")

    def test_num(self):
        self.assertEqual(sl._num("25.000,00"), 25000.0)
        self.assertEqual(sl._num("18.500,22"), 18500.22)
        self.assertEqual(sl._num("0,00"), 0.0)
        self.assertIsNone(sl._num("***881893**"))
        self.assertIsNone(sl._num(""))

    def test_linhas_do_csv_nao_le_cpf(self):
        texto = csv(linha("EDUARDO SALIM BRAIDE", "PREFEITO", "25.000,00", "18.500,22", cpf="999.999.999-99"))
        r = sl.linhas_do_csv(texto)[0]
        self.assertEqual(r["nome"], "EDUARDO SALIM BRAIDE")
        self.assertEqual(r["bruto"], "25.000,00")
        self.assertNotIn("cpf", r)
        self.assertNotIn("999.999.999-99", "".join(r.values()))

    def test_prefeito_e_vice_pelo_tse_mesmo_os_dois_como_prefeito(self):
        # no portal a vice também vem com "Cargo Origem" = PREFEITO; o mandato é o do TSE
        texto = csv(
            linha("EDUARDO SALIM BRAIDE", "PREFEITO", "25.000,00", "18.500,22"),
            linha("ESMENIA MIRANDA FERREIRA DA SILVA", "PREFEITO", "22.000,00", "16.168,81"),
            linha("LUIS HENRIQUE SARDINHA ALMEIDA", "ASSESSOR TECNICO DO PREFEITO", "20.988,00", "10.354,06"),
        )
        achados = {x["cargo_tse"]: x for x in sl.eleitos_do_csv(texto, ELEITOS)}
        self.assertEqual(set(achados), {"PREFEITO", "VICE-PREFEITO"})
        self.assertEqual(achados["PREFEITO"]["nome"], "EDUARDO SALIM BRAIDE")
        self.assertEqual((achados["PREFEITO"]["bruto"], achados["PREFEITO"]["liquido"]), (25000.0, 18500.22))
        self.assertEqual(achados["VICE-PREFEITO"]["nome"], "ESMENIA MIRANDA FERREIRA DA SILVA")
        self.assertEqual((achados["VICE-PREFEITO"]["bruto"], achados["VICE-PREFEITO"]["liquido"]),
                         (22000.0, 16168.81))
        self.assertEqual(achados["VICE-PREFEITO"]["cargo_portal"], "PREFEITO")

    def test_prefere_a_linha_do_mandato_quando_o_nome_se_repete(self):
        texto = csv(
            linha("EDUARDO SALIM BRAIDE", "ASSESSOR", "1.000,00", "800,00"),
            linha("EDUARDO SALIM BRAIDE", "PREFEITO", "25.000,00", "18.500,22"),
        )
        x = sl.eleitos_do_csv(texto, {so_letras("EDUARDO SALIM BRAIDE"): "PREFEITO"})[0]
        self.assertEqual(x["cargo_portal"], "PREFEITO")
        self.assertEqual(x["bruto"], 25000.0)

    def test_mes_sem_os_dois_nao_traz_nada(self):
        texto = csv(linha("ALGUEM", "SERVICO PRESTADO", "0,00", "0,00"))
        self.assertEqual(sl.eleitos_do_csv(texto, ELEITOS), [])

    def test_camara_nao_e_esta_folha(self):
        with self.assertRaisesRegex(SemConsulta, "Câmara"):
            sl.coletar(dict(ORGAO, orgao="camara"), 1, hoje=date(2026, 12, 14))


if __name__ == "__main__":
    unittest.main()
