"""O mesmo que teste/cpf.test.js confere, no lado de Python. Os números daqui são inventados. Precisa do pipeline no PYTHONPATH."""

import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent / "scripts"), str(Path(__file__).parents[2] / "pipeline/src")]
from sem_cpf import sem_contato, tem_contato  # noqa: E402


class Contato(unittest.TestCase):
    def test_sai(self):
        for t, certo in (
            ("Reforma da escola. Contato: (11) 98765-4321. Prazo de 90 dias", "Reforma da escola. Prazo de 90 dias"),
            ("Entrega na sede. Contato com Fulana de Tal: 11 987654321 - Pedido 123", "Entrega na sede - Pedido 123"),
            ("responsável: Fulana 1198765-4321", "responsável: Fulana"),
            ("Associação do Bairro - email: fulana@exemplo.com - telefone para contato 11 98765-4321", "Associação do Bairro"),
        ):
            self.assertTrue(tem_contato(t), t)
            self.assertEqual(sem_contato(t), certo)

    def test_fica(self):
        for t in ("conselho@cidade.sp.gov.br", "CNPJ 12.345.678/0001-95", "Elemento 33903000000 material", "Processo 11.98765.4321/2025-01", "CEP 12345-678"):
            self.assertEqual(sem_contato(t), t)
            self.assertFalse(tem_contato(t), t)


if __name__ == "__main__":
    unittest.main()
