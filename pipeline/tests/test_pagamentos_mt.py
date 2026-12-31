"""Testes do Radar Despesa de Mato Grosso (TCE-MT), sem rede.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import fonte_recurso as fr
from orcamento_pipeline import pagamentos as pb
from orcamento_pipeline import pagamentos_mt as mt
from orcamento_pipeline.qlik import ErroQlik

CNPJ_A = "11222333000181"
CNPJ_A2 = "11222333000262"
CNPJ_B = "45997418000153"
CNPJ_MUN = "28521748000159"
CPF = "52998224725"


class TestSkin(unittest.TestCase):
    def test_codigos_de_destinacao(self):
        self.assertEqual(mt.classe_destinacao("3110000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("3120000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("3130000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("3110800"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("3120800"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("3210000"), fr.EMENDA_ESTADO)
        self.assertEqual(mt.classe_destinacao("3220000"), fr.EMENDA_ESTADO)
        self.assertEqual(mt.classe_destinacao("070000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("071000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("072000"), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_destinacao("073000"), fr.EMENDA_UNIAO)
        for codigo in ("1001750", "1002750", "1001111", "1002111", "1001112", "1002112", "0000750"):
            self.assertEqual(mt.classe_destinacao(codigo), fr.EMENDA_VEREADOR)
        self.assertIsNone(mt.classe_destinacao("1002000", "Identificação das despesas com ações e serviços públicos de saúde"))
        self.assertEqual(mt.classe_destinacao("", "Recursos de emendas parlamentares municipais"), fr.EMENDA_VEREADOR)
        self.assertEqual(mt.classe_destinacao("", "Transferências dos Estados decorrentes de emendas parlamentares"), fr.EMENDA_ESTADO)
        self.assertEqual(mt.classe_destinacao("", "Transferências da União decorrentes de emendas parlamentares"), fr.EMENDA_UNIAO)

    def test_fonte_e_destinacao_juntas(self):
        self.assertEqual(mt.classe_fonte("500", "Recursos não Vinculados de Impostos", "3210000", ""), fr.EMENDA_ESTADO)
        self.assertEqual(mt.classe_fonte("621", "", "3110000", ""), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_fonte("706", "", "", ""), fr.EMENDA_UNIAO)
        self.assertEqual(mt.classe_fonte("710", "", "", ""), fr.EMENDA_ESTADO)
        self.assertEqual(mt.classe_fonte("500", "Recursos não Vinculados de Impostos", "", ""), fr.PROPRIO)
        self.assertEqual(mt.classe_fonte("540", "", "", ""), fr.FUNDEB)
        self.assertEqual(mt.classe_fonte("600", "", "", ""), fr.UNIAO)


def linha(nome, doc, fonte="500", dest=None, grupo="3", elem="39", mod="90", orgao="SECRETARIA",
          pago=0.0, empenhado=0.0, empenhos=0, mun="CHAPADA DOS GUIMARAES"):
    return [mun, nome, doc, fonte, dest, grupo, elem, mod, orgao, pago, empenhado, empenhos]


class TestResumo(unittest.TestCase):
    def test_classifica_fontes_e_nunca_guarda_cpf(self):
        linhas = [
            linha("CONSTRUTORA A LTDA", CNPJ_A, pago=1000, empenhado=1200, empenhos=2),
            linha("CONSTRUTORA A LTDA", CNPJ_A2, pago=500, empenhado=0, empenhos=1),
            linha("SERVICOS B LTDA", CNPJ_B, fonte="621", dest="3210000", pago=700, empenhado=800, empenhos=1),
            linha("CONSTRUTORA A LTDA", CNPJ_A, fonte="706", pago=200, empenhado=200, empenhos=1),
            linha("FULANA DE TAL", "529.982.247-25", elem="36", pago=300, empenhado=300, empenhos=1),
            linha("PREFEITURA MUNICIPAL DE X", CNPJ_MUN, grupo="1", elem="11", pago=500, empenhado=500, empenhos=1),
            linha("INSTITUTO NACIONAL DO SEGURO SOCIAL", CNPJ_B, grupo="1", elem="13", pago=80, empenhado=80, empenhos=1),
            linha("BANCO DO BRASIL S/A", CNPJ_A, pago=40, empenhado=40, empenhos=1),
            linha("INSTITUTO DE PREVIDENCIA", CNPJ_A, mod="91", pago=300, empenhado=300, empenhos=1),
            linha("CONSTRUTORA A LTDA", CNPJ_A, orgao="CONSORCIO INTERMUNICIPAL DE SAUDE X", pago=999, empenhado=999, empenhos=1),
            linha("SERVICOS B LTDA", CNPJ_B, dest="1001750", pago=100, empenhado=100, empenhos=1),
            linha("SERVICOS B LTDA", CNPJ_B, dest="070000", pago=50, empenhado=50, empenhos=1),
            linha("SERVICOS B LTDA", CNPJ_B, pago=0, empenhado=250, empenhos=0),
        ]
        r, fora = mt.resumir(linhas)
        self.assertEqual(fora["linhas"], len(linhas))
        self.assertEqual(fora["consorcios"], 999)
        self.assertEqual(r["pago"], 3470)
        self.assertEqual(r["empenhado"], 3520)
        self.assertEqual(r["intra"], 300)
        self.assertEqual(r["n"], 11)
        t = dict(zip(pb.TIPOS, r["tipos"]))
        self.assertEqual(t, {"Fornecedores": 2550, "Pessoas físicas": 300, "Folha de pagamento": 500,
                             "Previdência": 80, "Dívida e bancos": 40, "Outros órgãos públicos": 0})
        self.assertEqual((r["pessoas"], r["empresas"]), (1, 2))
        self.assertEqual(r["credores"], [
            ["CONSTRUTORA A LTDA", CNPJ_A, 1700, 4],
            ["SERVICOS B LTDA", CNPJ_B, 850, 3],
        ])
        self.assertEqual(r["fontes"], [2420, 0, 0, 0, 250, 700, 100, 0, 0])
        self.assertEqual(r["deEmenda"], [
            ["SERVICOS B LTDA", CNPJ_B, 750],
            ["CONSTRUTORA A LTDA", CNPJ_A, 200],
        ])
        texto = json.dumps(r, ensure_ascii=False)
        self.assertNotIn(CPF, texto)
        self.assertNotIn("FULANA", texto)

    def test_mapa_de_descricao_ajuda_codigo_desconhecido(self):
        r, _ = mt.resumir(
            [linha("EMPRESA X LTDA", CNPJ_A, dest="9999999", pago=10, empenhado=10, empenhos=1)],
            mapa_dest={"9999999": "Transferências da União decorrentes de emendas parlamentares individuais"},
        )
        self.assertEqual(r["fontes"][fr.EMENDA_UNIAO], 10)

    def test_resumo_nao_confunde_pessoa_com_cnpj(self):
        r, _ = mt.resumir([linha("FULANO", CPF, elem="36", pago=50, empenhado=50, empenhos=1)])
        self.assertEqual((r["pessoas"], r["empresas"], r["credores"]), (1, 0, []))
        self.assertEqual(r["pago"], 50)

    def gravar_parado(self, resumo: dict) -> SystemExit:
        """`gravar` tem de parar sem escrever nada; os caminhos são de mentira, para um teste que falhe não trocar o arquivo de verdade."""
        with tempfile.TemporaryDirectory() as pasta:
            caminhos = (Path(pasta) / "site.json", Path(pasta) / "referencia.json")
            with mock.patch.object(mt.pq, "completar_nomes", return_value=0), mock.patch.object(mt.pq, "saida", return_value=caminhos):
                with self.assertRaises(SystemExit) as erro:
                    mt.gravar(2025, {"5103403": resumo}, None)
            self.assertFalse(any(c.exists() for c in caminhos))
        return erro.exception

    def test_nome_com_o_cpf_cortado_e_uma_pessoa(self):
        r, _ = mt.resumir([
            linha("FULANA DE TAL 52998224", CNPJ_A, fonte="706", pago=30, empenhado=30, empenhos=1),
            linha("BELTRANO 11.222.333", CNPJ_A, fonte="706", pago=20, empenhado=20, empenhos=1),
            linha("ASSOCIACAO DA RODOVIA MT-100", CNPJ_B, pago=10, empenhado=10, empenhos=1),
        ])
        self.assertEqual((r["pago"], r["pessoas"], r["empresas"]), (60, 1, 2))
        self.assertEqual([c[0] for c in r["credores"]], ["BELTRANO 11.222.333", "ASSOCIACAO DA RODOVIA MT-100"])
        self.assertEqual(r["deEmenda"], [["BELTRANO 11.222.333", CNPJ_A, 20]])
        self.assertNotIn("52998224", json.dumps(r))

    def test_cpf_em_qualquer_texto_do_arquivo_para_a_carga(self):
        resumo = {"pago": 1, "empenhado": 1, "n": 1, "tipos": [0] * len(pb.TIPOS), "intra": 0, "pessoas": 0, "empresas": 1,
                  "credores": [["EMPRESA A LTDA", CNPJ_A, 1, 1]], "fontes": [0] * len(fr.FONTES), "deEmenda": [],
                  "entra": f"texto com CPF {CPF}"}
        erro = self.gravar_parado(resumo)
        self.assertIn("CPF", str(erro))
        self.assertNotIn(CPF, str(erro))

    def test_guarda_contra_cpf_no_arquivo(self):
        resumo = {"pago": 1, "empenhado": 1, "n": 1, "tipos": [0] * len(pb.TIPOS), "intra": 0,
                  "pessoas": 1, "empresas": 1, "credores": [["FULANA 529.982.247-25", CNPJ_A, 1, 1]],
                  "fontes": [0] * len(fr.FONTES), "deEmenda": []}
        erro = self.gravar_parado(resumo)
        self.assertNotIn("FULANA", str(erro))   # o registro da execução é público: só a contagem


class TestSelecao(unittest.TestCase):
    def test_ano_selecionado_pelo_list_object(self):
        chamadas = []

        class SessaoFalsa:
            def chamar(self, metodo, handle, *params):
                chamadas.append((metodo, handle, params))
                if metodo == "CreateSessionObject":
                    return {"qReturn": {"qHandle": 42}}
                if metodo == "GetLayout":
                    return {"qLayout": {"qListObject": {"qDataPages": [{"qMatrix": [
                        [{"qText": "2025", "qElemNumber": 5, "qState": "X"}],
                        [{"qText": "2026", "qElemNumber": 6, "qState": "S"}],
                    ]}]}}}
                if metodo == "SelectListObjectValues":
                    return {"qSuccess": True}
                if metodo == "DestroySessionObject":
                    return {}
                raise AssertionError(metodo)

        s = SessaoFalsa()
        mt.selecionar_lista(s, 1, "Exercício", ["2025"])
        metodo, handle, params = next(c for c in chamadas if c[0] == "SelectListObjectValues")
        self.assertEqual((handle, params), (42, ("/qListObjectDef", [5], False, False)))
        self.assertEqual(chamadas[-1][0], "DestroySessionObject")
        with self.assertRaises(ErroQlik):
            mt.selecionar_lista(s, 1, "Exercício", ["2030"])


if __name__ == "__main__":
    unittest.main()
