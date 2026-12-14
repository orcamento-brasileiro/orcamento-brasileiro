"""Robô do painel público (Metabase) do TCE-MA, sem rede, com linhas reais recortadas (sem CPF)."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tcema

HOJE = date(2026, 12, 14)
PREFEITURA = {"uf": "MA", "municipio": "São José de Ribamar", "orgao": "prefeitura", "ibge": "2111201",
              "link": "https://metabase.apps.tcema.tc.br/"}
CAMARA = {**PREFEITURA, "orgao": "camara"}

COLS = ["ente", "ug", "cnpj_ug", "matriz", "cnpj_matriz", "id_folha", "mes", "nome_folha", "nome", "cpf", "cargo",
        "ocupacao", "tipo_credor", "tipo_cargo", "tipo_regime", "tipo_escolaridade", "matricula_credor",
        "codigo_cargo", "jornada", "salario_contribuicao", "remuneracao_bruta", "periodo"]
ENTE = "São José de Ribamar"


def reg(ug, matriz, mes, folha, nome, cargo, ocupacao, bruto):
    # o painel traz o cpf; aqui vai vazio (o robô não deve lê-lo)
    return [ENTE, ug, "0", matriz, "0", "1", mes, folha, nome, "***", cargo, ocupacao, "Servidor",
            "Cargo em comissão", "Estatutário", "Nível médio", "1", "1", 40, bruto, bruto, 5]


GAB, PREF, CAM = "GABINETE DO PREFEITO", "PREFEITURA MUNICIPAL", "CAMARA MUNICIPAL"
# Recortes reais de 2026 (painel 2ff81b82…, cartão "Remuneração Servidores").
LINHAS_2026 = {
    "PREFEIT": [
        reg(GAB, PREF, 10, "Folha Mensal (Normal)", "JULIO CESAR DE SOUZA MATOS", "PREFEITO", "Prefeito", 25000.0),
        reg(GAB, PREF, 10, "Folha Mensal (Normal)", "NATERCIO SILVA DOS SANTOS", "VICE-PREFEITO", "Vice-prefeito",
            12500.0),
        reg(GAB, PREF, 10, "Folha Mensal (Normal)", "DANIELLE NOGUEIRA BUNA", "CHEFE DE GABINETE DO PREFEITO ISO-1",
            "Dirigente do serviço público municipal", 12000.0),
        reg(GAB, PREF, 9, "Folha Mensal (Normal)", "JULIO CESAR DE SOUZA MATOS", "PREFEITO", "Prefeito", 25000.0),
        reg(GAB, PREF, 6, "Folha Adiantamento 13º", "JULIO CESAR DE SOUZA MATOS", "PREFEITO", "Prefeito", 12500.0),
        reg(GAB, PREF, 6, "Folha Mensal (Normal)", "JULIO CESAR DE SOUZA MATOS", "PREFEITO", "Prefeito", 25000.0),
    ],
    "VEREAD": [
        reg(CAM, CAM, 10, "Folha Complementar", "MANOEL ALBERTIN DIAS DOS SANTOS", "VEREADOR", "Vereador", 15000.0),
        reg(CAM, CAM, 10, "Folha Mensal (Normal)", "MANOEL ALBERTIN DIAS DOS SANTOS", "VEREADOR", "Vereador",
            16000.0),
        reg(CAM, CAM, 10, "Folha Mensal (Normal)", "ALANA CARDOSO LIMA", "VEREADOR", "Vereador", 16000.0),
        reg(CAM, CAM, 10, "Folha Mensal (Normal)", "ADAILDE NUNES DE ARAUJO FRAZAO",
            "DIRETOR DE GABINETE DE VEREADOR", "Dirigente do serviço público municipal", 6000.0),
    ],
    "PRESIDENTE": [
        reg(CAM, CAM, 10, "Folha Mensal (Normal)", "FRANCIMAR LIMA SILVA JACINTHO", "PRESIDENTE DA CAMARA",
            "Vereador", 16000.0),
    ],
    "POLITIC": [],
}
# 2025: o mesmo cartão, sem a coluna ocupacao.
LINHAS_2025 = {"PREFEIT": [reg(GAB, PREF, 12, "Folha Mensal (Normal)", "JULIO CESAR DE SOUZA MATOS", "PREFEITO",
                               "Prefeito", 25000.0),
                           reg(GAB, PREF, 11, "Folha Fechamento 13º", "JULIO CESAR DE SOUZA MATOS", "PREFEITO",
                               "Prefeito", 25000.0)]}


def painel_json(dashcard, card, ids):
    params = [{"id": ids[t], "slug": t, "type": "number/=" if t == "mes" else "string/="} for t in ids]
    return {"parameters": params, "dashcards": [
        {"id": 1, "card": {"id": 9, "name": "Prefeito(a)"}, "parameter_mappings": []},
        {"id": dashcard, "card": {"id": card, "name": "Remuneração Servidores"}, "parameter_mappings": [
            {"parameter_id": ids[t], "target": ["variable", ["template-tag", t]]} for t in ids]}]}


class HttpFalso:
    PAINEIS = {"2ff81b82-7741-4464-987a-49df968abada": (1781, 1654, {"ente": "e26", "mes": "m26", "cargo": "c26"},
                                                        LINHAS_2026, True),
               "739f0682-739f-4d2b-bcd9-3003d2f5de1d": (1534, 595, {"ente": "e25", "mes": "m25", "cargo": "c25"},
                                                        LINHAS_2025, False)}

    def __init__(self, entes=(ENTE,)):
        self.entes, self.urls = entes, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlparse(url)
        partes = u.path.split("/")
        uuid = partes[4]
        dashcard, card, ids, linhas, ocupacao = self.PAINEIS[uuid]
        if len(partes) == 5:
            return 200, json.dumps(painel_json(dashcard, card, ids)).encode()
        if partes[5] == "params":
            return 200, json.dumps({"values": [[e] for e in self.entes]}).encode()
        params = {p["target"][1][1]: p["value"][0] for p in json.loads(urllib.parse.parse_qs(u.query)["parameters"][0])}
        assert partes[6:] == [str(dashcard), "card", str(card)]
        assert params["ente"] == ENTE
        rows = linhas.get(params["cargo"], [])
        cols = COLS if ocupacao else [c for c in COLS if c != "ocupacao"]
        if not ocupacao:
            rows = [r[:11] + r[12:] for r in rows]
        return 202, json.dumps({"data": {"cols": [{"name": c} for c in cols], "rows": rows}}).encode()


class TestTcema(unittest.TestCase):
    def setUp(self):
        tcema._cache.clear()

    def test_folha_extra(self):
        for f in ("Folha Adiantamento 13º", "Folha Fechamento 13º", "Folha de 13 Parcela Final", "Folha Rescisão",
                  "Folha Complementar", "Adiantamento Salarial", "Folha de Férias"):
            self.assertTrue(tcema.folha_extra(f), f)
        for f in ("Folha Mensal (Normal)", "Folha Normal", "NORMAL", "Folha Mensal - vereadores",
                  "036 - Gabinete do Prefeito"):
            self.assertFalse(tcema.folha_extra(f), f)

    def test_prefeitura(self):
        http = HttpFalso()
        linhas, resumo = tcema.coletar(PREFEITURA, 12, hoje=HOJE, http=http)
        vistos = {(x.competencia, x.mandato, x.nome, x.bruto, x.situacao) for x in linhas}
        self.assertEqual(vistos, {
            ("2026-10", "prefeito", "JULIO CESAR DE SOUZA MATOS", 25000.0, "Folha Mensal (Normal)"),
            ("2026-10", "vice-prefeito", "NATERCIO SILVA DOS SANTOS", 12500.0, "Folha Mensal (Normal)"),
            ("2026-09", "prefeito", "JULIO CESAR DE SOUZA MATOS", 25000.0, "Folha Mensal (Normal)"),
            ("2026-06", "prefeito", "JULIO CESAR DE SOUZA MATOS", 25000.0, "Folha Mensal (Normal)"),   # sem o 13º
            ("2025-12", "prefeito", "JULIO CESAR DE SOUZA MATOS", 25000.0, "Folha Mensal (Normal)"),
        })
        self.assertTrue(all(x.liquido is None and x.empresa == "tcema" for x in linhas))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertIn("2ff81b82", linhas[0].fonte)
        self.assertIn("ente=S%C3%A3o%20Jos%C3%A9%20de%20Ribamar", linhas[0].fonte)
        # só os trechos de cargo da prefeitura são pedidos
        cargos = {json.loads(urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["parameters"][0])[1]["value"][0]
                  for u in http.urls if "/card/" in u}
        self.assertEqual(cargos, {"PREFEIT", "POLITIC"})

    def test_camara(self):
        linhas, resumo = tcema.coletar(CAMARA, 12, hoje=HOJE, http=HttpFalso())
        vistos = {(x.competencia, x.nome, x.cargo, x.bruto) for x in linhas}
        self.assertEqual(vistos, {
            ("2026-10", "MANOEL ALBERTIN DIAS DOS SANTOS", "VEREADOR", 16000.0),   # a complementar fica de fora
            ("2026-10", "ALANA CARDOSO LIMA", "VEREADOR", 16000.0),
            ("2026-10", "FRANCIMAR LIMA SILVA JACINTHO", "PRESIDENTE DA CAMARA", 16000.0),
        })
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")

    def test_poucos_meses_nao_pede_o_ano_anterior(self):
        http = HttpFalso()
        linhas, resumo = tcema.coletar(PREFEITURA, 2, hoje=HOJE, http=http)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-09", "2026-10"])
        self.assertFalse(any("739f0682" in u for u in http.urls))

    def test_ano_anterior_fora_do_ar_fica_o_atual(self):
        class Http2025Fora(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                if "739f0682" in url and "/card/" in url:
                    raise ConnectionError("The read operation timed out")
                return super().chamar(url, corpo, cabecalhos)

        linhas, resumo = tcema.coletar(PREFEITURA, 12, hoje=HOJE, http=Http2025Fora())
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-06", "2026-09", "2026-10"])
        self.assertIn("ano anterior não respondeu", resumo["consulta"])

    def test_ocupacao_quando_o_cargo_nao_diz(self):
        self.assertEqual(tcema.classificar("AGENTE POLITICO", "Vereador"), "vereador")
        self.assertEqual(tcema.classificar("Prefeito(a)", "Prefeito"), "prefeito")
        self.assertIsNone(tcema.classificar("SECRETARIO PESSOAL DO PREFEITO", "Secretária(o) executiva(o)"))

    def test_ente_fora_do_painel(self):
        with self.assertRaises(SemConsulta):
            tcema.coletar(PREFEITURA, 12, hoje=HOJE, http=HttpFalso(entes=("Imperatriz",)))


if __name__ == "__main__":
    unittest.main()
