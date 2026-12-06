"""Testes do robô siaspnominal (SIASP, versão servidores_nominal.php), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_siaspnominal
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.robos import siaspnominal

LINHA = """<tr> <td data-title='Data admissão'>01/01/2021</td> <td itemprop="employeeName" data-title='Servidor'>CARLOS
AUGUSTO</td> <td data-title='vínculo'><i class="fa"></i> ELETIVO</td> <td data-title='Cargo'>PREFEITO EM EXERCICIO</td>
<!--<td data-title='Secretaria'></td>--> <td data-title='Matrícula'>201152-2</td> <!-- REMUNERAÇÃO = BRUTO -->
<td data-title='Remuneração' style='text-align: right;'>17.000,00</td> <td><a href='recursoshumanos.php?id=201152-2&MES={mes}&ANO=2026'>
</a></td> </tr>"""


class TestSiaspNominal(unittest.TestCase):
    def test_linha_do_mes(self):
        r = siaspnominal.linhas_da_lista(LINHA.format(mes="10FN"), 2026, 10)
        self.assertEqual(r, [{"nome": "CARLOS AUGUSTO", "cargo": "PREFEITO EM EXERCICIO", "situacao": "ELETIVO",
                              "bruto": "17.000,00", "liquido": None}])

    def test_outro_mes_ou_outra_folha_fica_de_fora(self):
        self.assertEqual(siaspnominal.linhas_da_lista(LINHA.format(mes="09FN"), 2026, 10), [])
        self.assertEqual(siaspnominal.linhas_da_lista(LINHA.format(mes="10DT"), 2026, 10), [])

    def test_codigo_eletivo_e_json(self):
        self.assertEqual(siaspnominal.codigo_eletivo([{"Vínculo": "09 - CONTRATADO"}, {"Vínculo": "07 - ELETIVO"}]), "07")
        pagina = "<a href='relatorio.php?id=107&amp;rel=X&amp;sig=ab&amp;exp=json'>JSON</a>"
        self.assertEqual(siaspnominal.link_json(pagina), "relatorio.php?id=107&rel=X&sig=ab&exp=json")


if __name__ == "__main__":
    unittest.main()
