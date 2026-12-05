"""Robô dos portais de Recife (Prefeitura e Câmara), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import recife as re_

PREF = {"uf": "PE", "municipio": "Recife", "orgao": "prefeitura", "ibge": "2611606",
        "link": re_.PREFEITURA + "remuneracaoServidores.php"}
CAM = PREF | {"orgao": "camara", "link": re_.CAMARA + "remuneracaoServidores.php"}
ELEITOS = [("VEREADOR", "FULANO DE TAL"), ("PREFEITO", "JOÃO HENRIQUE DE ANDRADE LIMA CAMPOS"),
           ("VICE-PREFEITO", "VICTOR MARQUES ALVES")]


def pref(nome, categoria, cargo, bruto, liq, lotacao):
    return ["<a cpf='***.451.794-**'>+</a>", "PREFEITURA DA CIDADE DO RECIFE", "***.451.794-**", "1", nome,
            categoria, cargo, "0,00", "0,00", bruto, "0,00", liq, lotacao, "None", "01/01/2025", "40"]


def cam(nome, cargo, funcao, bruto, liq):
    return ["<a>+</a>", "***.674.824.-**", "1090", nome, "VEREADORES", cargo, funcao, bruto, "7.200,50", liq,
            "VEREADORES", "null", "01/01/2013", "40"]


class ClienteFalso:
    def __init__(self, tabelas: dict):
        self.t, self.pedidos = tabelas, []

    def chamar(self, url, cabecalhos=None, **kw):
        self.pedidos.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        base = re_.CAMARA if url.startswith(re_.CAMARA) else re_.PREFEITURA
        dados = self.t.get((base, q["ano"], q["mes"], q["nome"], q["categoria"], q["orgao"]), [])
        ini, n = int(q["iDisplayStart"]), int(q["iDisplayLength"])
        return 200, json.dumps({"iTotalRecords": len(dados), "iTotalDisplayRecords": len(dados),
                                "aaData": dados[ini:ini + n]}).encode()


class TestRecife(unittest.TestCase):
    def test_nome_compativel(self):
        self.assertTrue(re_.nome_compativel("JOAO HENRIQUE DE A LIMA CAMPOS", "JOÃO HENRIQUE DE ANDRADE LIMA CAMPOS"))
        self.assertTrue(re_.nome_compativel("VICTOR MARQUES ALVES", "VICTOR MARQUES ALVES"))
        self.assertFalse(re_.nome_compativel("MARIA VICTORIA PEREIRA MARQUES", "VICTOR MARQUES ALVES"))
        self.assertFalse(re_.nome_compativel("JOAO HENRIQUE DE B LIMA CAMPOS", "JOÃO HENRIQUE DE ANDRADE LIMA CAMPOS"))

    def test_prefeitura_pelos_gabinetes(self):
        P = re_.PREFEITURA
        t = {(P, "2026", "04", "JOAO HENRIQUE", "", ""): [
                pref("JOAO HENRIQUE DE A LIMA CAMPOS", "EXTRA QUADRO", "SERV.S/VINCULO EMPREGATICIO", "16.250,00",
                     "14.968,74", "GABINETE DO PREFEITO")],
             (P, "2026", "04", "VICTOR MARQUES", "", ""): [
                pref("VICTOR MARQUES ALVES", "EXTRA QUADRO", "SERV.S/VINCULO EMPREGATICIO", "20.133,33", "19.046,71",
                     "GABINETE DA SEINFRA"),
                pref("VICTOR MARQUES ALVES", "EXTRA QUADRO", "SERV.S/VINCULO EMPREGATICIO", "24.166,67", "17.713,21",
                     "GABINETE DO PREFEITO"),
                pref("VICTOR MARQUES ALVES", "CONTRIBUINTE INDIVIDUAL", "MEMBRO CONSELHO FISCAL", "4.800,00",
                     "4.272,00", "CONSELHO FISCAL E ADMINISTRATIVO"),
                pref("MARIA VICTORIA PEREIRA MARQUES", "ESTAGIARIOS", "ESTAGIARIO", "777,00", "777,00",
                     "GABINETE DO PREFEITO")],
             (P, "2026", "03", "VICTOR MARQUES", "", ""): [
                pref("VICTOR MARQUES ALVES", "EXTRA QUADRO", "SERV.S/VINCULO EMPREGATICIO", "0,00", "0,00",
                     "GABINETE DO VICE PREFEITO")]}
        with mock.patch.object(re_, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = re_.coletar_prefeitura(PREF, 2, ClienteFalso(t), hoje=date(2026, 4, 30))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-04", "prefeito", "JOAO HENRIQUE DE A LIMA CAMPOS", 16250.0, 14968.74),
                          ("2026-04", "prefeito", "VICTOR MARQUES ALVES", 24166.67, 17713.21),
                          ("2026-03", "vice-prefeito", "VICTOR MARQUES ALVES", 0.0, 0.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-04", 2))
        self.assertEqual(linhas[0].cargo, "SERV.S/VINCULO EMPREGATICIO (GABINETE DO PREFEITO)")

    def test_prefeitura_sem_tse(self):
        with mock.patch.object(re_, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            re_.coletar_prefeitura(PREF, 2, ClienteFalso({}))

    def test_camara_vereadores_paginados(self):
        C = re_.CAMARA
        vereadores = [cam(f"VEREADOR {i:02d}", "VEREADOR", "VEREADOR", "23.428,64", "16.228,14") for i in range(150)]
        vereadores[0] = cam("ANA LUCIA DO REGO FERREIRA", "VEREADOR", "PRESIDENTE", "23.428,64", "17.178,80")
        O = re_.ORGAO_CAMARA
        t = {(C, "2026", "10", "", "VEREADORES", O): vereadores,
             # o pagamento à parte de agosto e setembro de 2026 vem com outro órgão e não é pedido
             (C, "2026", "10", "", "VEREADORES", ""): vereadores + [cam("EX VEREADOR", "VEREADOR", "VEREADOR",
                                                                         "18.980,00", "14.165,01")],
             (C, "2026", "09", "", "VEREADORES", O): [cam("X", "SERVIDOR OUT PREFEITURAS CMR", "X", "1,00", "1,00")]}
        linhas, resumo = re_.coletar_camara(CAM, 2, ClienteFalso(t), hoje=date(2026, 11, 5))
        self.assertEqual(len(linhas), 150)
        self.assertEqual((linhas[0].nome, linhas[0].cargo, linhas[0].bruto, linhas[0].liquido),
                         ("ANA LUCIA DO REGO FERREIRA", "VEREADOR / PRESIDENTE", 23428.64, 17178.8))
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 1))
        self.assertFalse(any("***" in str(vars(x)) for x in linhas))


if __name__ == "__main__":
    unittest.main()
