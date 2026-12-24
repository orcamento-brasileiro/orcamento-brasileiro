"""python3 -m unittest discover -s teste -p '*_test.py'"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from enderecos import endereco, telefone  # noqa: E402


class Enderecos(unittest.TestCase):
    def test_telefone(self):
        self.assertEqual(telefone("(34) 3239-2511"), "(34) 3239-2511")
        self.assertEqual(telefone("34 32392511 / 32392512"), "(34) 3239-2511")
        self.assertEqual(telefone("3239 2511", "34"), "(34) 3239-2511")
        self.assertEqual(telefone("0800 940 1000"), "0800 940 1000")
        for ruim in ("", "(34) 99999-1234", "(34) 9999-1234", "(34) 3333-3333", "3239 2511", "não tem"):   # celular, preenchimento e sem DDD ficam de fora
            self.assertEqual(telefone(ruim), "", ruim)

    def test_endereco(self):
        self.assertEqual(endereco("AV.  BRASIL ", "120"), "AVENIDA BRASIL, 120")
        self.assertEqual(endereco("R DAS FLORES", "S/N"), "RUA DAS FLORES")
        self.assertEqual(endereco("RUA A", "SN"), "RUA A")
        self.assertEqual(endereco("-", "10"), "")
        for ruim in ("99999999", "9999", "12345-678", "(11) 3456-7890"):   # preenchimento, CEP e telefone no lugar do número
            self.assertEqual(endereco("RUA A", ruim), "RUA A", ruim)


if __name__ == "__main__":
    unittest.main()
