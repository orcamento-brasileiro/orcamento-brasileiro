"""O gasto obrigatório (gasto_obrigatorio.py): a leitura da planilha do Tesouro e as contas do arquivo de referência."""

from __future__ import annotations

import copy
import io
import json
import unittest

import openpyxl

from orcamento_pipeline import gasto_obrigatorio as go


def planilha(linhas: list[tuple], aba: str = "2.2") -> bytes:
    """Uma planilha mínima no formato do RTN: título, cabeçalho "Discriminação" com os anos e as linhas."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = aba
    ws.append(["Tabela 2.2"])
    ws.append(["Discriminação", 2024, 2025])
    for l in linhas:
        ws.append(list(l))
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


class Leitura(unittest.TestCase):
    def test_le_as_linhas_pelo_inicio_do_rotulo_em_bilhoes(self):
        xlsx = planilha([
            ("4. DESPESA TOTAL 2/", 2204711.3, 2394249.6),
            ("4.1  Benefícios Previdenciários", 938544.5, 1026872.5),
            ("4.1.1 Benefícios Previdenciários - Urbano 3/", 741616.6, 808101.3),
        ])
        linhas = {"4. despesa total": "total", "4.1 beneficios previdenciarios": "inss",
                  "4.1.1 beneficios previdenciarios urbano": "inss_urbano"}
        lido = go.ler_aba(xlsx, "2.2", linhas, 1 / 1000, 1)
        self.assertEqual(lido, {"anos": [2024, 2025], "total": [2204.7, 2394.2], "inss": [938.5, 1026.9],
                                "inss_urbano": [741.6, 808.1]})

    def test_o_travessao_do_rotulo_nao_atrapalha(self):
        xlsx = planilha([("1.3 -  Arrecadação Líquida para o RGPS", 641155.5, 709714.3)])
        lido = go.ler_aba(xlsx, "2.2", {"1.3 arrecadacao liquida para o rgps": "contribuicao"}, 1 / 1000, 1)
        self.assertEqual(lido["contribuicao"], [641.2, 709.7])

    def test_a_linha_de_cima_nao_pega_o_valor_da_linha_de_dentro(self):
        xlsx = planilha([("4.3.01.1 Abono", 28291.3, 30919.0), ("4.3.01 Abono e Seguro Desemprego", 80712.4, 87843.5)])
        lido = go.ler_aba(xlsx, "2.2", {"4.3.01 abono e seguro desemprego": "abono_seguro", "4.3.01.1 abono": "abono"},
                          1 / 1000, 1)
        self.assertEqual((lido["abono_seguro"], lido["abono"]), ([80.7, 87.8], [28.3, 30.9]))

    def test_linha_que_falta_e_erro(self):
        with self.assertRaisesRegex(ValueError, "linhas não encontradas"):
            go.ler_aba(planilha([("4. DESPESA TOTAL", 1.0, 2.0)]), "2.2", {"4.1 beneficios": "inss"}, 1, 1)

    def test_celula_sem_numero_vira_vazio(self):
        lido = go.ler_aba(planilha([("4. DESPESA TOTAL", "-", 2000.0)]), "2.2", {"4. despesa total": "total"}, 1 / 1000, 1)
        self.assertEqual(lido["total"], [None, 2.0])


class Referencia(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(go.REFERENCIA.read_text(encoding="utf-8"))

    def test_o_arquivo_de_referencia_fecha(self):
        self.assertEqual(go.conferir(self.doc), [])

    def test_o_manual_guardado_e_o_que_esta_no_arquivo(self):
        manual = json.loads(go.MANUAL.read_text(encoding="utf-8"))
        for bloco in ("previdencia", "minimo", "regras"):
            self.assertEqual(self.doc[bloco], manual[bloco])

    def test_de_cada_cem_reais_de_2025(self):
        self.assertEqual(go.de_cada_cem(self.doc, "inss", 2025), 42.9)
        self.assertEqual(go.de_cada_cem(self.doc, "pessoal", 2025), 16.8)
        self.assertEqual(go.de_cada_cem(self.doc, "escolha", 2025), 8.6)
        self.assertEqual(go.obrigatorio(self.doc, 2025), 2189.3)

    def test_as_duas_abas_cobrem_os_mesmos_anos(self):
        n = len(self.doc["anos"])
        for bloco in ("bi", "pib"):
            for chave, serie in self.doc[bloco].items():
                self.assertEqual(len(serie), n, f"{bloco}.{chave}")
        self.assertEqual(set(self.doc["pib"]), set(go.NO_PIB))

    def test_sete_de_cada_dez_beneficios_valem_um_salario_minimo(self):
        p = self.doc["previdencia"]
        self.assertAlmostEqual(p["faixas"]["um"] / p["beneficios"], 0.6913, places=4)

    def test_a_conferencia_pega_soma_que_nao_fecha(self):
        doc = copy.deepcopy(self.doc)
        doc["bi"]["inss_rural"][-1] += 5
        doc["previdencia"]["faixas"]["um"] += 1
        doc["minimo"]["custo_por_real"]["bpc"] += 1
        erros = go.conferir(doc)
        self.assertEqual(len(erros), 3)
        self.assertIn("INSS urbano e rural", erros[0])
        self.assertIn("faixas", erros[1])
        self.assertIn("custo por real", erros[2])

    def test_ano_em_que_o_tesouro_nao_abre_a_linha_nao_e_erro(self):
        doc = copy.deepcopy(self.doc)
        j = doc["anos"].index(2015)
        doc["bi"]["abono"][j] = doc["bi"]["seguro"][j] = 0
        self.assertEqual(go.conferir(doc), [])

    def test_sem_o_que_o_governo_escolhe_no_ultimo_ano_e_erro(self):
        doc = copy.deepcopy(self.doc)
        doc["bi"]["escolha"][-1] = 0
        self.assertTrue(any("falta o que o governo escolhe" in e for e in go.conferir(doc)))


if __name__ == "__main__":
    unittest.main()
