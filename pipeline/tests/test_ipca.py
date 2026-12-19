"""O IPCA não para a publicação quando o IBGE recusa a conexão: fontes.baixar_ipca usa a última cópia boa."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from orcamento_pipeline import fontes
from orcamento_pipeline.transformar import fatores_ipca

CABECALHO = {"D3C": "Mês (Código)", "V": "Valor"}


def sidra(indice: dict[str, float | str]) -> list[dict]:
    return [CABECALHO] + [{"D3C": mes, "V": str(v)} for mes, v in indice.items()]


def ano(a: int, base: float, ate: int = 12) -> dict[str, float]:
    return {f"{a}{m:02d}": base + m for m in range(1, ate + 1)}


class Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def responde(linhas: list[dict]):
    return mock.patch.object(fontes.urllib.request, "urlopen", return_value=Resposta(json.dumps(linhas).encode()))


def recusa():
    erro = urllib.error.HTTPError(fontes.URL_IPCA, 403, "Forbidden", None, None)
    return mock.patch.object(fontes.urllib.request, "urlopen", side_effect=erro)


class Ipca(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.destino = Path(pasta.name) / "raw" / "ipca"
        self.ref = Path(pasta.name) / "referencia" / "ipca.json"

    def baixar(self) -> tuple[dict[str, float], str]:
        saida = io.StringIO()
        with redirect_stdout(saida):
            indice = fontes.baixar_ipca(self.destino, self.ref)
        return indice, saida.getvalue()

    def test_download_guarda_o_arquivo_e_a_copia_do_repositorio(self):
        meses = {**ano(2025, 7000), "202601": "..."}   # mês ainda sem valor não entra
        with responde(sidra(meses)):
            indice, aviso = self.baixar()
        self.assertEqual(indice, ano(2025, 7000))
        self.assertEqual(aviso, "")
        self.assertTrue((self.destino / "ipca_1737.json").exists())
        self.assertEqual(json.loads(self.ref.read_text(encoding="utf-8"))["indice"], ano(2025, 7000))

    def test_ibge_recusa_usa_o_arquivo_baixado_antes(self):
        with responde(sidra(ano(2025, 7000))):
            self.baixar()
        self.ref.unlink()
        with recusa():
            indice, aviso = self.baixar()
        self.assertEqual(indice, ano(2025, 7000))
        self.assertIn("aviso: IPCA indisponível", aviso)
        self.assertIn("até 12/2025", aviso)
        self.assertEqual(fatores_ipca(indice, [2025])["ultimo_mes"], "2025-12")

    def test_ibge_recusa_sem_arquivo_usa_a_copia_do_repositorio(self):
        self.ref.parent.mkdir(parents=True)
        self.ref.write_text(json.dumps({"fonte": "x", "indice": ano(2025, 7000, ate=10)}), encoding="utf-8")
        with recusa():
            indice, aviso = self.baixar()
        self.assertEqual(max(indice), "202510")
        self.assertIn(str(self.ref), aviso)

    def test_entre_as_duas_copias_vale_a_que_vai_ate_o_mes_mais_recente(self):
        self.destino.mkdir(parents=True)
        (self.destino / "ipca_1737.json").write_text(json.dumps(sidra(ano(2025, 7000, ate=9))), encoding="utf-8")
        self.ref.parent.mkdir(parents=True)
        self.ref.write_text(json.dumps({"fonte": "x", "indice": ano(2025, 7000, ate=11)}), encoding="utf-8")
        with recusa():
            indice, _ = self.baixar()
        self.assertEqual(max(indice), "202511")

    def test_falha_nao_estraga_o_arquivo_baixado_antes(self):
        with responde(sidra(ano(2025, 7000))):
            self.baixar()
        antes = (self.destino / "ipca_1737.json").read_text(encoding="utf-8")
        with responde([CABECALHO]):   # o IBGE respondeu, mas sem nenhum mês
            indice, aviso = self.baixar()
        self.assertEqual(indice, ano(2025, 7000))
        self.assertIn("IPCA veio vazio", aviso)
        self.assertEqual((self.destino / "ipca_1737.json").read_text(encoding="utf-8"), antes)

    def test_sem_copia_nenhuma_o_erro_aparece(self):
        with recusa(), self.assertRaises(urllib.error.HTTPError):
            self.baixar()

    def test_copia_ilegivel_nao_conta(self):
        self.ref.parent.mkdir(parents=True)
        self.ref.write_text("isto não é JSON", encoding="utf-8")
        with recusa(), self.assertRaises(urllib.error.HTTPError):
            self.baixar()


if __name__ == "__main__":
    unittest.main()
