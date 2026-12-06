"""Testes do robô da Reis & Lopes (Câmaras da Bahia) e do portal `?route=servidores` de Alagoas, sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_reislopes
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import reislopes as rl
from orcamento_pipeline.folha_municipal.robos import routeal as ra

CAMARA = {"ibge": "2923035", "uf": "BA", "municipio": "Novo Horizonte", "orgao": "camara",
          "link": "https://transparencia.cmnh.ba.gov.br"}
FORM = ('<select class="form-control" name="ano" id="t1"><option value="">2026</option>'
        '<option value="2025">2025</option><option value="2026">2026</option><option value="2027">2027</option>'
        '</select>')


def tr(nome, cargo, mes, salario, liquido):
    return (f"<tr><td>{nome}</td><td>{cargo}</td><td>{mes}</td><td>20</td><td>{salario}</td><td>0,00</td>"
            f"<td>0,00</td><td>988,07</td><td>0,00</td><td>{liquido}</td></tr>")


PAG_2026 = FORM + "<table>" + "".join([
    tr("ADILSON VIEIRA", "PRESIDENTE", "11/2026", "10.432,39", "8.016,55"),
    tr("LUAN DE ARAUJO LOPES", "VICE-PRESIDENTE", "11/2026", "10.432,39", "5.094,45"),
    tr("JEFFERSON SANTOS", "PRIMEIRO SECRETARIO", "11/2026", "10.432,39", "5.195,98"),
    tr("BRAULIO NETO", "VEREADOR", "11/2026", "10.432,39", "4.156,66"),
    tr("UALAS SANTOS", "ASSISTENTE LEGISLATIVO", "11/2026", "1.950,00", "1.798,82"),
    tr("BRAULIO NETO", "VEREADOR", "10/2026", "10.432,39", "4.156,66"),
]) + "<tr><td>Total R$ 1,00</td></tr></table>"
PAG_2025 = FORM + "<table>" + tr("BRAULIO NETO", "VEREADOR", "12/2025", "9.000,00", "4.000,00") + "</table>"
ELEITOS = [("VEREADOR", "ADILSON VIEIRA"), ("VEREADOR", "LUAN DE ARAUJO LOPES SANTOS"), ("PREFEITO", "FULANO")]


class SessaoRL:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        self.forms.append(form)
        return PAG_2025 if form and form.get("ano") == "2025" else PAG_2026


class TesteReisLopes(unittest.TestCase):
    def test_linhas(self):
        x = rl.linhas(PAG_2026)[0]
        self.assertEqual((x["nome"], x["competencia"], x["bruto"], x["liquido"]),
                         ("ADILSON VIEIRA", "2026-11", 10432.39, 8016.55))
        self.assertEqual(rl.anos(PAG_2026), [2027, 2026, 2025])

    def test_coletar(self):
        s = SessaoRL()
        linhas, resumo = rl.coletar(CAMARA, 3, s, hoje=date(2026, 12, 6), eleitos=ELEITOS)
        por_mes = {}
        for x in linhas:
            por_mes.setdefault(x.competencia, []).append(x.nome)
        # PRESIDENTE pelo nome do TSE; VICE-PRESIDENTE e SECRETARIO pelo salário igual ao dos vereadores do mês
        self.assertEqual(sorted(por_mes["2026-11"]),
                         ["ADILSON VIEIRA", "BRAULIO NETO", "JEFFERSON SANTOS", "LUAN DE ARAUJO LOPES"])
        self.assertEqual(por_mes["2025-12"], ["BRAULIO NETO"])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))
        self.assertEqual(s.forms[1]["ano"], "2025")
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))

    def test_prefeitura(self):
        with self.assertRaises(SemConsulta):
            rl.coletar(dict(CAMARA, orgao="prefeitura"), 3, SessaoRL())


PAG_AL = ("<script>function atualizar(){url='index.php?route=servidores&token=ABC123';}</script><table>"
          "<tr><th>Matrícula</th></tr>"
          "<tr><td>1</td><td>CARLOS BEZERRA</td><td>PREFEITO</td><td>16.600,00</td><td>11.012,62</td>"
          "<td>5.587,38</td></tr>"
          "<tr><td>2</td><td>ANTONIO SILVA</td><td>SECRETARIO MUNICIPAL DE FINANÇAS</td><td>6.027,00</td>"
          "<td>302,58</td><td>5.724,42</td></tr></table>")


class SessaoAL:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        return PAG_AL if "mes=11" in url or "token" not in url else "<table></table>"


class TesteRouteAL(unittest.TestCase):
    def test_coletar(self):
        s = SessaoAL()
        orgao = {"ibge": "2705804", "uf": "AL", "municipio": "Olho d'Água do Casado", "orgao": "prefeitura",
                 "link": "https://transparencia.olhodaguadocasado.al.gov.br/index.php?route=servidores"}
        linhas, resumo = ra.coletar(orgao, 1, s, hoje=date(2026, 12, 6))
        self.assertEqual([(x.nome, x.competencia, x.bruto, x.liquido) for x in linhas],
                         [("CARLOS BEZERRA", "2026-11", 16600.0, 5587.38)])
        self.assertIn("route=servidores&token=ABC123&ano=2026&mes=11", s.urls[-1])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            ra.coletar({"orgao": "camara", "link": "https://x.al.gov.br/"}, 1, SessaoAL())


if __name__ == "__main__":
    unittest.main()
