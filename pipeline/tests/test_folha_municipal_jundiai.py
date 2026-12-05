"""Robô da Prefeitura e da Câmara de Jundiaí, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.robos import jundiai

HOJE = date(2026, 12, 5)
PREF = {"uf": "SP", "municipio": "Jundiaí", "orgao": "prefeitura", "ibge": "3525904"}
CAM = {**PREF, "orgao": "camara"}
CARGOS = [{"nome_cargo": "ASSESSOR DE POLITICAS PARA A JUVENTUDE", "codigo_cargo": "0203147"},
          {"nome_cargo": "PREFEITO", "codigo_cargo": "0701001"},
          {"nome_cargo": "VICE PREFEITO", "codigo_cargo": "0701002"}]


def func(nome, cargo, valor, mes):
    return {"codigo_funcionario": "3***110", "nome_funcionario": nome, "descricao_cargo": cargo,
            "descricao_provimento": "AGENTE POLITICO", "valor_total_venc": valor, "valor_total_mes": valor,
            "data_atualizacao": f"01/{mes + 1:02d}/2026 00:14:33"}


PREFEITURA = {("0701001", 10): [func("GUSTAVO MARTINELLI", "PREFEITO", 30456.89, 10)],
              ("0701002", 10): [func("RICARDO BENASSI", "VICE PREFEITO", 15308.3, 10)],
              ("0701001", 9): [func("GUSTAVO MARTINELLI", "PREFEITO", 30456.89, 9)]}


def bloco(nome, cargo, ref, bruto, liquido, obs=""):
    return (f"<div class='container-servidor'><div class='nome-servidor'>{nome}</div><div class='info-header'>"
            f"<strong>Cargo:</strong> {cargo} | <strong>Admissão:</strong> 01/01/2025 | <strong>ID:</strong> 507**5"
            "</div><table><thead><tr><th>Referência</th><th>Bruto (R$)</th><th>Líquido (R$)</th><th>Obs</th></tr>"
            f"</thead><tr><td>{ref}</td><td>{bruto}</td><td>{liquido}</td><td class='obs-val'>{obs}</td></tr>"
            "</table></div>")


CAMARA = {("VEREADOR", "10", "2026"): bloco("CARLA BASILIO", "VEREADOR", "10/2026", "15.897,71", "11.718,22")
          + bloco("LEANDRO JERONIMO BASSON", "VEREADOR", "10/2026", "26.496,19", "22.260,31", "Abono de Férias"),
          ("PRESIDENTE", "10", "2026"): bloco("EDICARLOS VIEIRA", "PRESIDENTE", "10/2026", "15.897,71", "11.822,49")}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if url.endswith("/Home/GetCargos"):
            return json.dumps(CARGOS)
        if "GetRemuneracaoDosFuncionarios" in url:
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            r = PREFEITURA.get((q["cargo"], int(q["mes"])), []) if q["ano"] == "2026" else []
            return json.dumps({"total_pages": 1 if r else 0,
                               "salarios": [{"titulo_sec_prov": "CASA CIVIL-AGENTE POLITICO", "remuneracao": r}]
                               if r else []})
        if url == jundiai.CAMARA and form:
            corpo = CAMARA.get((form["selecionarCargo"], form["mesSelecionado"], form["anoSelecionado"]), "")
            return f"<html><form method='post'></form>{corpo}</html>"
        return "<html></html>"


class TestJundiai(unittest.TestCase):
    def test_prefeitura_pelos_codigos_de_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = jundiai.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "GUSTAVO MARTINELLI", 30456.89, None),
                          ("2026-10", "vice-prefeito", "RICARDO BENASSI", 15308.3, None),
                          ("2026-09", "prefeito", "GUSTAVO MARTINELLI", 30456.89, None)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        cargos = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query))["cargo"]
                  for u, _ in s.pedidos if "GetRemuneracao" in u}
        self.assertEqual(cargos, {"0701001", "0701002"})

    def test_camara_vereadores_e_presidente(self):
        linhas, resumo = jundiai.coletar(CAM, 12, SessaoFalsa(), hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vereador", "CARLA BASILIO", "VEREADOR", 15897.71, 11718.22),
                          ("2026-10", "vereador", "LEANDRO JERONIMO BASSON", "VEREADOR", 26496.19, 22260.31),
                          ("2026-10", "vereador", "EDICARLOS VIEIRA", "PRESIDENTE DA CÂMARA", 15897.71, 11822.49)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_le_so_a_referencia_do_mes(self):
        pag = bloco("FULANO", "VEREADOR", "09/2026", "1,00", "1,00")
        self.assertEqual(jundiai.ler_camara(pag, 2026, 10), [])


if __name__ == "__main__":
    unittest.main()
