"""Emendas estaduais da BA: a leitura do PDF pela posição das palavras, nos dois desenhos do anexo."""

import unittest

from orcamento_pipeline.emendas_uf import ba


def linha(y: float, *palavras: tuple, negrito: bool = False) -> list[tuple]:
    return [(t, x, x + 5 * len(t) if fim is None else fim, y, negrito) for t, x, fim in ((*p, None)[:3] for p in palavras)]


CABECALHO = linha(130, ("Emenda", 139), ("Orçamentária", 170))


class Ba(unittest.TestCase):
    def test_municipio_em_cada_linha(self):
        pagina = (linha(20, ("Título", 45), ("9.999", 780, 805)) + CABECALHO +
                  linha(150, ("Barra", 45), ("do", 72), ("12", 150), ("Fulana", 170), ("SESAB", 262), ("FESBA", 310), ("Custeio", 400), ("1.000", 780, 805)) +
                  linha(160, ("Choça", 45), ("de", 170), ("Tal", 185), ("2024", 400)) +
                  linha(180, ("Una", 45), ("13", 150), ("Beltrano", 170), ("SEC", 262), ("APG", 310), ("Escola", 400), ("500", 790, 805)) +
                  linha(200, ("TOTAL", 45), ("1.500", 780, 805)))
        lidas, total, subtotais = ba.emendas([pagina])
        self.assertEqual([(e["municipio"], e["numero"], e["deputado"], e["orgao"], e["valor"]) for e in lidas],
                         [("Barra do Choça", "12", "Fulana de Tal", "SESAB", 1000), ("Una", "13", "Beltrano", "SEC", 500)])
        self.assertEqual((total, subtotais), (1500, {}))
        ba.conferir(2025, lidas, total, subtotais)

    def test_municipio_no_subtotal(self):
        # "Conceição do Almeida" passa da coluna do município: o nome não pode ser cortado.
        pagina = (CABECALHO + linha(150, ("Conceição", 45, 89), ("do", 92, 102), ("Almeida", 105, 141), ("1.500", 780, 805), negrito=True) +
                  linha(165, ("790", 137), ("Fulana", 174), ("SDR", 262), ("CAR", 310), ("Trator", 400), ("1.500", 780, 805)) +
                  linha(200, ("TOTAL", 45), ("GERAL", 80), ("1.500", 780, 805)))
        lidas, total, subtotais = ba.emendas([pagina])
        self.assertEqual([e["municipio"] for e in lidas], ["Conceição do Almeida"])
        self.assertEqual(subtotais, {"Conceição do Almeida": 1500})
        ba.conferir(2026, lidas, total, subtotais)

    def test_soma_que_nao_bate_para_a_leitura(self):
        lidas = [{"municipio": "Una", "valor": 10}, {"municipio": "Ilhéus", "valor": 5}]
        with self.assertRaises(ValueError):
            ba.conferir(2026, lidas, 16, {})
        with self.assertRaisesRegex(ValueError, "Ilhéus, Una"):
            ba.conferir(2026, lidas, 15, {"Una": 5, "Ilhéus": 10})


if __name__ == "__main__":
    unittest.main()
