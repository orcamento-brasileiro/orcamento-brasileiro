"""Testes do leitor de Goiás (emendas_uf/go.py), com textos dos arquivos do estado."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import go

MUN = {"5208707": ["Goiânia", "GO"], "5221403": ["Trindade", "GO"], "5211008": ["Itapirapuã", "GO"], "5211800": ["Jandaia", "GO"],
       "5218300": ["Posse", "GO"]}


def linha(texto, credor="", modalidade="TRANSFERÊNCIAS A INSTITUIÇÕES PRIVADAS SEM FINS LUCRATIVOS"):
    return {"texto": texto, "credor": credor, "modalidade": modalidade}


class Goias(unittest.TestCase):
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

    def test_deputado(self):
        for texto, nome in [
            ("Emenda Parlamentar Impositiva número 837.10 Município GOIÂNIA Deputado DRA. ZELI Objeto da Emenda", "Zeli"),
            ("Numero 1607 Municipio POSSE Deputada(o) BIA DE LIMA.Objeto da Emenda", "Bia de Lima"),
            ("Municipio SENADOR CANEDO Depu tada(o) RICARDO QUIRINO. Objeto da Emenda", "Quirino"),
            ("Município IPAMERI - GO. Depu- tado (a) AMAURI RIBEIRO. Objeto da emenda", "Amauri Ribeiro"),
            ("EMENDA PARLAMENTAR IMPOSITIVA Nº 1028.14 DO DEPUTADO ESTADUAL KARLOS MÁRCIO VIEIRA CABRAL, PARA", "Karlos Cabral"),
            ("Município PIRANHAS Deputado (a) ANTÔNIO ROBERTO OTONI GOMIDE. Objeto", "Antônio Gomide"),
            ("nº 713.6 do Dep. Estadual Wilde Cambão. Requisição", "Wilde Cambão"),
            ("Município POSSE Deputado FULANO DE TAL. Objeto da emenda", "FULANO DE TAL"),
            ("Repasse complementar relativa à contrapartida da Emenda Parlamentar Impositiva nº 1538/2023", ""),
        ]:
            self.assertEqual(go.deputado(texto), nome, msg=texto)

    def test_cidade(self):
        def ibge_de(nome, uf):
            return None
        goiania, trindade, itapirapua = 5208707, 5221403, 5211008
        self.assertEqual(go.cidade(linha("Município GOIÂNIA -GO. Deputado (a) VETER MARTINS"), ibge_de), goiania)
        self.assertEqual(go.cidade(linha("Município TRINDADE GOIAS Deputado HENRIQUE CESAR"), ibge_de), trindade)
        self.assertIsNone(go.cidade(linha("Município N/A Deputado CHARLES BENTO"), ibge_de))
        # O repasse foi para o fundo de outra cidade: vale quem recebeu.
        self.assertEqual(go.cidade(linha("Município JANDAIA Deputado JULIO PINA Objeto", "FUNDO MUNICIPAL DE SAUDE DE ITAPIRAPUA",
                                         "TRANSFERÊNCIAS A MUNICÍPIOS - FUNDO A FUNDO"), ibge_de), itapirapua)

    def test_so_emenda_estadual(self):
        base = {"Unidade Orçamentária": "FES", "Modalidade de Aplicação": "TRANSFERÊNCIAS A MUNICÍPIOS", "Nome/Razão Social do Credor": "FMS",
                "Data do Repasse": "04/05/2026", "Valor do Pagamento (R$)": "10,5", "CPF/CNPJ": "1"}
        lidas = go.arruma([base | {"DESCRICAO": "Emenda  Parlamentar 1", "Fonte de Recursos": "15000100"},
                           base | {"DESCRICAO": "Emenda parlamentar federal", "Fonte de Recursos": "26000232"},
                           base | {"DESCRICAO": "Convênio", "Fonte de Recursos": "15000100"}])
        self.assertEqual([r["texto"] for r in lidas], ["Emenda Parlamentar 1"])
        self.assertNotIn("CPF/CNPJ", lidas[0])
        with self.assertRaises(ValueError):
            go.arruma([{"linha": "2003"}])


if __name__ == "__main__":
    unittest.main()
