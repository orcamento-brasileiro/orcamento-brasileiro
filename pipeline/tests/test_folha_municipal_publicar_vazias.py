import unittest

from orcamento_pipeline.folha_municipal.publicar import _vazia


class TestVazia(unittest.TestCase):
    def test_sem_nome_e_sem_valor(self):
        self.assertTrue(_vazia({"nome": "", "bruto": "", "liquido": "0"}))
        self.assertTrue(_vazia({"nome": " ", "bruto": "0", "liquido": ""}))

    def test_sem_nome_com_valor_fica(self):
        self.assertFalse(_vazia({"nome": "", "bruto": "12000.00", "liquido": ""}))

    def test_com_nome_sem_valor_fica(self):
        self.assertFalse(_vazia({"nome": "FULANO", "bruto": "", "liquido": ""}))


if __name__ == "__main__":
    unittest.main()
