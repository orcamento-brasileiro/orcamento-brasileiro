"""Monitor do Congresso (congresso.py): leitura dos textos das APIs e o que vira alerta, sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline import congresso as cg


class Temas(unittest.TestCase):
    def test_pln_e_orcamento_pela_sigla(self):
        self.assertEqual(cg.temas("PLN", "Abre crédito especial em favor da Justiça Eleitoral")[:2], ["orcamento", "credito"])

    def test_ldo_pela_ementa(self):
        self.assertIn("orcamento", cg.temas("PLN", "Dispõe sobre as diretrizes para a elaboração e a execução da Lei Orçamentária de 2027"))

    def test_cide_digital_e_tributo(self):
        self.assertIn("tributo", cg.temas("PL", "Institui a Contribuição de Intervenção no Domínio Econômico (CIDE-Digital)"))

    def test_materia_sem_dinheiro(self):
        self.assertEqual(cg.temas("PL", "Institui a campanha Setembro Dourado"), [])


class Placar(unittest.TestCase):
    def test_placar_da_camara(self):
        p = cg.placar_do_texto("Aprovado o Substitutivo... Sim: 361; Não: 122; Abstenção: 2; Total: 485.")
        self.assertEqual(p, {"sim": 361, "nao": 122, "abstencao": 2, "total": 485})

    def test_placar_do_informe_do_senado(self):
        p = cg.placar_do_texto("Projeto aprovado (Sim: 72; Não: 0; Presidente: 1; Total: 73).")
        self.assertEqual((p["sim"], p["nao"], p["total"]), (72, 0, 73))

    def test_votacao_simbolica_sem_placar(self):
        self.assertIsNone(cg.placar_do_texto("Aprovada a Redação Final."))

    def test_contagem_dos_votos_do_senado(self):
        votos = [{"v": "Sim"}] * 68 + [{"v": "Não"}] * 7 + [{"v": "MIS"}] * 2 + [{"v": "NCom"}] * 3 + [{"v": "Presidente (art. 51 RISF)"}]
        p = cg.placar_dos_votos(votos, "v")
        self.assertEqual((p["sim"], p["nao"], p["abstencao"]), (68, 7, 0))
        self.assertEqual(sum(p["outros"].values()), 6)


class Apensacao(unittest.TestCase):
    DESPACHO = "Apense-se a Proposta de Emenda à Constituição n. 26/2026 à Proposta de Emenda à Constituição n. 287/2016. Publique-se."

    def test_materias_citadas(self):
        self.assertEqual(cg.materias_citadas(self.DESPACHO), ["PEC 26/2026", "PEC 287/2016"])
        self.assertEqual(cg.materias_citadas("Apense-se ao PL-1.234/2020."), ["PL 1234/2020"])

    def test_apensada_ao_item_da_pauta(self):
        tram = [{"dataHora": "2026-12-10T00:00", "despacho": "Despacho exarado na PEC nº 26/2026: " + self.DESPACHO},
                {"dataHora": "2026-12-09T10:00", "despacho": "Pronta para Pauta no PLENÁRIO (PLEN)"}]
        ap = cg.apensacoes(tram, "PEC 287/2016")
        self.assertEqual([a["materia"] for a in ap], ["PEC 26/2026"])

    def test_pauta_via_apensacao(self):
        sessoes = [{"casa": "Câmara", "data": "2026-12-10", "hora": "16:00", "id": 85715, "situacao": "Convocada", "link": "x",
                    "itens": [{"materia": "PEC 287/2016", "id": 2119881, "ordem": 7, "fase": "Discussão"}]}]
        camara = {"id": 2664325, "apensada_a": {"materia": "PEC 287/2016", "id": 2119881}}
        achados = cg.onde_na_pauta(sessoes, camara, None, "PEC 26/2026")
        self.assertEqual(len(achados), 1)
        self.assertEqual(achados[0]["via"], "apensada à PEC 287/2016")
        self.assertEqual(achados[0]["item"], 7)

    def test_separar_materia(self):
        self.assertEqual(cg.separar_materia("PEC 26/2026"), ("PEC", 26, 2026))
        with self.assertRaises(ValueError):
            cg.separar_materia("PEC 26 de 2026")


class Novidades(unittest.TestCase):
    def _rodada(self, itens, situacao="Convocada", apensada=None):
        return {
            "sessoes": [{"fonte": "camara", "casa": "Câmara", "id": 1, "data": "2026-12-10", "hora": "16:00", "tipo": "Sessão",
                         "situacao": situacao, "itens": itens}],
            "votacoes": [],
            "acompanhadas": [{"materia": "PEC 26/2026", "camara": {"situacao": "Aguardando", "apensada_a": apensada}, "senado": None}],
        }

    def test_primeira_rodada_sem_novidades(self):
        self.assertEqual(cg.novidades(None, self._rodada([])), [])

    def test_item_novo_apensacao_e_situacao(self):
        antes = self._rodada([{"materia": "PEC 287/2016"}])
        agora = self._rodada([{"materia": "PEC 287/2016", "apensacoes_recentes": [{"materia": "PEC 26/2026"}]},
                              {"materia": "PL 1/2026"}], situacao="Em Andamento",
                             apensada={"materia": "PEC 287/2016", "id": 2119881})
        n = cg.novidades(antes, agora)
        self.assertTrue(any("Em Andamento" in x for x in n))
        self.assertTrue(any("PL 1/2026 entrou na pauta" in x for x in n))
        self.assertTrue(any("PEC 26/2026 apensada ao item PEC 287/2016" in x for x in n))
        self.assertTrue(any(x.startswith("PEC 26/2026: apensada à PEC 287/2016") for x in n))


class Alertas(unittest.TestCase):
    def test_camara_sem_sessao_futura(self):
        a = cg.alertas([], [], [], date(2026, 12, 10))
        self.assertEqual({x["tipo"] for x in a}, {"sem_sessao_marcada"})

    def test_votacao_fora_da_pauta(self):
        v = {"casa": "Câmara", "data": "2026-12-09", "materia": "PL 1/2026", "descricao": "Aprovado o Projeto. Sim: 300; Não: 100",
             "aprovada": True, "placar": {"sim": 300, "nao": 100, "abstencao": 0}, "nominal": True, "temas": ["tributo"],
             "acompanhada": False, "fora_da_pauta": True, "link": "x"}
        txt = [x["texto"] for x in cg.alertas([], [v], [], date(2026, 12, 10)) if x["tipo"] == "votada"][0]
        self.assertIn("300 a 100", txt)
        self.assertIn("não estava na pauta", txt)
        self.assertNotIn("Sim: 300", txt)


if __name__ == "__main__":
    unittest.main()
