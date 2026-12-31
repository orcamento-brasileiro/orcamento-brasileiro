"""O ano fechado sem nada escrito à mão: fontes.ano_fechado, o ano federal do saiu_voltou e as contas do dados.sh."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from orcamento_pipeline import fontes, saiu_voltou

RAIZ = Path(__file__).resolve().parents[2]
DADOS_SH = RAIZ / ".github" / "scripts" / "dados.sh"


class AnoFechado(unittest.TestCase):
    def test_antes_do_mes_da_virada_vale_o_retrasado(self):
        self.assertEqual(fontes.ano_fechado(3, date(2027, 2, 28)), 2025)

    def test_a_partir_do_mes_da_virada_vale_o_anterior(self):
        self.assertEqual(fontes.ano_fechado(3, date(2027, 3, 1)), 2026)
        self.assertEqual(fontes.ano_fechado(6, date(2027, 12, 31)), 2026)


class AnoFederalDoSaiuVoltou(unittest.TestCase):
    def test_o_arquivo_federal_mais_recente(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "mapa").mkdir()
            for nome in ("federal-2025.json", "federal-2026.json", "federal-parcial.json"):
                (Path(d) / "mapa" / nome).write_text("{}")
            with mock.patch.object(saiu_voltou, "DADOS", Path(d)):
                self.assertEqual(saiu_voltou.ano_federal(), 2026)

    def test_sem_arquivo_vale_o_padrao(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(saiu_voltou, "DADOS", Path(d)):
            self.assertEqual(saiu_voltou.ano_federal(), saiu_voltou.ANO)


class AnosDoDadosSh(unittest.TestCase):
    """Roda o bloco que calcula os anos no dados.sh, com a data trocada e uma pasta de referência de mentira."""

    def anos(self, hoje: str, meses_2026: int) -> str:
        texto = DADOS_SH.read_text(encoding="utf-8")
        bloco = texto[texto.index("ANO_FECHADO="):texto.index('echo "ano fechado')]
        bloco += 'echo "$ANO_FECHADO $ANO_FEDERAL $ANO_MG"'
        ano, mes = hoje.split("-")
        falsa_data = f'date() {{ case "$*" in *%Y*) echo {ano};; *%m*) echo {mes};; esac; }}\n'
        with tempfile.TemporaryDirectory() as d:
            ben = Path(d) / "pipeline" / "referencia" / "beneficios"
            ben.mkdir(parents=True)
            for m in range(1, 13):
                for prog in ("bpc", "novo-bolsa-familia"):
                    (ben / f"{prog}-2025{m:02d}.csv").write_text("")
                    if m <= meses_2026:
                        (ben / f"{prog}-2026{m:02d}.csv").write_text("")
            (ben.parent / "estado-mg-2025.json").write_text(json.dumps({"ano": 2025}))
            saida = subprocess.run(["bash", "-c", falsa_data + bloco], cwd=d, capture_output=True, text=True, check=True)
        return saida.stdout.strip()

    def test_dezembro_de_2026_continua_em_2025(self):
        self.assertEqual(self.anos("2026-12", 0), "2025 2025 2025")

    def test_marco_de_2027_sem_os_beneficios_de_2026_o_federal_espera(self):
        self.assertEqual(self.anos("2027-03", 11), "2026 2025 2025")

    def test_marco_de_2027_com_os_beneficios_de_2026_o_federal_anda(self):
        self.assertEqual(self.anos("2027-03", 12), "2026 2026 2025")


if __name__ == "__main__":
    unittest.main()
