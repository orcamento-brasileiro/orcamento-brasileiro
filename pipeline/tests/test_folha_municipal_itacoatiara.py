"""Robô do portal da Prefeitura de Itacoatiara (AM), sem rede: a folha não tem cargo, acha-se pelo nome (TSE)."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import itacoatiara as it

HOJE = date(2026, 12, 6)
ORGAO = {"uf": "AM", "municipio": "Itacoatiara", "orgao": "prefeitura", "ibge": "1301902",
         "link": "https://transparencia.exemplo.am.gov.br/folha-pagamento/"}
ELEITOS = [("PREFEITO", "JOÃO DA SILVA PEREIRA"), ("VICE-PREFEITO", "MARIA DE SOUZA"), ("VEREADOR", "PEDRO VEREADOR")]


def linha(ano, mes, nome, bruto, liquido):
    return (f"<tr><td>{ano}</td><td>{mes}</td><td>{nome}</td><td>GP GABINETE DO PREFEITO</td><td>{bruto}</td>"
            f"<td>1,00</td><td>{liquido}</td></tr>")


class SessaoFalsa:
    def __init__(self):
        self.buscas = []

    def texto(self, url, form=None, **kw):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.buscas.append(q["nome"])
        if (q["ano_competencia"], q["mes_competencia"]) != ("2026", "10"):
            return "<table><tr><th>ANO</th></tr></table>"
        return "<table><tr><th>ANO</th></tr>" + {
            "JOAO DA": linha(2026, "OUTUBRO", "JOÃO DA SILVA PEREIRA", "27.000,00", "19.767,38")
            + linha(2026, "OUTUBRO", "JOÃO DA SILVA", "2.000,00", "1.800,00"),   # homônimo parcial: fica fora
            "MARIA DE": linha(2026, "OUTUBRO", "MARIA DE SOUZA", "18.000,00", "13.346,65"),
        }.get(q["nome"], "") + "</table>"


class TestItacoatiara(unittest.TestCase):
    def test_acha_prefeito_e_vice_pelo_nome_exato(self):
        s = SessaoFalsa()
        with mock.patch.object(it, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = it.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "JOÃO DA SILVA PEREIRA", 27000.0, 19767.38),
                          ("2026-10", "vice-prefeito", "MARIA DE SOUZA", 18000.0, 13346.65)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(set(s.buscas), {"JOAO DA", "MARIA DE"})   # vereador não é buscado

    def test_sem_tse_e_camara(self):
        with mock.patch.object(it, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            it.coletar(ORGAO, 12, SessaoFalsa(), hoje=HOJE)
        with self.assertRaises(SemConsulta):
            it.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
