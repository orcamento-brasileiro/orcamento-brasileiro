"""Robô dos sites da Workstation (MG), sem rede."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import workstation as ws

BASE = "https://fervedouro.mg.gov.br"
FOLHA = BASE + ws.CAMINHO
PREF = {"uf": "MG", "municipio": "Fervedouro", "orgao": "prefeitura", "ibge": "3125952",
        "link": FOLHA + "selecionar/"}
CAMARA = {**PREF, "orgao": "camara", "link": "https://camarafervedouro.mg.gov.br" + ws.CAMINHO}
INICIO = ('<form action="action/"><select name="post_exercicio_fiscal" class="x"><option value="">Selecione</option>'
          '<option value="2026">2026</option><option value="2025">2025</option></select></form>')


def selecionar(meses):
    return "".join(f'<a href="{FOLHA}relatorio/?get_mes_folha_salarial={m}">Mês {m}</a>' for m in meses)


def folha(*linhas):
    tr = "".join(f"<tr><td>{n}</td><td>{c}</td><td>123</td><td>01/01/2025</td><td>{t}</td><td>40</td>"
                 f"<td>{b}</td><td>{d}</td><td>{l}</td></tr>" for n, c, t, b, d, l in linhas)
    return ("<table><thead><tr><th>Servidor</th><th>Cargo</th><th>Matrícula</th><th>Admissão</th><th>Tipo</th>"
            f"<th>Carga</th><th>Bruta</th><th>Descontos</th><th>Líquida</th></tr></thead><tbody>{tr}</tbody></table>")


class SessaoFalsa:
    def __init__(self, meses: dict, folhas: dict):
        self.meses, self.folhas, self.ano, self.pedidos = meses, folhas, None, []

    def pedir(self, url, form=None, referer=""):
        self.pedidos.append((url, form))
        if url.endswith("/action/"):
            self.ano = form["post_exercicio_fiscal"]
            return selecionar(self.meses.get(self.ano, []))
        if "get_mes_folha_salarial=" in url:
            return self.folhas.get((self.ano, url.rsplit("=", 1)[1]), "")
        if url == FOLHA or url.endswith(ws.CAMINHO):
            return INICIO
        raise AssertionError(url)


class TestWorkstation(unittest.TestCase):
    def test_prefeito_e_vice_atravessando_o_ano(self):
        s = SessaoFalsa({"2026": ["01"], "2025": ["11", "12"]}, {
            ("2026", "01"): folha(("CARLOS ARAUJO", "Prefeito", "Agente Político", "24.900,00", "6.655,12",
                                   "18.244,88"),
                                  ("ELISANDRA MARTINS", "Vice-prefeito", "Agente Político", "12.450,00", "3.231,37",
                                   "9.218,63"),
                                  ("FULANO", "Motorista do Prefeito", "Efetivo", "2.000,00", "200,00", "1.800,00")),
            ("2025", "12"): folha(("CARLOS ARAUJO", "Prefeito", "Agente Político", "24.900,00", "6.655,12",
                                   "18.244,88")),
            ("2025", "11"): folha(("CARLOS ARAUJO", "Prefeito", "Agente Político", "24.900,00", "6.655,12",
                                   "18.244,88"))})
        with mock.patch.object(ws, "eleitos_2024", return_value=[]):
            linhas, resumo = ws.coletar(PREF, 2, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-01", "prefeito", "CARLOS ARAUJO", 24900.0, 18244.88),
                          ("2026-01", "vice-prefeito", "ELISANDRA MARTINS", 12450.0, 9218.63),
                          ("2025-12", "prefeito", "CARLOS ARAUJO", 24900.0, 18244.88)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-01", 2))
        self.assertEqual(s.pedidos[0], (FOLHA, None))   # a base sai do link, sem o "selecionar/"

    def test_camara_presidente_e_pelo_nome(self):
        s = SessaoFalsa({"2026": ["10"]}, {("2026", "10"): folha(
            ("FABIO CORREA", "PRESIDENTE DA CAMARA MUNICIPAL", "Agente Político", "8.966,36", "2.221,23", "6.745,13"),
            ("ROZENI SOUZA", "VEREADOR", "Agente Político", "8.966,36", "2.273,36", "6.693,00"),
            ("ASSESSOR", "ASSESSOR PARLAMENTAR", "Comissionado", "3.000,00", "300,00", "2.700,00"))})
        with mock.patch.object(ws, "eleitos_2024", return_value=[]):
            linhas, _ = ws.coletar(CAMARA, 12, s)
        self.assertEqual([(x.nome, x.mandato) for x in linhas],
                         [("FABIO CORREA", "vereador"), ("ROZENI SOUZA", "vereador")])
        s = SessaoFalsa({"2026": ["10"]}, {("2026", "10"): folha(
            ("ROZENI SOUZA", "AGENTE POLITICO", "Agente Político", "8.966,36", "2.273,36", "6.693,00"),
            ("ASSESSOR", "ASSESSOR PARLAMENTAR", "Comissionado", "3.000,00", "300,00", "2.700,00"))})
        with mock.patch.object(ws, "eleitos_2024", return_value=[("VEREADOR", "ROZENI SOUZA")]):
            linhas, _ = ws.coletar(CAMARA, 12, s)
        self.assertEqual([(x.nome, x.mandato, x.cargo) for x in linhas],
                         [("ROZENI SOUZA", "vereador", "AGENTE POLITICO (VEREADOR pelo nome, TSE 2024)")])

    def test_sem_mandato_e_sem_folha(self):
        s = SessaoFalsa({"2026": ["10"]}, {("2026", "10"): folha(("FULANO", "Motorista", "Efetivo", "2.000,00",
                                                                     "200,00", "1.800,00"))})
        with mock.patch.object(ws, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            ws.coletar(PREF, 12, s)
        s = SessaoFalsa({}, {})
        s.pedir = lambda url, form=None, referer="": "<html>outro site</html>"
        with mock.patch.object(ws, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            ws.coletar(PREF, 12, s)


if __name__ == "__main__":
    unittest.main()
