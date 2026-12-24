"""Emendas estaduais do RS: a cidade quando a coluna vem vazia e quem recebe pela modalidade."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import cidade_no_texto as ct
from orcamento_pipeline.emendas_uf import rs

MUN = {4312658: ["Não-Me-Toque", "RS"], 4322152: ["Tunas", "RS"], 4314902: ["Porto Alegre", "RS"]}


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


def ibge_de(nome: str, uf: str) -> int | None:
    return {"Nao-me-toque": 4312658, "Tunas": 4322152}.get(nome)


class Rs(unittest.TestCase):
    def test_cidade(self):
        vazio = {"Municipio": None, "Subtitulo": "Ep 272 - Atencao Basica - Nao - Me - Toque"}
        self.assertEqual(rs.cidade({**vazio, "NomeProjeto": "Emenda Parlamentar 2023 de Nao-me-toque"}, ibge_de), 4312658)
        self.assertEqual(rs.cidade({"Municipio": "Tunas"}, ibge_de), 4322152)
        self.assertIsNone(rs.cidade({"Municipio": "Em Definicao", "Subtitulo": "Ep 1990 - Cbm - Rs"}, ibge_de))
        self.assertIsNone(rs.cidade({"Municipio": None, "NomeProjeto": "Emenda Parlamentar 2023 Em Definicao",
                                     "Subtitulo": "Ep 113 - Federacao Estadual Apaes"}, ibge_de))

    def test_grupo(self):
        self.assertEqual([rs.grupo(m, "") for m in (40, 41, 50, 90, 70)], [0, 0, 1, 2, 2])
        self.assertEqual(rs.grupo(None, "Município"), 0)
        self.assertEqual(rs.grupo(None, "Região"), 2)


if __name__ == "__main__":
    unittest.main()
