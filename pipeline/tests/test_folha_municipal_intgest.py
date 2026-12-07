"""Testes do robô da Intgest (Câmaras do Ceará), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_intgest
"""

from __future__ import annotations

import json
import unittest
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import intgest

CAMARA = {"ibge": "2303204", "uf": "CE", "municipio": "Caririaçu", "orgao": "camara",
          "empresa": "outra:intgest.com.br", "link": "https://www.cmcaririacu.ce.gov.br/transparencia/"}


def reg(nome, cargo, vinculo, bruto, desc, folha="MENSAL"):
    return {"Nome do Servidor/Vereador": nome, "Cargo / Função": cargo, "Vínculo": vinculo,
            "Proventos / Bruto (R$)": bruto, "Descontos (R$)": desc, "Folha": folha}


HOJE = date.today()
FOLHA = [reg("ANA SILVA", "VEREADOR", "AGENTE POLÍTICO", "10.000,00", "2.500,50"),
         reg("JOSE LIMA", "PRESIDENTE", "AGENTE POLÍTICO", "15.000,00", "4.000,00"),
         reg("MARIA", "PRESIDENTE DA COMISSAO", "COMISSIONADO", "3.000,00", "0,00"),
         reg("ANA SILVA", "VEREADOR", "AGENTE POLÍTICO", "10.000,00", "0,00", folha="13º SALÁRIO"),
         reg("PEDRO", "AUXILIAR", "EFETIVO", "2.000,00", "100,00")]


class SessaoFalsa:
    def __init__(self, folhas, status=None, nova=None):
        self.folhas, self.status, self.pedidos, self.nova = folhas, list(status or []), [], nova

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if self.status:
            return self.status.pop(0), "", b""
        q = parse_qs(urlsplit(url).query)
        if urlsplit(url).path == intgest.CAMINHO_NOVO:
            if self.nova is None:
                return 404, "", b""
            if "periodo" not in q:   # a página, com o seletor dos períodos publicados
                opcoes = "".join(f'<option value="{p}">{p}</option>' for p in sorted(self.nova, reverse=True))
                return 200, "text/html", f'<select name="periodo">{opcoes}</select>'.encode()
            # período fora da lista: o site devolve o último publicado
            p = q["periodo"][0] if q["periodo"][0] in self.nova else max(self.nova)
            return 200, "application/json", json.dumps({"dados": self.nova[p]}).encode()
        if self.nova is not None:
            return 404, "", b""
        assert urlsplit(url).path == intgest.CAMINHO + "export/" and q["format"] == ["json"], url
        return 200, "application/json", json.dumps(self.folhas.get((int(q["ano"][0]), int(q["mes"][0])), [])).encode()


class TestIntgest(unittest.TestCase):
    def test_folha_mensal(self):
        self.assertTrue(intgest.folha_mensal({"Folha": "MENSAL"}))
        self.assertTrue(intgest.folha_mensal({"Folha": "Março"}))
        self.assertTrue(intgest.folha_mensal({}))
        self.assertFalse(intgest.folha_mensal({"Folha": "13º SALÁRIO"}))

    def test_presidente_agente_politico_e_vereador(self):
        self.assertEqual(intgest.cargo_de(FOLHA[1], "camara"), "VEREADOR PRESIDENTE")
        self.assertEqual(intgest.cargo_de(FOLHA[2], "camara"), "PRESIDENTE DA COMISSAO")
        self.assertEqual(intgest.cargo_de(FOLHA[1], "prefeitura"), "PRESIDENTE")

    def test_linhas_liquido_e_bruto_menos_descontos(self):
        ls = intgest.linhas(FOLHA, "camara")
        self.assertEqual(len(ls), 4)   # o 13º fica de fora
        self.assertEqual(ls[0], {"nome": "ANA SILVA", "cargo": "VEREADOR", "bruto": 10000.0, "liquido": 7499.5,
                                 "situacao": "AGENTE POLÍTICO"})

    def test_coletar(self):
        s = SessaoFalsa({(HOJE.year, HOJE.month): FOLHA})
        linhas, resumo = intgest.coletar(CAMARA, 1, s)
        self.assertEqual([(x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("ANA SILVA", "VEREADOR", 10000.0, 7499.5),
                          ("JOSE LIMA", "VEREADOR PRESIDENTE", 15000.0, 11000.0)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")
        self.assertTrue(s.pedidos[0].startswith("https://www.cmcaririacu.ce.gov.br" + intgest.CAMINHO + "export/"))

    def test_espera_no_429(self):
        s = SessaoFalsa({(HOJE.year, HOJE.month): FOLHA}, status=[429])
        linhas, _ = intgest.coletar(CAMARA, 1, s, espera=0)
        self.assertEqual(len(linhas), 2)

    def test_versao_nova(self):
        r = {"Nome": "TIAGO", "Matrícula": "1", "Folha": "Normal", "Cargo": "PREFEITO MUNICIPAL",
             "Vínculo": "NAO EFETIVO", "Remuneração Bruta": "16000.00", "Total Descontos": "4155.48",
             "Remuneração Líquida": "11844.52"}
        vice = {**r, "Nome": "MARIA", "Cargo": "VICEPREFEITO", "Remuneração Bruta": "12000.00",
                "Remuneração Líquida": "8892.38"}
        s = SessaoFalsa({}, nova={f"{HOJE.year}{HOJE.month:02d}": [r, vice, {**r, "Cargo": "ASSESSOR"}]})
        linhas, _ = intgest.coletar({**CAMARA, "orgao": "prefeitura"}, 1, s)
        self.assertEqual([(x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", "TIAGO", 16000.0, 11844.52), ("vice-prefeito", "MARIA", 12000.0, 8892.38)])

    def test_versao_nova_so_pede_os_periodos_da_pagina(self):
        r = {"Nome": "TIAGO", "Cargo": "PREFEITO MUNICIPAL", "Folha": "Normal", "Remuneração Bruta": "16000.00",
             "Remuneração Líquida": "11844.52"}
        anterior = date(HOJE.year, HOJE.month, 1) - timedelta(days=1)
        s = SessaoFalsa({}, nova={f"{anterior.year}{anterior.month:02d}": [r]})
        linhas, _ = intgest.coletar({**CAMARA, "orgao": "prefeitura"}, 2, s)
        self.assertEqual([x.competencia for x in linhas], [f"{anterior.year}-{anterior.month:02d}"])
        self.assertFalse(any(f"periodo={HOJE.year}{HOJE.month:02d}" in u for u in s.pedidos))

    def test_sem_a_pagina(self):
        with self.assertRaises(SemConsulta):
            intgest.coletar(CAMARA, 1, SessaoFalsa({}, status=[404]))


if __name__ == "__main__":
    unittest.main()
