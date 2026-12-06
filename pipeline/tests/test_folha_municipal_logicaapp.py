"""Testes do robô da Lógica App (portais de Câmaras e prefeituras de PE e AL, /folha.php), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_logicaapp
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import logicaapp

CAMARA = {"ibge": "2607950", "uf": "PE", "municipio": "Jaqueira", "orgao": "camara", "empresa": "logicaapp",
          "link": "https://transparencia.jaqueira.pe.leg.br/folha.php"}
PREF = {"ibge": "2612109", "uf": "PE", "municipio": "Salgadinho", "orgao": "prefeitura", "empresa": "logicaapp",
        "link": "https://transparenciapm.salgadinho.pe.gov.br/folha.php"}


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def pedir(self, url, form=None, cabecalhos=None, **kw):
        self.pedidos.append(url)
        if url not in self.paginas:
            return 404, "text/html", b"nao achado"
        v = self.paginas[url]
        return 200, "", (v if isinstance(v, str) else json.dumps(v)).encode()

    def texto(self, url, form=None, **kw):
        st, _, corpo = self.pedir(url)
        if st >= 400:
            raise ConnectionError(url)
        return corpo.decode()


def hoje(d):
    return mock.patch("orcamento_pipeline.folha_municipal.robos._mensal.date", **{"today.return_value": d})


class TestLogicaApp(unittest.TestCase):
    def test_cargo_limpo(self):
        self.assertEqual(logicaapp.cargo_limpo("CARGO  VEREADOR"), "VEREADOR")
        self.assertEqual(logicaapp.cargo_limpo("PVICE-PREFEITO"), "VICE-PREFEITO")
        self.assertEqual(logicaapp.cargo_limpo("PPREFEITO"), "PREFEITO")
        self.assertEqual(logicaapp.cargo_limpo("PROFESSOR"), "PROFESSOR")

    def test_versao_nova(self):
        b = "https://transparencia.jaqueira.pe.leg.br/folha"
        linha = {"matricula": "33", "cpf": "***.111.111-**", "nome": "LUIS HENRIQUE", "cargo": "CARGO VEREADOR",
                 "descricao": "Eletivo", "vencimentos": "17850.00", "valor_liquido_f": "15.757,02"}
        pags = {f"{b}/anos": ["2026", "2025"], f"{b}/meses/2026": [13, 11, 10], f"{b}/meses/2025": [12]}
        for ano, mes in ((2026, 11), (2026, 10)):
            for termo in ("VEREAD", "Eletivo"):
                q = urllib.parse.urlencode({"ano": ano, "mes": mes, "busca": termo, "page": 1, "perPage": 100})
                pags[f"{b}/dados?{q}"] = {"total": 1, "rows": [linha]}
        s = SessaoFalsa(pags)
        with hoje(date(2026, 12, 6)):
            linhas, resumo = logicaapp.coletar(CAMARA, 12, s)
        self.assertEqual([(x.competencia, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "VEREADOR", 17850.0, 15757.02), ("2026-10", "VEREADOR", 17850.0, 15757.02)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertNotIn("111.111", repr(linhas))

    def test_versao_antiga_paginada(self):
        b = "https://transparenciapm.salgadinho.pe.gov.br"
        pagina = ('<select id="campoAno"><option value="2025" selected>2025</option><option value="2024">2024'
                  '</option></select><select id="campoMes"><option value="13">13º</option>'
                  '<option value="9">Setembro</option></select>')

        def url(termo, current):
            q = urllib.parse.urlencode({"ano": 2025, "mes": 9, "orgao": "", "current": current, "rowCount": 10,
                                        "searchPhrase": termo})
            return f"{b}/folhaClass.php?{q}"

        vice = {"nome": "MOIZEIS", "cpf": "00000000000", "cargo": "PVICE-PREFEITO", "descricao": "Eletivo",
                "tipo_folha": "0", "vencimentos": "8.000,00", "valor_liquido": "6.086,92"}
        outros = [{"nome": f"X{i}", "cargo": "PSECRETARIO", "tipo_folha": "0", "vencimentos": "1,00"} for i in range(10)]
        pags = {f"{b}/folha.php": pagina, f"{b}/folha.php?ano=2025": pagina, f"{b}/folha.php?ano=2024": "",
                url("PREFEIT", 1): {"total": 11, "rows": outros}, url("PREFEIT", 2): {"total": 11, "rows": [vice]},
                url("Eletivo", 1): {"total": 1, "rows": [vice]}}
        s = SessaoFalsa(pags)
        with hoje(date(2026, 12, 6)):
            linhas, resumo = logicaapp.coletar(PREF, 12, s)
        self.assertEqual([(x.mandato, x.competencia, x.bruto, x.liquido) for x in linhas],
                         [("vice-prefeito", "2025-09", 8000.0, 6086.92)])
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertNotIn("00000000000", repr(linhas))


if __name__ == "__main__":
    unittest.main()
