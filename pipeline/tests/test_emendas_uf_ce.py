"""Emendas estaduais do CE: a cidade no nome da ação, a função na dotação e a conferência do ano do painel."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import ce

MUN = {2303105: ["Cariré", "CE"], 2307700: ["Maranguape", "CE"], 2304400: ["Fortaleza", "CE"]}


# A lista das cidades vem do mapa do site, que não fica no repositório: aqui, uma pequena, só para o teste.
def setUpModule():
    pasta = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(pasta.cleanup)
    arq = Path(pasta.name) / "nomes.json"
    arq.write_text(json.dumps({"mun": MUN}), encoding="utf-8")
    troca = mock.patch.object(ct, "NOMES", arq)
    troca.start()
    unittest.addModuleCleanup(troca.stop)
    ct._nomes.cache_clear()
    unittest.addModuleCleanup(ct._nomes.cache_clear)


class Ce(unittest.TestCase):
    def test_cidade(self):
        self.assertEqual(ce.cidade("Custeio Hospitalar para o município de Cariré."), 2303105)
        self.assertEqual(ce.cidade("Custeio da Saúde / Maranguape"), 2307700)
        self.assertIsNone(ce.cidade("Pavimentação de Rodovia/CE-395/Entr.CE-384 (Mauriti) - Anauá - Divisa PB/CE"))
        self.assertIsNone(ce.cidade("Custeio para ações de saúde nos municípios do estado do Ceará"))

    def test_area(self):
        self.assertEqual(ce.area("24200014.10.302.211.14220.11.500.0"), "Saúde")
        self.assertEqual(ce.area("24200014.99.302"), "Não informado")
        self.assertEqual(ce.area(""), "Não informado")

    def test_painel_de_outro_ano_para_a_leitura(self):
        ce.conferir([{"Nº Emenda": "0193", "Ação Destino": "Custeio Hospitalar para o município de Cariré."}])
        with self.assertRaises(ValueError):
            ce.conferir([{"Nº Emenda": "0193", "Ação Destino": "Reforma de praça no município de Trairi"}])


if __name__ == "__main__":
    unittest.main()
