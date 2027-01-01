"""A virada do ano não para a publicação: em janeiro a CGU ainda não tem o orçamento do ano novo, e o site segue sem ele (cli.baixar_anos)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from orcamento_pipeline import cli

JANEIRO = date(2027, 1, 1)


class AnosDoOrcamento(unittest.TestCase):
    def baixar(self, erros: dict[int, Exception], copias: tuple[int, ...] = (), anos=(2025, 2026, 2027)):
        """Roda baixar_anos com uma CGU de mentira: `erros` diz que anos falham, e `copias`, os que já estão no disco."""
        self.pedidos = []
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            for a in copias:
                (pasta / f"{a}_OrcamentoDespesa.csv").write_text("")

            def falsa(ano, destino, forcar=False):
                csv = destino / f"{ano}_OrcamentoDespesa.csv"
                if csv.exists() and not forcar:
                    return csv
                self.pedidos.append(ano)
                if ano in erros:
                    raise erros[ano]
                return csv

            saida = io.StringIO()
            with mock.patch.object(cli, "PASTA_BRUTO", pasta), mock.patch.object(cli, "baixar_orcamento_despesa", falsa), redirect_stdout(saida):
                return sorted(cli.baixar_anos(list(anos), False, JANEIRO)), saida.getvalue()

    @staticmethod
    def http(codigo: int) -> HTTPError:
        return HTTPError("https://exemplo", codigo, "erro", None, None)

    def test_ano_novo_ainda_nao_publicado_fica_de_fora(self):
        for codigo in (403, 404):
            anos, saida = self.baixar({2027: self.http(codigo)}, copias=(2025, 2026))
            self.assertEqual(anos, [2025, 2026])
            self.assertIn("ainda não publicou o orçamento de 2027", saida)

    def test_ano_novo_entra_sozinho_quando_sai(self):
        self.assertEqual(self.baixar({}, copias=(2025, 2026))[0], [2025, 2026, 2027])

    def test_o_ano_anterior_continua_sendo_atualizado(self):
        self.baixar({}, copias=(2025, 2026))
        self.assertEqual(self.pedidos, [2026, 2027])

    def test_ano_anterior_que_nao_baixa_usa_a_copia(self):
        anos, saida = self.baixar({2026: self.http(500), 2027: self.http(403)}, copias=(2025, 2026))
        self.assertEqual(anos, [2025, 2026])
        self.assertIn("usando a cópia baixada antes", saida)

    def test_outras_falhas_continuam_parando_a_publicacao(self):
        casos = {
            "ano anterior sem cópia": ({2026: self.http(403)}, (2025,)),
            "ano antigo sem cópia": ({2025: self.http(403)}, (2026,)),
            "ano novo com a CGU fora do ar": ({2027: self.http(500)}, (2025, 2026)),
            "ano novo que já tinha saído": ({2027: self.http(403)}, (2025, 2026, 2027)),
        }
        for nome, (erros, copias) in casos.items():
            with self.subTest(nome), self.assertRaises(HTTPError):
                self.baixar(erros, copias)


if __name__ == "__main__":
    unittest.main()
