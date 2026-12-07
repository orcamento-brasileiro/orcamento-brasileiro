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


if __name__ == "__main__":
    unittest.main()
