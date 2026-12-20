"""O histórico de tentativas que vai para o espelho: sem caminho da evidência, sem token de URL, sem CPF.

    uv run -q python -m unittest tests.test_folha_municipal_publicar_tentativas
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orcamento_pipeline.folha_municipal import comum, publicar


class TestTentativasPublicas(unittest.TestCase):
    def test_limpa_o_que_e_privado(self):
        t = {"momento": "2026-12-20T10:00:00+00:00", "robo": "x", "situacao": "erro", "link": "https://a.invalido",
             "consulta": "https://a.invalido/folha?token=SEGREDO", "cargos": "PREFEITO",
             "erro": "ConnectionError: https://a.invalido/api?token=SEGREDO&x=1: timed out (CPF 123.456.789-00)",
             "evidencia": "sha256:abc http 503 evidencias/2026-12-20/x/1-camara.html"}
        p = publicar.tentativa_publica(t)
        self.assertEqual(list(p), publicar.CAMPOS_TENTATIVAS_PUBLICAS)
        self.assertEqual(p["motivo"], "ConnectionError: https://a.invalido/api?… timed out (CPF [cpf])")
        self.assertEqual(p["evidencia"], "sha256:abc http 503")
        self.assertNotIn("SEGREDO", repr(p))
        self.assertNotIn("evidencias/", repr(p))

    def test_formas_da_evidencia(self):
        def ev(x):
            return publicar.tentativa_publica({"evidencia": x})["evidencia"]
        self.assertEqual(ev("linhas:sha256:def"), "linhas:sha256:def")
        self.assertEqual(ev("sem resposta: ConnectionError: https://a.invalido?t=1"), "sem resposta")
        self.assertEqual(ev("não guardada: disco cheio"), "")
        self.assertEqual(ev(""), "")

    def test_junta_todos_os_robos_em_ordem(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            with patch.object(comum, "PASTA_DADOS", p), patch.object(publicar, "PASTA_DADOS", p), \
                    patch.object(publicar, "TENTATIVAS", p / "tentativas.csv"):
                comum.registrar_tentativa("b", {"momento": "2026-12-20T10:00:00+00:00", "uf": "SP", "robo": "b"})
                comum.registrar_tentativa("a", {"momento": "2026-12-19T10:00:00+00:00", "uf": "SP", "robo": "a"})
                self.assertEqual(publicar.juntar_tentativas(), 2)
                linhas = comum.ler_csv(p / "tentativas.csv")
        self.assertEqual([x["robo"] for x in linhas], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
