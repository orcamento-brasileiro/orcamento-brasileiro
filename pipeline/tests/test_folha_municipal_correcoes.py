import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline.folha_municipal import mapa


class TestCorrecoes(unittest.TestCase):
    def test_troca_so_o_orgao_listado(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "correcoes.csv"
            c.write_text("ibge,uf,municipio,orgao,empresa,link,motivo,data\n"
                         "123,MA,X,camara,outra:nova,https://nova/,teste,2026-12-05\n", encoding="utf-8")
            orgaos = [{"ibge": 123, "orgao": "camara", "empresa": "velha", "link": "https://velha/", "como": "endereço"},
                      {"ibge": 123, "orgao": "prefeitura", "empresa": "velha", "link": "https://velha/", "como": "endereço"}]
            self.assertEqual(mapa.aplicar_correcoes(orgaos, c), 1)
            self.assertEqual(orgaos[0]["empresa"], "outra:nova")
            self.assertEqual(orgaos[0]["como"], "correção")
            self.assertEqual(orgaos[1]["empresa"], "velha")

    def test_sem_arquivo_nao_troca_nada(self):
        self.assertEqual(mapa.aplicar_correcoes([{"ibge": 1, "orgao": "camara"}], Path("/nao/existe.csv")), 0)


if __name__ == "__main__":
    unittest.main()
