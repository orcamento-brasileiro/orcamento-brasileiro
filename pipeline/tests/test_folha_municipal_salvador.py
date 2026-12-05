"""Robô dos portais de Salvador (Prefeitura e Câmara), sem rede."""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import salvador as sa

PREF = {"uf": "BA", "municipio": "Salvador", "orgao": "prefeitura", "ibge": "2927408",
        "link": "https://transparencia.salvador.ba.gov.br/#/PessoalDadosAbertos"}
CAM = PREF | {"orgao": "camara", "link": sa.RH_CAMARA}


def reg(nome, cargo, mat, folha):
    return {"folha": folha, "orgao": "SEGOV", "matricula": mat, "nome": nome, "cargo": cargo, "situacao": "ATIVO",
            "vinculo": "REGIME ESPECIAL", "lotacao": "GABINETE", "tipo": "COMISSIONADO"}


class ClienteFalso:
    """Novembro de 2026 ainda vazio; outubro com prefeito (página 1), assessor e vice (página 2)."""

    def __init__(self):
        self.pedidos = []

    def post(self, caminho, corpo):
        self.pedidos.append((caminho, corpo))
        mes = corpo["dataInicio"][:7]
        if caminho.startswith("/remuneracao/gridDetalhada"):
            self.assertivas(corpo)
            pagina = int(caminho.rsplit("=", 1)[1])
            if mes != "2026-10":
                return {"dados": [], "paginacao": {"paginas": 0}}
            dados = {1: [reg("BRUNO SOARES REIS", "PREFEITO", "1", "10/2026"),
                         reg("FULANO", "ASSESSOR ESPECIAL DO PREFEITO", "2", "10/2026")],
                     2: [reg("ANA PAULA ANDRADE MATOS MOREIRA", "VICE PREFEITO", "3", "10/2026")]}[pagina]
            return {"dados": dados, "paginacao": {"paginaAtual": pagina, "paginas": 2, "total": 3}}
        mat = corpo["filtros"][0]["valor"]
        valores = {"1": ("35.000,00", "25.000,00"), "3": ("30.000,00", "21.000,00")}[mat]
        return {"infoServidor": {"dtNascimento": None},
                "infoRemuneracao": {"totalRemuneracao": valores[0], "valorLiquido": valores[1]}}

    @staticmethod
    def assertivas(corpo):
        assert corpo["filtros"] == [{"atributo": "CARGO", "valor": "PREFEIT"}]

    def pagina(self, url):
        return ('<a href="/uploads/rh/EFETIVOS E CARGOS EM COMISSAO NOVEMBRO 2025.pdf">Novembro 2025</a>'
                '<a href="/uploads/rh/EFETIVOS E CARGOS EM COMISSAO DEZEMBRO 2025.pdf">Dezembro 2025</a>'
                '<a href="/uploads/rh/ESTAGIARIOS JANEIRO 2026.pdf">Janeiro 2026</a>')


class TestSalvador(unittest.TestCase):
    def test_periodo(self):
        self.assertEqual(sa.periodo(2026, 2), {"dataInicio": "2026-02-01T03:00:00.000Z",
                                               "dataFim": "2026-02-28T03:00:00.000Z"})

    def test_prefeitura(self):
        c = ClienteFalso()
        linhas, resumo = sa.coletar_prefeitura(PREF, 1, c, hoje=date(2026, 11, 20))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "BRUNO SOARES REIS", 35000.0, 25000.0),
                          ("2026-10", "vice-prefeito", "ANA PAULA ANDRADE MATOS MOREIRA", 30000.0, 21000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 1))
        # o detalhe só é pedido para prefeito e vice, não para o assessor
        self.assertEqual([b["filtros"][0]["valor"] for u, b in c.pedidos if u.endswith("detalhamento")], ["1", "3"])

    def test_camara_sem_vereadores(self):
        with self.assertRaises(SemConsulta) as e:
            sa.coletar(CAM, 12, ClienteFalso())
        self.assertIn("2025-12", str(e.exception))


if __name__ == "__main__":
    unittest.main()
