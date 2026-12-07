"""Robô do Transparência RH da Publicenter (Marabá), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.robos import publicenter as pc

ORGAO = {"uf": "PA", "municipio": "Marabá", "orgao": "prefeitura", "ibge": "1504208",
         "link": "https://transparenciarh.maraba.pa.gov.br/#/servidores"}


def reg(nome, cargo, ref, rotina, bruto, liquido):
    return {"nomServidor": nome, "nomCargo": cargo, "mesReferencia": ref, "indRotina": rotina,
            "desSituacao": "ATIVO", "vlrSalarioBruto": bruto, "vlrSalarioLiquido": liquido, "outro": "não lido"}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def pedir(self, url):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        if u.path == "/publico/buscarEntidades":
            return 200, "application/json", json.dumps([{"codAdministracao": 1}, {"codAdministracao": 2}]).encode()
        q = dict(urllib.parse.parse_qsl(u.query))
        ref = q["datAberturaInicio"][:7].replace("-", "")
        dados = []
        if q["codAdministracao"] == "1" and ref in ("202610", "202609"):
            dados = [reg("VICE", "VICE-PREFEITO", ref, "FOL", 25000.0, 18317.38),
                     reg("VICE", "VICE-PREFEITO", ref, "FER", 8000.0, 6000.0),
                     reg("EX", "EX-PREFEITO", ref, "FOL", 9000.0, 8000.0)]
        return 200, "application/json", json.dumps({"content": dados, "last": True}).encode()


class TestPublicenter(unittest.TestCase):
    def test_so_folha_mensal_do_mes(self):
        r = {"content": [reg("A", "PREFEITO", 202610, "FOL", 1, 1), reg("A", "PREFEITO", 202610, "13S", 1, 1),
                         reg("A", "PREFEITO", 202609, "FOL", 1, 1)]}
        self.assertEqual(len(pc.linhas(r, 2026, 10)), 1)
        self.assertNotIn("outro", pc.linhas(r, 2026, 10)[0])

    def test_mesa_da_camara_conta_como_vereador(self):
        r = {"content": [reg("A", "Vereador", 202610, "FOL", 1, 1), reg("B", "Presidente", 202610, "FOL", 1, 1),
                         reg("C", "Vice Presidente", 202610, "FOL", 1, 1),
                         reg("D", "Assessor da Presidência", 202610, "FOL", 1, 1)]}
        self.assertEqual([x["cargo"] for x in pc.linhas(r, 2026, 10, camara=True)],
                         ["Vereador", "VEREADOR (Presidente)", "VEREADOR (Vice Presidente)",
                          "Assessor da Presidência"])
        # na prefeitura, "Presidente" (de autarquia, conselho) não vira vereador
        self.assertEqual(pc.linhas(r, 2026, 10)[1]["cargo"], "Presidente")

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = pc.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vice-prefeito", "VICE", 25000.0, 18317.38),
                          ("2026-09", "vice-prefeito", "VICE", 25000.0, 18317.38)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertTrue(all("indTipoClassificacao=AGE" in u for u in s.urls[1:]))


if __name__ == "__main__":
    unittest.main()
