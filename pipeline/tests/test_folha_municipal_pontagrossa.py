"""Robô do Portal do Servidor da Prefeitura de Ponta Grossa, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import pontagrossa as pg

ORGAO = {"uf": "PR", "municipio": "Ponta Grossa", "orgao": "prefeitura", "ibge": "4119905", "link": pg.LISTA}
HOJE = date(2026, 12, 5)


def item(numcad, nome, cargo, sitafa=1, datafa="1900-12-31 00:00:00.000", perref="2026-11-01 00:00:00.000",
         prov="22468.86", desc="6514.02"):
    return {"numemp": 1, "numcad": numcad, "nomfun": nome, "datadm": None, "sitafa": sitafa, "datafa": datafa,
            "titcar": cargo, "nomloc": "PMPG-GP", "nomesc": "Flexivel", "perref": perref, "total_prov": prov,
            "total_desc": desc}


LISTA = {"aaData": [
    item(32981, "ELIZABETH SILVEIRA SCHMIDT", "PREFEITO"),
    item(28805, "ELIZABETH SILVEIRA SCHMIDT", "PREFEITO", 7, "2024-12-30 00:00:00.000", prov=".00", desc=".00"),
    item(33025, "MOISES ELIAS RIBAS FARIA", "VICE-PREFEITO", prov="11234.43", desc="3155.84"),
    item(12714, "CLAUDIO GROKOVISKI", "SECRETARIO (SC01/3)"),
    item(40000, "FULANO", "CHEFE DE GABINETE DO PREFEITO"),
]}
HIST = {
    32981: {"aaData": [item(32981, "ELIZABETH SILVEIRA SCHMIDT", "PREFEITO", perref="2026-11-01 00:00:00.000"),
                       item(32981, "ELIZABETH SILVEIRA SCHMIDT", "PREFEITO", perref="2026-10-01 00:00:00.000",
                            prov="21523.95", desc="5726.71")]},
    33025: {"aaData": [item(33025, "MOISES ELIAS RIBAS FARIA", "VICE-PREFEITO", prov="11234.43", desc="3155.84")]},
}


class SessaoFalsa:
    def __init__(self):
        self.atual = None
        self.previews = []

    def texto(self, url, form=None, cabecalhos=None, **kw):
        if url.endswith("holerites/1"):
            assert cabecalhos and cabecalhos.get("X-Requested-With")
            return json.dumps(LISTA)
        if url.endswith("holerites_preview"):
            self.atual = form["numcad"]
            self.previews.append(form["numcad"])
            return "{}"
        if url.endswith("holerites_historico"):
            return json.dumps(HIST[self.atual])
        return "<html></html>"


class TestPontaGrossa(unittest.TestCase):
    def test_matriculas(self):
        self.assertEqual(pg.matriculas(LISTA, {"prefeito", "vice-prefeito"}, "2025-12-01"), [(1, 32981), (1, 33025)])
        # quem saiu depois do início da janela entra
        self.assertIn((1, 28805), pg.matriculas(LISTA, {"prefeito", "vice-prefeito"}, "2024-01-01"))

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = pg.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual(s.previews, [32981, 33025])
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas], [
            ("2026-11", "prefeito", "ELIZABETH SILVEIRA SCHMIDT", 22468.86, 15954.84),
            ("2026-11", "vice-prefeito", "MOISES ELIAS RIBAS FARIA", 11234.43, 8078.59),
            ("2026-10", "prefeito", "ELIZABETH SILVEIRA SCHMIDT", 21523.95, 15797.24)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            pg.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
