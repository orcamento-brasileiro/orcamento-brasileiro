"""Gasto de Minas por município: a fonte às vezes publica uma lista cortada, e isso não pode ir para o site."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline import estado_mg

LISTAS = {
    "dm_municipio_plan": ["id_municipio;cd_municipio;nome", "1;1;UBERLÂNDIA", "2;2;BRASÓPOLIS", "9;9;DIVERSOS MUNICÍPIOS - ESTADUAL"],
    "dm_funcao_plan": ["id_funcao;ano_ppag;cd_funcao;nome", "10;2025;10;SAÚDE", "12;2025;12;EDUCAÇÃO"],
    "dm_programa_plan": ["id_programa;nome", "100;HOSPITAIS", "120;ESCOLAS"],
    "dm_orgao_plan": ["id_orgao;nome", "7;SECRETARIA DE SAÚDE", "8;SECRETARIA DE EDUCAÇÃO"],
    "ft_plan_acao_ppag": [
        "id_orgao;id_programa;id_tipo_orcam;id_funcao;id_tipo_acao;id_municipio;ano_ppag;vr_realizado",
        "7;100;1;10;4;1;2025;20000000000.00",
        "8;120;1;12;4;2;2025;15000000000.00",
        "8;120;1;12;4;9;2025;5000000000.00",
        "8;120;1;12;4;1;2024;999.00",
    ],
}
ENTES = [{"ente": "Uberlândia", "cod_ibge": 3170206, "esfera": "M", "uf": "MG"},
         {"ente": "Brazópolis", "cod_ibge": 3108909, "esfera": "M", "uf": "MG"}]


class ListasDaFonte(unittest.TestCase):
    def rodar(self, **cortes: int) -> dict:
        """Roda o programa com as listas cortadas em N linhas. Devolve o que foi gravado."""
        with tempfile.TemporaryDirectory() as pasta:
            bruto, saida = Path(pasta) / "bruto", Path(pasta) / "saida"
            bruto.mkdir()
            for nome, linhas in LISTAS.items():
                linhas = linhas[: 1 + cortes.get(nome, len(linhas))]
                (bruto / f"{nome}.csv.gz").write_bytes(gzip.compress(("\ufeff" + "\n".join(linhas) + "\n").encode()))
            arq = saida / "2025.json"
            with (mock.patch.object(estado_mg, "PASTA_BRUTO", bruto), mock.patch.object(estado_mg, "SAIDA", saida),
                  mock.patch.object(estado_mg, "baixar_entes", return_value=ENTES),
                  mock.patch("sys.argv", ["estado-mg", "2025"]), mock.patch("builtins.print")):
                try:
                    estado_mg.main()
                except SystemExit:
                    self.assertFalse(arq.exists(), "recusou a fonte, mas gravou o arquivo")
                    raise
            return json.loads(arq.read_text())

    def test_listas_inteiras_gravam_tudo(self):
        doc = self.rodar()
        self.assertEqual({k: m["local"] for k, m in doc["mun"].items()}, {"3170206": 20_000_000_000, "3108909": 15_000_000_000})
        self.assertEqual((doc["estado"]["diversos_estado"], doc["estado"]["sem_municipio"]), (5_000_000_000, 0))

    def test_lista_de_municipios_com_uma_cidade_so_e_recusada(self):
        with self.assertRaisesRegex(SystemExit, "sem nome de município"):
            self.rodar(dm_municipio_plan=1)

    def test_outras_listas_cortadas_sao_recusadas(self):
        for lista, nome in (("dm_funcao_plan", "área"), ("dm_programa_plan", "programa"), ("dm_orgao_plan", "órgão")):
            with self.subTest(lista), self.assertRaisesRegex(SystemExit, f"sem nome de {nome}"):
                self.rodar(**{lista: 1})

    def test_ano_so_com_cabecalho_e_recusado(self):
        with self.assertRaisesRegex(SystemExit, "ano incompleto"):
            self.rodar(ft_plan_acao_ppag=0)


if __name__ == "__main__":
    unittest.main()
