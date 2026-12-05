"""Robô dos portais de Campinas (API da Câmara; a Prefeitura pede CPF de quem consulta), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import campinas as c
from orcamento_pipeline.folha_municipal.robos._mensal import antes

ORGAO = {"uf": "SP", "municipio": "Campinas", "orgao": "camara", "ibge": "3509502"}
A1, M1 = antes(date.today().year, date.today().month)
A2, M2 = antes(A1, M1)


def reg(ano, mes, nome, cargo, grupo, bruto, liq, ferias="0.00"):
    return {"id": 1, "matricula": "1", "ano": ano, "mes": mes, "nome_servidor": nome, "nome_cargo": cargo,
            "des_grupo": grupo, "bruto": bruto, "ferias": ferias, "antecipacao_13": "0.00",
            "remuneracao_liquida": liq}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None):
        self.urls.append(url)
        if url.endswith("anos-disponiveis/"):
            return json.dumps(sorted({A1, A2}, reverse=True))
        if "meses-disponiveis" in url:
            ano = int(url.rsplit("=", 1)[1])
            return json.dumps([{"ano": a, "mes": m} for a, m in ((A1, M1), (A2, M2), (A1, 13)) if a == ano])
        ano = int(url.split("ano=")[1].split("&")[0])
        mes = int(url.split("mes=")[1].split("&")[0])
        d = [reg(ano, mes, "ARNALDO S. P. JUNIOR", "VEREADOR / 40 horas / GABINETE VEREADOR", "VEREADORES",
                 "17800.00", "13149.52", ferias="5933.33" if (ano, mes) == (A2, M2) else "0.00"),
             reg(ano, mes, "ROGER PRADO", "CHEFE DE GABINETE DE VEREADOR / 40 horas / GABINETE", "EM COMISSAO",
                 "27744.06", "20306.82"),
             reg(ano, mes, "EX-VEREADOR", "VEREADOR / 0 horas / PENSAO", "PENSIONISTAS ATIVIDADE LEGISLATIVA",
                 "5000.00", "4000.00"),
             reg(ano, mes, "ARNALDO S. P. JUNIOR", "VEREADOR / 40 horas / GABINETE VEREADOR",
                 "VEREADORES (RESCISAO)", "0.00", "4574.33")]
        return json.dumps(d)


class TestCampinas(unittest.TestCase):
    def test_camara_so_vereadores(self):
        s = SessaoFalsa()
        linhas, resumo = c.coletar(ORGAO, 12, s)
        c1, c2 = f"{A1}-{M1:02d}", f"{A2}-{M2:02d}"
        self.assertEqual(sorted((x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas),
                         sorted([(c1, "vereador", "ARNALDO S. P. JUNIOR", "VEREADOR", 17800.0, 13149.52),
                                 (c2, "vereador", "ARNALDO S. P. JUNIOR", "VEREADOR", 17800.0, None)]))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), (c1, 2))
        self.assertFalse(any("mes=13" in u for u in s.urls))   # o 13º não é pedido

    def test_prefeitura_pede_cpf(self):
        with self.assertRaises(SemConsulta) as e:
            c.coletar({**ORGAO, "orgao": "prefeitura"}, 12, SessaoFalsa())
        self.assertIn("CPF", str(e.exception))


if __name__ == "__main__":
    unittest.main()
