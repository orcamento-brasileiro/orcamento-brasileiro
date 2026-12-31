"""Testes da cidade citada num texto livre (cidade_no_texto.py), com frases dos portais dos estados."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct

MUN = {"2510808": ["Patos", "PB"], "2513703": ["Santa Cruz", "PB"], "2504009": ["Campina Grande", "PB"], "2510204": ["Nova Olinda", "PB"],
       "5208004": ["Formosa", "GO"], "5208905": ["Goiás", "GO"], "5218102": ["Porteirão", "GO"], "5208707": ["Goiânia", "GO"],
       "1100015": ["Alta Floresta D'Oeste", "RO"], "1100288": ["Rolim de Moura", "RO"], "2929800": ["Saúde", "BA"],
       "2921708": ["Morro do Chapéu", "BA"], "4315602": ["Rio Grande", "RS"], "4302204": ["Boa Vista do Buricá", "RS"],
       "2200301": ["Alto Longá", "PI"], "2211001": ["Teresina", "PI"],
       "2211308": ["Valença do Piauí", "PI"], "2201150": ["Baixa Grande do Ribeiro", "PI"], "2512804": ["Remígio", "PB"], "2510402": ["Olho d'Água", "PB"]}


class CidadeNoTexto(unittest.TestCase):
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

    def confere(self, uf, casos):
        for t, ibge in casos:
            self.assertEqual(ct.cidade_no_texto(t, uf), ibge, msg=t)

    def test_acha(self):
        self.confere("PB", [("Transferir os recursos para a Prefeitura Municipal de PATOS-PB para a aquisição de uma ambulância", 2510808),
                            ("FUNDO MUNICIPAL DE SAÚDE DE CAMPINA GRANDE", 2504009), ("Festa de São João em Nova Olinda", 2510204),
                            ("APAE de Patos", 2510808)])
        self.confere("GO", [("Emenda Parlamentar Impositiva número 1172.1 Município PORTEIRAO Deputado (a) TALLES", 5218102),
                            ("RECURSOS AO FUNDO MUNICIPAL DE SAÚDE DE FORMOSA - GO", 5208004), ("Município de Goiás", 5208905)])
        self.confere("RO", [("Fundo Municipal de Saúde de Alta Floresta do Oeste", 1100015), ("PREFEITURA DE ALTA FLORESTA D OESTE", 1100015)])
        self.confere("PI", [("MUNICÍPIO DE ALTO LONGÁ - PI E REGIÕES ADJACENTES", 2200301)])
        self.confere("BA", [("Prefeitura Municipal de Saúde", 2929800)])

    def test_grafias(self):
        self.confere("PB", [("Transferir para omunicípiode REMÍGIO, os recursos", 2512804), ("município de Olho DÁgua (PB)", 2510402)])
        self.confere("PI", [("FUNDO MUNIC.DE SAUDE VALENÇA", 2211308), ("Prefeitura de Valença", 2211308)])

    def test_coluna(self):
        ibge_de = lambda nome, uf: 2211001 if nome == "TEERESINA" else None      # o casador aceita o nome parecido
        for t, ibge in [("MUNICÍPIO DE VALENÇA-PI", 2211308), ("Teresina", 2211001), ("TEERESINA PI", 2211001), ("Baixa Grande", 2201150),
                        ("Teresina, Alto Longá e Valença", None), ("Estado do Piauí", None), ("Vários municípios", None)]:
            self.assertEqual(ct.cidade_da_coluna(t, "PI", ibge_de), ibge, msg=t)

    def test_lista_vale_junta(self):
        self.confere("PB", [("evento cultural nos municípios vizinhos: Patos, Remígio e Campina Grande/PB", None), ("Patos, Remígio e Campina Grande (PB)", None),
                            ("Festa em Patos e Remígio", None), ("Patos/PB e Remígio", None), ("município de Patos", 2510808)])
        self.assertEqual(ct.cidades_no_texto("Patos, Remígio e Campina Grande (PB)", "PB"), [2510808, 2512804, 2504009])
        self.assertEqual(ct.cidades_no_texto("Festa em Patos e Remígio", "PB"), [2510808, 2512804])

    def test_nao_chuta(self):
        self.confere("PB", [("Instituto Santa Cruz, compra de cadeiras", None), ("Prefeitura de Santa Cruz-PE", None),
                            ("Municípios de Patos e Campina Grande", None), ("", None)])
        self.confere("GO", [("Secretaria de Estado da Saúde do Estado de Goiás", None), ("Associação Formosa de Dança", None)])
        self.confere("BA", [("Secretaria Municipal de Saúde", None), ("Fundo Municipal de Saúde de Morro do Chapéu", 2921708)])
        self.confere("RS", [("Governo do Rio Grande do Sul", None), ("Prefeitura Municipal de Rio Grande", 4315602)])

    def test_lista(self):
        self.assertEqual(ct.cidades_no_texto("municípios de Patos, Campina Grande e Nova Olinda", "PB"), [2510808, 2504009, 2510204])


if __name__ == "__main__":
    unittest.main()
