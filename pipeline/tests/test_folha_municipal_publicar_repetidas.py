import unittest

from orcamento_pipeline.folha_municipal.publicar import sem_repetidas


def linha(**kw):
    base = {"ibge": "2911303", "orgao": "camara", "mandato": "vereador", "nome": "VEREADOR UM", "cargo": "Agente Político",
            "competencia": "2026-03", "bruto": "10430.0", "liquido": "", "situacao": "mensal", "fonte": "x",
            "coletado_em": "2026-12-04"}
    return base | kw


class TestRepetidas(unittest.TestCase):
    def test_mes_listado_duas_vezes(self):
        # Câmara de Floresta Azul/BA, mar/2026: o portal lista a folha do mês duas vezes
        r = sem_repetidas([linha(), linha(coletado_em="2026-12-05"), linha(competencia="2026-04")])
        self.assertEqual([x["competencia"] for x in r], ["2026-03", "2026-04"])

    def test_decimo_no_mesmo_mes_fica(self):
        r = sem_repetidas([linha(), linha(bruto="5215.0", situacao="13º salário")])
        self.assertEqual(len(r), 2)

    def test_sem_nome_nao_e_repeticao(self):
        # portal que esconde o nome: vereadores diferentes com o mesmo subsídio
        r = sem_repetidas([linha(nome=""), linha(nome="")])
        self.assertEqual(len(r), 2)


if __name__ == "__main__":
    unittest.main()
