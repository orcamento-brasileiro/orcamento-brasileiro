import unittest

from orcamento_pipeline.folha_municipal.comum import mandato


class TestMandato(unittest.TestCase):
    def test_prefixos_de_grupo(self):
        # Itu (etransparencia) e o cadastro da IPM em Guarapuava
        self.assertEqual(mandato("CC-PREFEITO"), "prefeito")
        self.assertEqual(mandato("CC-VICE-PREFEITO"), "vice-prefeito")
        self.assertEqual(mandato("Subsidio/Vereadores"), "vereador")
        self.assertEqual(mandato("Subsidio/Presidente Camara"), "vereador")

    def test_agente_politico_do_legislativo(self):
        # Ribeirão das Neves (Betha): o vínculo faz as vezes do cargo
        self.assertEqual(mandato("Agentes Políticos Legislativo"), "vereador")
        self.assertEqual(mandato("Agentes Políticos Legis Pres"), "vereador")
        self.assertEqual(mandato("PRESIDENTE VEREADOR"), "vereador")

    def test_nao_confunde(self):
        self.assertIsNone(mandato("CC-CHEFE DE GABINETE DO PREFEITO"))
        self.assertIsNone(mandato("Subsidio/Secretario Municipal"))
        self.assertIsNone(mandato("CHEFE DE GABINETE DE VEREADOR"))
        self.assertIsNone(mandato("Agentes Políticos Executivo"))


if __name__ == "__main__":
    unittest.main()
