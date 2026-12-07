"""Robô dos portais da Prefeitura e da Câmara de Maceió, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.robos import maceio

PREF = {"uf": "AL", "municipio": "Maceió", "orgao": "prefeitura", "ibge": "2704302", "link": maceio.PAGINA_PREF}
CAM = {**PREF, "orgao": "camara", "link": maceio.LISTA_CAMARA}


def serv(comp, nome, cargo, org, bruto, desc):
    return {"nuAnoMesReferencia": comp, "sgOrgao": org, "nmServidor": nome, "nuCpf": "12345678901", "cargo": cargo,
            "relacaoTrabalho": "AGENTE POLÍTICO", "valorTotalBruto": bruto, "valorTotalBeneficios": 0,
            "valorTotalDescontos": desc}


API = {"202612": [], "202611": [serv("202611", "RODRIGO CUNHA", "PREFEITO", "GABCIVIL", 20000, 3368.23)],
       "202604": [serv("202604", "JOAO CALDAS", "PREFEITO", "GABCIVIL", 3666.68, 328.59),
                  serv("202604", "RODRIGO CUNHA", "PREFEITO", "GABCIVIL", 18000, 3009.63),
                  serv("202604", "RODRIGO CUNHA", "VICE-PREFEITO", "GVP", 3208.33, 0)],
       "202605": [serv("202605", "JOAO CALDAS", "PREFEITO", "GABCIVIL", None, None),
                  serv("202605", "RODRIGO CUNHA", "PREFEITO", "GABCIVIL", 20000, 3368.23)]}

RELATORIO = {2026: [("ALDO LOUREIRO", "VEREADOR", "09 / 2026"), ("ALDO LOUREIRO", "VEREADOR", "08 / 2026"),
                    ("ANA ASSESSORA", "ASSESSORIA PARLAMENTAR", "09 / 2026"), ("BIA SILVA", "VEREADORA", "09 / 2026")],
             2025: [("ALDO LOUREIRO", "VEREADOR", "12 / 2025"), ("ALDO LOUREIRO", "VEREADOR", "13 / 2025"),
                    ("ALDO LOUREIRO", "VEREADOR", "11 / 2025")]}
MATR = {"ALDO LOUREIRO": "00002163", "BIA SILVA": "00009999"}


def relatorio(ano):
    trs = "".join(f"<tr><td>{n}</td><td>{c}</td><td align='center'>{r}</td></tr>" for n, c, r in RELATORIO[ano])
    return f"<table><thead><tr><th>Servidor</th><th>Cargo</th><th>Referência</th></tr></thead><tbody>{trs}</tbody>"


def lista(nome, ano):
    trs = ""
    for n, c, r in RELATORIO.get(ano, []):
        if n == nome:
            mes = r[:2]
            trs += (f"<tr onclick=\"location.href = '{maceio.CAMARA}salarios-subsidios-detalhes&matricula={MATR[n]}"
                    f"&mes={mes}&ano={ano}';\" style=\"cursor:pointer;\"><td class=\"text-left\">{n}</td>"
                    f"<td class=\"text-left\">{c}</td><td class=\"text-center\">{r}</td></tr>")
    return f"<table><tbody>{trs}</tbody></table>"


def detalhe(nome, mes):
    rem = "18.991,68" if nome == "ALDO LOUREIRO" else "17.000,00"
    ev = "1.000,00" if mes == "08" else "0,00"
    linhas = [("Servidor", nome), ("Cargo", "VEREADOR"), ("CPF", "***24-34"), ("Lotação", "VEREADOR"),
              ("Remuneração", f"R$ {rem}"), ("Abono", "R$ 0,00"), ("Eventuais", f"R$ {ev}"),
              ("Desconto", "R$ 5.030,33"), ("Salário Líquido", "R$ 13.961,35")]
    return "<table><tbody>" + "".join(f"<tr>\n<td>{a}</td>\n<td>{b}</td>\n</tr>" for a, b in linhas) + "</tbody>"


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, referer=None):
        self.pedidos.append((url, form))
        if url.startswith(maceio.API):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            assert q["relacaoTrabalho"] == "AGENTE POLÍTICO"
            return json.dumps(API.get(q["nuAnoMesReferencia"], []))
        if "excel_sal_subs.php" in url:
            ano = int(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["ano"])
            return relatorio(ano) if ano in RELATORIO else "<table></table>"
        if url == maceio.LISTA_CAMARA:
            return lista(form["servidor"], int(form["ano"]))
        if "detalhes&matricula=" in url:
            matr = url.split("matricula=")[1].split("&")[0]
            nome = next(n for n, m in MATR.items() if m == matr)
            return detalhe(nome, url.split("mes=")[1][:2])
        raise AssertionError(url)


class TestMaceio(unittest.TestCase):
    def test_prefeitura(self):
        linhas, resumo = maceio.coletar(PREF, 12, SessaoFalsa(), hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "RODRIGO CUNHA", 20000.0, 16631.77),
                          ("2026-05", "prefeito", "RODRIGO CUNHA", 20000.0, 16631.77),
                          ("2026-04", "prefeito", "JOAO CALDAS", 3666.68, 3338.09),
                          ("2026-04", "prefeito", "RODRIGO CUNHA", 18000.0, 14990.37),
                          ("2026-04", "vice-prefeito", "RODRIGO CUNHA", 3208.33, 3208.33)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))
        self.assertFalse(any("12345678901" in str(vars(x)) for x in linhas))

    def test_camara(self):
        s = SessaoFalsa()
        linhas, resumo = maceio.coletar(CAM, 3, s, hoje=date(2026, 12, 5))
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto, x.liquido) for x in linhas),
                         [("2025-12", "ALDO LOUREIRO", 18991.68, 13961.35),
                          ("2026-08", "ALDO LOUREIRO", 19991.68, 13961.35),
                          ("2026-09", "ALDO LOUREIRO", 18991.68, 13961.35),
                          ("2026-09", "BIA SILVA", 17000.0, 13961.35)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-09", 3))
        # o mês 13 (13º) e o mês além do pedido (11/2025) não abrem detalhe; a assessora não é buscada
        detalhes = [u for u, f in s.pedidos if "detalhes" in u]
        self.assertFalse(any("mes=13" in u or "mes=11&ano=2025" in u for u in detalhes))
        self.assertFalse(any(f and f.get("servidor") == "ANA ASSESSORA" for u, f in s.pedidos))
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))

    def test_detalhe_nao_le_cpf(self):
        self.assertNotIn("CPF", maceio.detalhe(detalhe("ALDO LOUREIRO", "09")))


if __name__ == "__main__":
    unittest.main()
