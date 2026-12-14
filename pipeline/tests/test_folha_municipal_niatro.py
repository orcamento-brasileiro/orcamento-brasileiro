"""Testes do robô do InfoPublic da Niatro (Câmara Municipal de Belém/PA), sem rede.

Os registros imitam a resposta real de api_consulta.php de setembro de 2026 (a API não tem CPF nem matrícula).

    uv run -q python -m unittest tests.test_folha_municipal_niatro
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import niatro

ORGAO = {"ibge": "1501402", "uf": "PA", "municipio": "Belém", "orgao": "camara", "empresa": "niatro",
         "link": "https://web.niatrosistemas.com.br/infopublic/cmb/transparencia/"}


def reg(nome, cargo, venc, liq, **kw):
    r = {"nome": nome, "lotacao": cargo, "cargo": cargo, "ch": 36, "admissao": "01/01/2025", "situacao_data": "Ativo",
         "contrato": "temporario", "vencimentos": venc, "vantagem_pess": 0, "gratif_natalina": 0, "ferias": 0,
         "descontos_obr": 6615.21, "descontos_facul": 0, "redutor_const": 0, "liquido": liq, "indenizacoes": 0}
    return r | kw


MES = [
    reg("AGATHA SODRE BARRA DO AMARAL", "V E R E A D O R", 24754.79, 9150.19, descontos_facul=8989.39),
    reg("ALFREDO CARDOSO COSTA", "V E R E A D O R", 24754.79, 18139.58),
    reg("ABDIEL COSTA BELTRAO", "SECRET LEGISLATIVO", 1520, 1470.97),
]


class SessaoFalsa:
    def __init__(self, ultimo=(2026, 9), natalina=()):
        self.ultimo, self.natalina, self.urls = ultimo, set(natalina), []

    def pedir(self, url, form=None, **kw):
        self.urls.append(url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        mes = (int(q["ano"][0]), int(q["mes"][0]))
        dados = [dict(r) for r in MES] if mes <= self.ultimo else []
        if mes in self.natalina:
            dados[0]["gratif_natalina"] = 12377.40
        return 200, "application/json", json.dumps({"success": True, "data": dados,
                                                    "message": f"{len(dados)} registro(s) encontrado(s)"}).encode()


class Niatro(unittest.TestCase):
    def test_vereadores_do_mes(self):
        s = SessaoFalsa()
        linhas, resumo = niatro.coletar(ORGAO, 1, s, hoje=date(2026, 12, 14))
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertEqual(sorted((x.mandato, x.nome, x.cargo, x.competencia, x.bruto, x.liquido) for x in linhas), [
            ("vereador", "AGATHA SODRE BARRA DO AMARAL", "VEREADOR", "2026-09", 24754.79, 9150.19),
            ("vereador", "ALFREDO CARDOSO COSTA", "VEREADOR", "2026-09", 24754.79, 18139.58)])
        # dezembro, novembro e outubro vazios; o endereço é o da pasta do cliente
        self.assertEqual(len(s.urls), 4)
        self.assertTrue(s.urls[0].startswith(ORGAO["link"] + "api_consulta.php?mes=12&ano=2026"))

    def test_natalina_fica_fora_do_bruto(self):
        linhas, _ = niatro.coletar(ORGAO, 2, SessaoFalsa(natalina={(2026, 8)}), hoje=date(2026, 12, 14))
        x = next(x for x in linhas if x.competencia == "2026-08" and x.nome.startswith("AGATHA"))
        self.assertEqual((x.bruto, x.situacao), (24754.79, "13º R$ 12377,40"))

    def test_cargo_soletrado(self):
        self.assertEqual(niatro.cargo("V E R E A D O R"), "VEREADOR")
        self.assertEqual(niatro.cargo("GRUPO NÍVEL MÉDIO"), "GRUPO NÍVEL MÉDIO")

    def test_so_camara(self):
        with self.assertRaises(SemConsulta):
            niatro.coletar(ORGAO | {"orgao": "prefeitura"}, 1, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
