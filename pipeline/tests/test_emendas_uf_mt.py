"""Testes do leitor de Mato Grosso (emendas_uf/mt.py)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import mt

MUN = {"5103254": ["Colniza", "MT"], "5103403": ["Cuiabá", "MT"]}

COLNIZA, CUIABA = 5103254, 5103403


def linha(emp, liq, pago, modalidade="Transferências a Municípios - Fundo a Fundo", proponente=None, objeto=None):
    return {"valr_emp_liquido": str(emp), "total_valr_liq": str(liq), "total_valr_nob": str(pago), "proponente": proponente, "objeto": objeto,
            "ds_modalidade_aplicacao_fiplan": modalidade}


class MatoGrosso(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        arq = Path(self.pasta.name) / "nomes.json"
        arq.write_text(json.dumps({"mun": MUN}), encoding="utf-8")
        self.troca = mock.patch.object(ct, "NOMES", arq)
        self.troca.start()
        ct._nomes.cache_clear()

    def tearDown(self):
        self.troca.stop()
        ct._nomes.cache_clear()
        self.pasta.cleanup()

    def test_autor(self):
        self.assertEqual(mt.autor("Dep. Fabio Tardin - Fabinho"), "Fabio Tardin")
        self.assertEqual(mt.autor("Dep. Dr. Eugênio"), "Dr. Eugênio")
        self.assertEqual(mt.autor("Lideranças Partidárias"), "Lideranças Partidárias")

    def test_credores_sem_pessoa_e_do_mesmo_orgao(self):
        def empenho(numero, orgao, credor, cnpj):
            return {"numero_empenho": numero, "unidade_orcamentaria": orgao, "processo_administrativo_fiplan": "7/2025", "credor": credor,
                    "cpf_cnpj": cnpj, "saldo_empenhado": "10.00", "saldo_pago": "5.00", "descricao_empenho": "REPASSE"}
        achados = mt.credores([empenho("1", "FUNDO ESTADUAL DE SAÚDE", "FMS DE COLNIZA ", "11.111.111/0001-11"),
                               empenho("1", "FUNDO ESTADUAL DE SAÚDE", "FMS DE COLNIZA ", "11.111.111/0001-11"),
                               empenho("2", "FUNDO ESTADUAL DE SAÚDE", "FULANO DE TAL", "***.111.111-**"),
                               empenho("3", "MATO GROSSO PREVIDÊNCIA", "FUNDO DE CUIABA", "11.111.111/0001-11")],
                              {mt.processo("FUNDO ESTADUAL DE SAUDE", "7/2025")})
        self.assertEqual(achados, {"FUNDO ESTADUAL DE SAUDE|7/2025": [["FMS DE COLNIZA", 10.0, 5.0, None]]})

    def test_cidade(self):
        colniza, cuiaba = ["FMS DE COLNIZA", 10.0, 10.0, None], ["FMS DE CUIABÁ", 20.0, 20.0, None]
        self.assertEqual(mt.cidade(linha(10, 10, 10), [colniza]), COLNIZA)
        self.assertEqual(mt.cidade(linha(20, 20, 20), [colniza, cuiaba]), CUIABA)
        self.assertIsNone(mt.cidade(linha(30, 30, 30), [colniza, cuiaba]))
        self.assertEqual(mt.cidade(linha(1, 1, 1, proponente="PREFEITURA MUNICIPAL DE COLNIZA"), []), COLNIZA)
        self.assertEqual(mt.cidade(linha(1, 1, 1), [["INSTITUTO X", 1.0, 1.0, CUIABA]]), CUIABA)

    def test_indicado(self):
        self.assertEqual(mt.indicado(linha(10, 0, 0), [], True), 10)
        # empenho contado duas vezes: vale o do recebedor
        self.assertEqual(mt.indicado(linha(6e6, 3e6, 4e5), [["FMS DE COLNIZA", 3e6, 4e5, None]], True), 3e6)
        # contrato inteiro do órgão numa linha de emenda: vale o pago
        self.assertEqual(mt.indicado(linha(2.9e10, 1.7e7, 5.9e6, "Aplicações Diretas"), [["DETRAN", 3e9, 5.9e6, None]], True), 5.9e6)


if __name__ == "__main__":
    unittest.main()
