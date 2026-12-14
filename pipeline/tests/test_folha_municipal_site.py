"""O resumo da folha municipal para a página da cidade (folha_municipal/site.py)."""

import unittest

from orcamento_pipeline.folha_municipal import site

MESES = [f"2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]


def linha(mandato: str, nome: str, competencia: str, bruto: float, cargo: str = "", liquido: float | None = None) -> dict:
    return {"ibge": "3530508", "uf": "SP", "municipio": "Mococa", "orgao": "camara" if mandato == "vereador" else "prefeitura",
            "mandato": mandato, "nome": nome, "cargo": cargo or mandato.upper(), "competencia": competencia,
            "bruto": str(bruto), "liquido": "" if liquido is None else str(liquido), "coletado_em": "2026-12-05T10:00:00"}


class Janela(unittest.TestCase):
    def test_doze_meses_antes_do_mes_da_coleta(self):
        self.assertEqual(site._janela([linha("prefeito", "A", "2026-11", 1, ), {"coletado_em": "2026-12-05"}]),
                         ("2025-12", "2026-11"))
        self.assertEqual(site._mes_antes("2026-01"), "2025-12")


class Prefeitura(unittest.TestCase):
    def test_valor_tipico_ignora_13o_e_mes_zerado(self):
        linhas = [linha("prefeito", "ANA", m, 16000) for m in MESES]
        linhas[0]["bruto"] = "32000"   # dezembro com o 13º
        linhas[9]["bruto"] = "0"       # setembro sem valor
        linhas += [linha("vice-prefeito", "BIA", m, 6000, liquido=4000) for m in MESES]
        o = site._prefeitura(linhas, MESES, "https://portal")
        self.assertEqual(o["prefeito"], 16000)
        self.assertEqual(o["vice"], 6000)
        self.assertEqual(o["serie"][0], 32000)
        self.assertEqual(o["serie"][9], 0)
        self.assertEqual(o["meses"], 12)
        self.assertEqual([p[:2] for p in o["pessoas"]], [["ANA", "p"], ["BIA", "v"]])

    def test_valor_acima_do_teto_fica_sem_numero(self):
        linhas = [linha("prefeito", "ANA", m, 98914) for m in MESES]
        self.assertIsNone(site._prefeitura(linhas, MESES, ""))

    def test_prefeita_so_quando_o_portal_escreve(self):
        self.assertEqual(site._rotulo("prefeito", "PREFEITA MUNICIPAL"), "pa")
        self.assertEqual(site._rotulo("prefeito", "PREFEITO(A)"), "p")
        self.assertEqual(site._rotulo("vereador", "VEREADOR(A)"), "ve")


class Camara(unittest.TestCase):
    def test_vereador_comum_presidente_e_vice_presidente(self):
        linhas = [linha("vereador", f"V{i}", m, 8600) for i in range(5) for m in MESES]
        linhas += [linha("vereador", "PRES", m, 12900, "VEREADOR PRESIDENTE") for m in MESES]
        linhas += [linha("vereador", "VICE", m, 10000, "VICE PRESIDENTE DA CAMARA") for m in MESES]
        o = site._camara(linhas, MESES, "")
        self.assertEqual(o["vereador"], 8600)
        self.assertEqual(o["presidente"], 12900)
        self.assertEqual(o["maior"], 12900)
        self.assertEqual(o["vereadores"], 7)
        self.assertEqual([p[1] for p in o["pessoas"][:2]], ["pr", "vp"])



class SoLiquido(unittest.TestCase):
    def test_portal_so_com_liquido_usa_o_liquido(self):
        # Câmara do Rio: o portal publica só a remuneração líquida
        linhas = [linha("vereador", f"V{i}", m, 0, liquido=19101.09) for i in range(5) for m in MESES]
        linhas, marcado = site._so_liquido(linhas)
        self.assertTrue(marcado)
        o = site._camara(linhas, MESES, "")
        self.assertEqual(o["vereador"], 19101.09)
        self.assertIsNone(o["pessoas"][0][3])

    def test_um_bruto_basta_para_ficar_no_bruto(self):
        linhas = [linha("vereador", "V", m, 0, liquido=9000) for m in MESES] + [linha("vereador", "W", "2026-11", 12000)]
        novas, marcado = site._so_liquido(linhas)
        self.assertFalse(marcado)
        self.assertIs(novas, linhas)


class SemFolha(unittest.TestCase):
    """Câmara sem folha dos vereadores: o subsídio do empenho (sem-folha.csv) entra sem nomes; a folha sempre ganha."""

    def test_empenho_entra_onde_falta_a_folha(self):
        c = site.com_sem_folha({"mun": {}})["mun"]["2927408"]["c"]
        self.assertEqual((c["vereador"], c["pessoas"], c["meses"]), (26080.98, [], 0))
        self.assertTrue(c["empenho"])
        # De novo (a cópia diária aplica sobre o que já tem): o mesmo resultado.
        self.assertEqual(site.com_sem_folha({"mun": {"2927408": {"c": c}}})["mun"]["2927408"]["c"], c)

    def test_folha_ganha_do_empenho(self):
        folha = {"vereador": 20000.0, "pessoas": [["A", "ve", 20000.0, None]]}
        doc = site.com_sem_folha({"mun": {"2927408": {"c": folha}}})
        self.assertIs(doc["mun"]["2927408"]["c"], folha)

    def test_por_cargo_entra_sem_nomes(self):
        doc = site.com_sem_folha({"meses": MESES, "mun": {}})
        p, c = doc["mun"]["3302205"]["p"], doc["mun"]["3302205"]["c"]
        self.assertEqual((p["prefeito"], p["vice"], p["pessoas"], p["porCargo"]), (26759.61, 10292.13, [], "2026-11"))
        self.assertEqual(p["serie"], [None] * len(MESES))
        self.assertNotIn("empenho", p)
        self.assertEqual((c["vereador"], c["vereadores"], c["pessoas"]), (13206.59, 13, []))
        # De novo (a cópia diária aplica sobre o que já tem): o mesmo resultado.
        self.assertEqual(site.com_sem_folha({"meses": MESES, "mun": {"3302205": {"p": p, "c": c}}})["mun"]["3302205"], {"p": p, "c": c})

    def test_folha_da_prefeitura_ganha_do_por_cargo(self):
        folha = {"prefeito": 25000.0, "pessoas": [["A", "p", 25000.0, None]]}
        doc = site.com_sem_folha({"meses": MESES, "mun": {"3302205": {"p": folha}}})
        self.assertIs(doc["mun"]["3302205"]["p"], folha)


if __name__ == "__main__":
    unittest.main()
