"""Robô dos portais de Manaus (Prefeitura e Câmara), sem rede."""

from __future__ import annotations

import html
import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import manaus as ma

PREF = {"uf": "AM", "municipio": "Manaus", "orgao": "prefeitura", "ibge": "1302603",
        "link": "https://transparencia.manaus.am.gov.br/transparencia/v2/#/servidores/pessoal"}
CAM = PREF | {"orgao": "camara", "link": ma.SITE_CAMARA}

CAB = ("Nome completo;Secretaria;Lotação;Cargo;Vínculo;Tempo serviço;Mês;Ano;Vencimentos/Subsídios;Outras Vantagens;"
       "Abono Permanência;Remuneração Bruta;Imposto de Renda;Previdência;Outros descontos;Remuneração Líquida;")


def csv_mes(mes, linhas):
    corpo = [f"{n};Casa Civil;GABINETE;{c};CARGO COMISSIONADO;0 A;{mes};2026;{b};0,00;0,00;      {b};0;0;0;{l};"
             for n, c, b, l in linhas]
    return "\r\n".join([CAB] + corpo).encode("latin-1")


def info(nome, cargo, vant, liq):
    d = {"nome": nome, "matricula": "1", "cpf": "335.***.***-04", "cargo": cargo, "vinculo": cargo.title(),
         "subtotal_vencimentos": "—", "subtotal_vantagens": vant, "descontos": "R$ 1,00", "valor_liquido": liq}
    return f'<tr><td>{nome}</td><td><a data-info="{html.escape(json.dumps(d))}">Ver</a></td></tr>'


class ClienteFalso:
    def __init__(self):
        self.pedidos, self.falhou = [], False

    def form(self, url, campos, referer):
        self.pedidos.append((url, campos))
        if url == ma.SERVLET:
            assert campos["formato"] == "csv" and campos["criterio"] == "%"
            return f'../temp/SERVIDORES_PESSOAL23{campos["exercicio"]}{campos["mes"]}.csv'.encode()
        mes = campos["mes"]
        assert campos["per_page"] == "all"
        if mes == "11":
            return json.dumps({"success": True, "data": {"html": "", "found_posts": 0}}).encode()
        h = info("ALDENOR ERNESTO DE LIMA FILHO", "VEREADOR", "R$ 26.080,98", "R$ 19.205,36") + \
            info("ABDON CRUZ PIRES", "APC-1", "R$ 3.225,19", "R$ 3.103,62")
        return json.dumps({"success": True, "data": {"html": h, "found_posts": 2}}).encode()

    def baixar(self, url):
        self.pedidos.append((url, None))
        assert url.startswith("https://transparencia.manaus.am.gov.br/transparencia/temp/")
        if url.endswith("202612.csv"):
            return None  # o servlet devolve o caminho, mas o arquivo do mês sem folha não existe
        if url.endswith("202611.csv"):
            return CAB.encode("latin-1")
        if url.endswith("202610.csv") and not self.falhou:
            self.falhou = True
            return None  # na primeira vez o arquivo do mês não veio
        if url.endswith("202610.csv"):
            return csv_mes(10, [("RENATO FROTA MAGALHAES", "PREFEITO", "35.000,00", "25.567,38"),
                                ("FULANO", "CHEFE DO GABINETE DO PREFEITO", "20.000,00", "15.000,00"),
                                ("BELTRANO", "VICE-PRESIDENTE", "9.000,00", "8.000,00")])
        return csv_mes(9, [("DAVID ANTONIO ABISAI PEREIRA DE ALMEIDA", "PREFEITO", "35.000,00", "25.567,38"),
                           ("RENATO FROTA MAGALHAES", "VICE-PREFEITO", "33.000,00", "24.000,00")])


class TestManaus(unittest.TestCase):
    def test_prefeitura_csv(self):
        c = ClienteFalso()
        linhas, resumo = ma.coletar_prefeitura(PREF, 2, c, hoje=date(2026, 12, 1), espera=0)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "RENATO FROTA MAGALHAES", 35000.0, 25567.38),
                          ("2026-09", "prefeito", "DAVID ANTONIO ABISAI PEREIRA DE ALMEIDA", 35000.0, 25567.38),
                          ("2026-09", "vice-prefeito", "RENATO FROTA MAGALHAES", 33000.0, 24000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(sum(1 for u, f in c.pedidos if u.endswith("202610.csv")), 2)

    def test_camara(self):
        linhas, resumo = ma.coletar_camara(CAM, 1, ClienteFalso(), hoje=date(2026, 11, 20))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "ALDENOR ERNESTO DE LIMA FILHO", 26080.98, 19205.36)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertFalse(any("335." in str(vars(x)) for x in linhas))

    def test_html_sem_cpf(self):
        d = ma.ler_html_camara(info("X", "VEREADOR", "R$ 1,00", "R$ 1,00"))
        self.assertNotIn("cpf", d[0])

    def test_camara_vazia(self):
        class Vazio(ClienteFalso):
            def form(self, url, campos, referer):
                return json.dumps({"success": True, "data": {"html": "", "found_posts": 0}}).encode()
        with self.assertRaises(SemConsulta):
            ma.coletar(CAM, 2, Vazio())


if __name__ == "__main__":
    unittest.main()
