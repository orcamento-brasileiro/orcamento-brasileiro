"""Emendas estaduais do PR: a tabela HTML do painel."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline.emendas_uf import pr


def linha(**mudar) -> str:
    cs = [""] * pr.COLUNAS
    cs[pr.AUTOR], cs[pr.FUNCAO], cs[pr.MUNICIPIO] = "Fulana de Tal", "08 - Assistência Social", "Candói"
    cs[pr.PREVISTO], cs[pr.REALIZADO] = "R$ 125.000,00", "R$ 100.000,00"
    for k, v in mudar.items():
        cs[getattr(pr, k)] = v
    return "<tr>" + "".join(f'<td class="x"><b>{c}</b>&nbsp;</td>' for c in cs) + "</tr>"


class Pr(unittest.TestCase):
    def ler(self, t: str):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pr.ee, "PASTA", Path(d)), \
                mock.patch.object(pr.ee, "baixar", return_value=t.encode()), \
                mock.patch.object(pr, "cidade_da_coluna", lambda nome, uf, ibge_de: 4104428 if nome == "Candói" else None):
            return pr.ler(False, None)

    def test_linha(self):
        l = self.ler("<table><tr><th>Autor</th></tr>" + linha() + "<tr><td>Total</td></tr></table>")[0]
        self.assertEqual((l.uf, l.ano, l.autor, l.ibge, l.grupo, l.area), ("PR", pr.INICIO, "Fulana de Tal", 4104428, 1, "Assistência Social"))
        self.assertEqual((l.indicado, l.pago), (125000.0, 100000.0))

    def test_sem_valor_realizado_e_zero(self):
        self.assertEqual(self.ler(linha(REALIZADO=""))[0].pago, 0.0)

    def test_painel_vazio_num_ano_fechado_para_a_leitura(self):
        with self.assertRaises(ValueError):
            self.ler("<table></table>")


if __name__ == "__main__":
    unittest.main()
