"""O índice de desenvolvimento das cidades (indice_cidades.py): a junção da saída do protótipo, a conferência e os arquivos do site."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline import indice_cidades as iv

DIMS = [d for d, _ in iv.DIMENSOES]


def _saida_falsa(pasta: Path) -> None:
    """Duas cidades, duas janelas, com o formato das saídas do protótipo."""
    cols = ["ibge", "nome", "uf", "habitantes", "vida_longa_da", "aviso", "arranjo", "e0_min", "e0_max",
            *[i[0] for i in iv.INDICADORES], *DIMS, "indice", "posicao", "posicao_melhor", "posicao_pior"]
    linhas = []
    for k, (ibge, nome, uf, nota, pos, regiao) in enumerate(
            [("3550308", "São Paulo", "SP", 0.8, 1, False), ("2100055", "Açailândia", "MA", 0.5, 2, True)]):
        l = {c: "" for c in cols}
        l.update(ibge=ibge, nome=nome, uf=uf, habitantes="1000", vida_longa_da="região imediata" if regiao else "cidade",
                 aviso="cobertura estimada da região 70%" if regiao else "", e0_min="70.1", e0_max="72.3",
                 indice=str(nota), posicao=str(pos), posicao_melhor="1", posicao_pior="2")
        for i in iv.INDICADORES:
            l[i[0]] = "12.345"
        for d in DIMS:
            l[d] = str(nota)
        linhas.append(l)
    with (pasta / "resultado.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(linhas)
    with (pasta / "serie.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["ibge", "janela", *DIMS, "indice"])
        w.writeheader()
        for l in linhas:
            w.writerow({"ibge": l["ibge"], "janela": "2021-2023", **{d: "0.4" for d in DIMS}, "indice": "0.4"})
            w.writerow({"ibge": l["ibge"], "janela": "2022-2024", **{d: l[d] for d in DIMS}, "indice": l["indice"]})
    pisos = {i[1]: [0.1, 0.9] for i in iv.INDICADORES}
    (pasta / "pisos_metas.json").write_text(json.dumps(pisos), encoding="utf-8")
    tipos = ["biblioteca", "museu", "teatro", "centro_cultural", "cinema"]
    with (pasta / "cultura.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", *tipos, *[f"perto_{t}" for t in tipos], "alcance"])
        w.writerow(["2100055", 2023, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        w.writerow(["2100055", 2024, 1, 0, "", 0, 0, 1, 0, 1, 0, 1, ""])   # teatro sem resposta
    with (pasta / "ambiente.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "area_km2", "desmate_ha", "desmate_prim_ha", "queimada_ha", "focos"])
        for ano in range(2015, 2026):   # 2025 fica fora: a última janela vai até 2024
            w.writerow(["2100055", ano, "5806.44", 999, 300 if ano >= 2022 else 600, 30, 1])   # só a primária conta
        w.writerow(["3550308", 2024, "", 10, 0, 0, 0])   # sem área: fica de fora


class Montar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        _saida_falsa(self.pasta)
        self.doc = iv.montar(self.pasta)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_serie_vai_da_primeira_a_ultima_janela(self):
        self.assertEqual(self.doc["janelas"], ["2021-2023", "2022-2024"])
        self.assertEqual(self.doc["janela"], "2022-2024")
        self.assertEqual(self.doc["cidades"][0]["serie"], [0.4, 0.8])

    def test_piso_e_meta_saem_na_unidade_da_pagina(self):
        ind = {i["id"]: i for i in self.doc["indicadores"]}
        self.assertEqual((ind["agua_pct"]["piso"], ind["agua_pct"]["meta"]), (10.0, 90.0))   # proporção vira %
        self.assertEqual((ind["e0"]["piso"], ind["e0"]["meta"]), (0.1, 0.9))                # anos ficam em anos

    def test_a_vida_longa_da_regiao_fica_marcada(self):
        por_nome = {x["nome"]: x for x in self.doc["cidades"]}
        self.assertTrue(por_nome["Açailândia"]["regiao"])
        self.assertFalse(por_nome["São Paulo"]["regiao"])
        self.assertIsNone(por_nome["São Paulo"]["aviso"])

    def test_a_cultura_e_a_do_ultimo_ano_da_janela(self):
        por_nome = {x["nome"]: x for x in self.doc["cidades"]}
        self.assertEqual(por_nome["Açailândia"]["cultura"], [[1, 0, None, 0, 0], [1, 0, 1, 0, 1]])
        self.assertIsNone(por_nome["São Paulo"]["cultura"])   # cidade fora do arquivo

    def test_o_ambiente_e_a_media_por_ano_da_janela_e_dos_tres_anos_antes(self):
        por_nome = {x["nome"]: x for x in self.doc["cidades"]}
        self.assertEqual(por_nome["Açailândia"]["ambiente"], [5806.4, 300, 600, 30, 30])
        self.assertIsNone(por_nome["São Paulo"]["ambiente"])

    def test_a_conferencia_aponta_o_que_nao_fecha(self):
        erros = iv.conferir(self.doc)
        self.assertTrue(any("só 2 cidades" in e for e in erros))
        self.doc["cidades"][1]["posicao"] = 1
        self.assertTrue(any("posições" in e for e in iv.conferir(self.doc)))

    def test_o_site_recebe_o_ranking_e_um_arquivo_por_estado(self):
        destino = self.pasta / "site"
        iv.para_o_site(self.doc, destino)
        cid = json.loads((destino / "cidades.json").read_text(encoding="utf-8"))
        self.assertEqual(cid["campos"], iv.CAMPOS)
        self.assertEqual(len(cid["cidades"][0]), len(iv.CAMPOS))
        self.assertEqual(sorted(p.name for p in (destino / "uf").iterdir()), ["MA.json", "SP.json"])
        ma = json.loads((destino / "uf" / "MA.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ma["cidades"]["2100055"]["indicadores"]), len(iv.INDICADORES))
        self.assertEqual(ma["cidades"]["2100055"]["cultura"][1], [1, 0, 1, 0, 1])
        self.assertEqual(ma["cidades"]["2100055"]["ambiente"][1], 300)


class Referencia(unittest.TestCase):
    def test_a_copia_de_referencia_fecha(self):
        if not iv.REFERENCIA.exists():
            self.skipTest("sem a cópia de referência")
        doc = json.loads(iv.REFERENCIA.read_text(encoding="utf-8"))
        self.assertEqual(iv.conferir(doc), [])


if __name__ == "__main__":
    unittest.main()
