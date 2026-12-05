import unittest

from orcamento_pipeline.folha_municipal.mapa import _links, empresa_do_link


class TestLinks(unittest.TestCase):
    def test_virgula_dentro_do_link_da_publicsoft(self):
        c = "https://portaldatransparencia.publicsoft.com.br/sistemas/folha.php?db=ABC,&idinst=1"
        self.assertEqual(_links(c), [c])

    def test_virgula_entre_dois_links(self):
        self.assertEqual(_links("https://a.gov.br/x, https://b.com.br/y"), ["https://a.gov.br/x", "https://b.com.br/y"])
        self.assertEqual(_links("https://a.gov.br/x,https://b.com.br/y"), ["https://a.gov.br/x", "https://b.com.br/y"])

    def test_h_perdido(self):
        self.assertEqual(_links("ttps://portaldatransparencia.publicsoft.com.br/x"),
                         ["https://portaldatransparencia.publicsoft.com.br/x"])
        self.assertEqual(empresa_do_link(_links("ttps://portaldatransparencia.publicsoft.com.br/x")[0]),
                         "outra:publicsoft.com.br")

    def test_separadores_de_sempre(self):
        self.assertEqual(_links("https://a.gov.br ; https://b.gov.br\nhttps://c.gov.br"),
                         ["https://a.gov.br", "https://b.gov.br", "https://c.gov.br"])


if __name__ == "__main__":
    unittest.main()
