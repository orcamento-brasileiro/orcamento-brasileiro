"""Robô de Santos (QlikView exportado para Excel), sem rede."""

from __future__ import annotations

import io
import unittest

import openpyxl

from orcamento_pipeline.folha_municipal.robos import santos as st

CAB = ["Cargo", "Nome do Servidor", "Salário Bruto", "Total Mês", "Salário Base", "Total Líquido"]
ELEITOS = {"ROGERIO PEREIRA DOS SANTOS": "PREFEITO",
           "AUDREY KLEYS CABRAL DE OLIVEIRA DINAU": "VICE-PREFEITO"}
PREF = {"uf": "SP", "municipio": "Santos", "orgao": "prefeitura", "ibge": "3548500", "link": st.CONSULTA}


def planilha(linhas: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(CAB)
    for linha in linhas:
        ws.append(linha)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestSantos(unittest.TestCase):
    def test_acha_prefeito_e_vice_e_escolhe_a_linha_do_mandato(self):
        conteudo = planilha([
            ["ACOMPANHANTE TERAPEUTICO", "Total", 413744.39, 274830.77, 4101.84, 327037.37],
            ["ACOMPANHANTE TERAPEUTICO", "RICARDO DE CARVALHO SANTOS", 88568.53, 12637.71, 4101.84, 84219.99],
            ["PREFEITO MUNICIPAL", "Total", 35000.0, 35000.0, 35000.0, 24167.38],
            ["PREFEITO MUNICIPAL", "ROGERIO PEREIRA DOS SANTOS", 35000.0, 35000.0, 35000.0, 24167.38],
            # a vice também é secretária no mesmo mês: fica a linha VICE-PREFEITO (a do mandato)
            ["SECRETARIO MUNICIPAL", "AUDREY KLEYS CABRAL DE OLIVEIRA DINAU", 29990.0, 29990.0, 28890.0, 21082.03],
            ["VICE-PREFEITO", "AUDREY KLEYS CABRAL DE OLIVEIRA DINAU", 0.0, 0.0, 16390.0, 0.0],
            # vereadora eleita que aparece com cargo de vice na folha, mas o TSE diz VEREADOR: fica de fora
            ["VICE-PREFEITO", "RENATA COSTA BRAVO OLIVEIRA", 0.0, 0.0, 13140.0, 0.0],
            # prefeito regional: o mandato() casaria com "prefeito", mas o nome não é de um eleito
            ["PREFEITO REGIONAL", "LEANDRO CAMPOS PEREIRA DOS SANTOS", 14196.14, 14196.14, 16380.0, 7389.86],
        ])
        achados = {x["cargo_tse"]: x for x in st.eleitos_da_planilha(conteudo, ELEITOS)}
        self.assertEqual(set(achados), {"PREFEITO", "VICE-PREFEITO"})
        self.assertEqual(achados["PREFEITO"]["nome"], "ROGERIO PEREIRA DOS SANTOS")
        self.assertEqual(achados["PREFEITO"]["bruto"], 35000.0)
        self.assertEqual(achados["PREFEITO"]["liquido"], 24167.38)
        self.assertEqual(achados["VICE-PREFEITO"]["bruto"], 0.0)
        self.assertEqual(achados["VICE-PREFEITO"]["liquido"], 0.0)

    def test_sem_a_linha_do_mandato_usa_a_outra_do_mesmo_nome(self):
        sem_vice = {"AUDREY KLEYS CABRAL DE OLIVEIRA DINAU": "VICE-PREFEITO"}
        conteudo = planilha([
            ["SECRETARIO MUNICIPAL", "AUDREY KLEYS CABRAL DE OLIVEIRA DINAU", 29990.0, 29990.0, 28890.0, 21082.03],
            ["VEREADOR", "FULANO DE TAL", 10000.0, 10000.0, 9000.0, 8000.0],
        ])
        achados = st.eleitos_da_planilha(conteudo, sem_vice)
        self.assertEqual(len(achados), 1)
        self.assertEqual(achados[0]["bruto"], 29990.0)

    def test_ultimos_meses_atravessa_o_ano(self):
        self.assertEqual(st._ultimos_meses(2026, 2, 4), [
            (2026, "Fevereiro"), (2026, "Janeiro"), (2025, "Dezembro"), (2025, "Novembro")])
        self.assertEqual(st._numero_mes("Março"), 3)
        self.assertEqual(st._numero_mes("novembro"), 11)
        self.assertIsNone(st._numero_mes("13° Salário"))

    def test_linha_guarda_o_cargo_do_tse(self):
        linha = st._linha(PREF, "2026-11", {"nome": "ROGERIO PEREIRA DOS SANTOS", "cargo_tse": "PREFEITO",
                                            "bruto": 35000.0, "liquido": 24167.38}, "2026-12-13")
        self.assertEqual(linha.empresa, "santos")
        self.assertEqual(linha.mandato, "prefeito")
        self.assertEqual(linha.cargo, "PREFEITO")
        self.assertEqual(linha.competencia, "2026-11")
        self.assertEqual(linha.bruto, 35000.0)


if __name__ == "__main__":
    unittest.main()
