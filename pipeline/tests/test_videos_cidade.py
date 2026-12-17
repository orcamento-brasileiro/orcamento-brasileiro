"""Vídeos das cidades (videos_cidade.py): só passa o que tem a forma esperada."""

from __future__ import annotations

import unittest

from orcamento_pipeline.videos_cidade import limpa

CAPA = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/social/sua-cidade/capas/2211001-0647209a64.jpg"


class Limpa(unittest.TestCase):
    def test_cidade_completa_passa_inteira(self):
        v = {"instagram": "https://www.instagram.com/reel/Dg-v4gRRZiv/", "youtube": "7Nkjo8rMw3A", "capa": CAPA, "data": "2026-12-15"}
        self.assertEqual(limpa({"cidades": {"2211001": v}})["cidades"], {"2211001": v})

    def test_sem_reel_valido_a_cidade_sai(self):
        doc = {"cidades": {"2211001": {"instagram": "https://exemplo.com/reel/x/"}, "123": {"instagram": "https://www.instagram.com/reel/abcdef/"}}}
        self.assertEqual(limpa(doc)["cidades"], {})

    def test_campo_estranho_sai_e_a_cidade_fica(self):
        doc = {"cidades": {"2211001": {"instagram": "https://www.instagram.com/reel/Dg-v4gRRZiv", "youtube": "javascript:x",
                                       "capa": "https://outro.site/capa.jpg", "data": "ontem", "extra": 1}}}
        self.assertEqual(limpa(doc)["cidades"], {"2211001": {"instagram": "https://www.instagram.com/reel/Dg-v4gRRZiv/"}})


if __name__ == "__main__":
    unittest.main()
