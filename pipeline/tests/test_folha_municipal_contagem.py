"""Robô de Contagem (portal Maxnet da Prefeitura; Câmara por identificação), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import contagem as ct

ORGAO = {"uf": "MG", "municipio": "Contagem", "orgao": "prefeitura", "ibge": "3118601",
         "link": "https://maxnet.contagem.mg.gov.br/PortalTransparenciaSm/remuFunc.html?chave=abc123"}
HOJE = date(2026, 12, 5)


def linha(tipo, nome, cargo, provento, liquido):
    r = [""] * 27
    r[2], r[3], r[4], r[6], r[7], r[20], r[26] = tipo, "999", nome, "AGENTE POLITICO", cargo, provento, liquido
    return r


FERIAS = {10: [linha("40 - Férias", "RICARDO ROCHA DE FARIA", "CAG15A - Prefeito", "39.936,48", "28.544,31"),
               linha("40 - Férias", "SICRANA", "SMMJ - Secretário Municipal", "20.690,81", "15.344,47")],
          11: [linha("40 - Férias", "RICARDO ROCHA DE FARIA", "CAG15A - Prefeito", "1,00", "1,00")]}
FOLHA = {11: [linha("1 - Normal (Mensal)", "RICARDO ROCHA DE FARIA", "CAG15A - Prefeito", "30.089,86", "21.405,51"),
              linha("4 - 13º Salário", "RICARDO ROCHA DE FARIA", "CAG15A - Prefeito", "15.000,00", "12.000,00"),
              linha("1 - Normal (Mensal)", "FULANO", "DAM-12 - DAM-12", "9.000,00", "7.000,00")],
         10: [linha("1 - Normal (Mensal)", "FULANO", "DAM-12 - DAM-12", "9.000,00", "7.000,00")]}


class SessaoFalsa:
    def __init__(self):
        self.urls = []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        assert "generico.jsp" in url and "chave=abc123" in url
        return json.dumps({"comboAno": json.dumps([{"chave": "2026"}, {"chave": "2025"}]),
                           "atualizacaoBanco": json.dumps([{"ano": "2026", "codmes": "11"}])})

    def pedir(self, url, form=None, **kw):
        self.urls.append(url)
        mes = int(url.split("&mes=")[1].split("&")[0])
        tipo = url.split("&tipoFolha=")[1]
        regs = {"1": FOLHA, "40": FERIAS}[tipo].get(mes, []) if "ano=2026" in url else []
        return 200, "application/json", json.dumps({"tabelaRelFunc": json.dumps(regs)}).encode()


class TestContagem(unittest.TestCase):
    def test_cargo_sem_codigo(self):
        self.assertEqual(ct.cargo_sem_codigo("CAG14F - Vice Prefeito"), "Vice Prefeito")
        self.assertEqual(ct.cargo_sem_codigo("DAM-12 - DAM-12"), "DAM-12")

    def test_chave_do_link(self):
        self.assertEqual(ct.chave(ORGAO["link"]), "abc123")
        self.assertEqual(ct.chave(""), ct.CHAVE)

    def test_folha_normal_e_ferias_de_quem_falta_na_normal(self):
        s = SessaoFalsa()
        linhas, resumo = ct.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "RICARDO ROCHA DE FARIA", "Prefeito", 30089.86, 21405.51),
                          # em outubro o salário saiu só na folha de férias; o 13º continua de fora
                          ("2026-10", "prefeito", "RICARDO ROCHA DE FARIA", "Prefeito", 39936.48, 28544.31)])
        self.assertIn("férias", linhas[1].situacao)
        self.assertNotIn("férias", linhas[0].situacao)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # dezembro passa do último mês publicado e nem é pedido
        self.assertFalse(any("mes=12" in u and "ano=2026" in u for u in s.urls))

    def test_camara_le_codigo_do_email(self):
        novas = [{"id": "x", "from": "validacao@cmc.mg.gov.br",
                  "text": "Código de Verificação Olá ORÇAMENTO BRASILEIRO 960482"}]
        with mock.patch.object(ct, "_mensagens", return_value=novas):
            self.assertEqual(ct._codigo_novo(set(), 0, tentativas=1), "960482")

    def test_camara_deixa_o_13_de_fora(self):
        # dezembro/2026 na Câmara (11/12/2026): só a folha do 13º
        dez = [{"nome": "Moara Correa Saboia", "cargo": "Vereador", "liquido": "16.039,13",
                "situacao": "13º Salário; Agente Político"},
               {"nome": "José Geraldo de Almeida", "cargo": "Vereador", "liquido": "10.809,70",
                "situacao": "13º Salário; Agente Político"}]
        # o rótulo da folha mensal ainda não foi visto (a coleta de 11/12 só leu dezembro); este é inventado
        mensal = {"nome": "Moara Correa Saboia", "cargo": "Vereador", "liquido": "16.000,00",
                  "situacao": "Folha Mensal; Agente Político"}
        self.assertEqual(ct.so_do_mes(dez), [])
        self.assertEqual(ct.so_do_mes(dez + [mensal]), [mensal])
        self.assertEqual(ct.so_do_mes([{**mensal, "situacao": "Rescisão; Agente Político"}]), [])

    def test_camara_usa_a_coleta_com_identificacao(self):
        resposta = ([], {"consulta": ct.CAMARA})
        with mock.patch.object(ct, "_coletar_camara", return_value=resposta) as coletar:
            self.assertEqual(ct.coletar({**ORGAO, "orgao": "camara"}, 1, SessaoFalsa(), hoje=HOJE), resposta)
        coletar.assert_called_once()


if __name__ == "__main__":
    unittest.main()
