"""Robô da consulta de servidores da Prefeitura de Campo Grande, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import campogrande as cg

ORGAO = {"uf": "MS", "municipio": "Campo Grande", "orgao": "prefeitura", "ibge": "5002704", "link": cg.CONSULTA}


def reg(nome, cargo, mes_ano, bruto):
    return {"rn": "1", "situacao": "ATIVO", "matricula": "1", "vinculo": "4", "nomefun": nome, "cpf": "12345678901",
            "codigo_cargo": "500615", "tipo_nome_cargo": cargo, "tipo_nome_funcao": None, "tipo_admissao": "MANDATO",
            "mes_ano": mes_ano, "nome_secretaria": "SECRETARIA ESPECIAL DA CASA CIVIL", "vencimentos_bruto": bruto}


class OpenerFalso:
    def __init__(self):
        self.forms = []

    def open(self, req, timeout=None):
        corpo = b'<form><input type="hidden" name="_token" value="tok123"></form>'
        if req.data:
            f = dict(urllib.parse.parse_qsl(req.data.decode()))
            self.forms.append(f)
            assert f["_token"] == "tok123" and f["download"] == "json"
            ano, mes = f["ano"], f["competencia"]
            dados = []
            if (ano, mes) in {("2026", "10"), ("2026", "09")}:
                dados = [reg("ADRIANE LOPES", "(C) PREFEITO MUNICIPAL-PREFEITO", f"{ano}-{mes}-01 00:00:00", "31912.56"),
                         reg("CAMILLA OLIVEIRA", "(C) VICE-PREFEITO MUNICIPAL-VICE/PREF", f"{ano}-{mes}-01 00:00:00",
                             "27923.60"),
                         reg("FULANO", "(C) SUBPREFEITO DISTRITO", f"{ano}-{mes}-01 00:00:00", "9000")]
            corpo = json.dumps(dados).encode()

        class R:
            def read(self_):
                return corpo

            def __enter__(self_):
                return self_

            def __exit__(self_, *a):
                return False
        return R()


class TestCampoGrande(unittest.TestCase):
    def sessao(self):
        s = cg.Sessao(pausa=0)
        s._op = OpenerFalso()
        return s

    def test_coleta(self):
        s = self.sessao()
        linhas, resumo = cg.coletar(ORGAO, 12, s, hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "ADRIANE LOPES", "PREFEITO MUNICIPAL-PREFEITO", 31912.56, None),
                          ("2026-10", "vice-prefeito", "CAMILLA OLIVEIRA", "VICE-PREFEITO MUNICIPAL-VICE/PREF",
                           27923.6, None),
                          ("2026-09", "prefeito", "ADRIANE LOPES", "PREFEITO MUNICIPAL-PREFEITO", 31912.56, None),
                          ("2026-09", "vice-prefeito", "CAMILLA OLIVEIRA", "VICE-PREFEITO MUNICIPAL-VICE/PREF",
                           27923.6, None)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual({f["tipo_nome_cargo"] for f in s._op.forms}, {"PREFEITO"})
        self.assertFalse(any("12345678901" in str(vars(x)) for x in linhas))

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            cg.coletar({**ORGAO, "orgao": "camara"}, 12, self.sessao())


if __name__ == "__main__":
    unittest.main()
