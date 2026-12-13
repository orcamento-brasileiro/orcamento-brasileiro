import sqlite3
import unittest

from orcamento_pipeline.folha_municipal import elotech_servidores as coleta


ORGAO = {"ibge": "4118204", "uf": "PR", "municipio": "Paranaguá", "orgao": "prefeitura", "empresa": "elotech"}
SERVIDOR = {"nome": "SERVIDORA", "descricaoCargo": "PROFESSORA", "remuneracao": 999, "matricula": 1, "vinculo": "F"}
ELEITO = {**SERVIDOR, "descricaoCargo": "PREFEITO", "matricula": 2}


class Portal:
    base = "https://cidade.example"

    def __init__(self):
        self.detalhes = 0

    def api(self, rota, entidade, ano):
        return {"number": 0, "totalElements": 2, "last": True, "content": [SERVIDOR, ELEITO]}

    def detalhe(self, entidade, ano, pessoa):
        self.detalhes += 1
        assert pessoa == SERVIDOR
        def folha(mes, valor, desconto, tipo):
            return {"anoCompetencia": ano, "mesCompetencia": mes, "vencimentos": valor, "descontos": desconto,
                    "descricaoTipoFolha": tipo, "tipoFolha": 1}
        return {"dadosFinanceiros": [folha(10, 200, -30, "Normal"), folha(10, 100, -10, "Férias"),
                                      folha(10, 500, 0, "Diárias"), folha(11, 80, -15, "Normal")]}


class DemaisServidores(unittest.TestCase):
    def test_ficha_mensal_separada_por_fonte_com_retomada(self):
        import json

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE fichas (ent TEXT, ano INTEGER, chave TEXT, linhas TEXT, PRIMARY KEY(ent,ano,chave))")
        portal = Portal()
        for site in ("https://primeiro.example", "https://primeiro.example", "https://segundo.example"):
            portal.base = site
            coleta.consultar_ano(portal, ORGAO, 1, 2026, "2026-10", "2026-10", "2026-12-13", db)
        self.assertEqual(portal.detalhes, 2)
        fichas = [json.loads(r[0]) for r in db.execute("SELECT linhas FROM fichas")]
        self.assertEqual(len(fichas), 2)
        for linhas in fichas:
            self.assertEqual(len(linhas), 1)
            r = linhas[0]
            self.assertEqual((r["bruto"], r["liquido"], r["competencia"]), ("300.00", "260.00", "2026-10"))
            self.assertNotIn("matricula", r)
