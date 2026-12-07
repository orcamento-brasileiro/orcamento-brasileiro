"""Testes do robô do SIG da Prodata, sem rede: um Http falso que responde como a API de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_prodataweb
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import prodataweb as pd

BASE = "https://teste.prodataweb.inf.br/sig"
TOKEN = "t" * 40


def _r(nome, cargo, funcao=None, mat=1, prov="6601.27", liq="5268.22", vinculo="AGENTES POLITICOS"):
    return {"matricula": mat, "nome_servidor": nome, "cargo": cargo, "funcao": funcao, "vinculo": vinculo,
            "setor": "GABINETE", "unidade": "PREFEITURA", "data_admissao": "2025-01-01", "proventos": prov,
            "proventos_13": "0.00", "proventos_ferias": "0.00", "proventos_rescisao": "0.00",
            "proventos_agrupados": prov, "descontos": "1.00", "liquido": liq, "ano": 2026, "mes": 1}


class HttpFalso:
    """cargos: {id: descricao}; folha: {(gestao, "AAAA-MM", situacao): [linhas]} — filtra por cargo/função pela
    descrição do id, como o portal (que compara o código do cadastro)."""

    def __init__(self, cargos, folha, ultimo=(2026, 11), expira_uma_vez=False):
        self.cargos, self.folha, self.ultimo = cargos, folha, ultimo
        self.expira = expira_uma_vez
        self.pedidos = []
        self.logins = 0

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert url.startswith(BASE + "/rest/"), url
        h = cabecalhos or {}
        ts = h["x-timestamp"]
        esperado = base64.b64encode(hmac.new(b"request-prodata-hash-code", f"sig-frontend|{ts}".encode(),
                                             hashlib.sha256).digest()).decode()
        if h.get("x-request-signature") != esperado or h.get("x-client-id") != "sig-frontend":
            return 401, "Assinatura inválida".encode()
        metodo = url[len(BASE) + len("/rest/"):]
        self.pedidos.append((metodo, corpo))
        if metodo == "loginController/validarLoginParaModuloPublico":
            assert corpo == {"modulo": "TRANSPARENCIA", "token": pd.TOKEN_MODULO_PUBLICO}
            self.logins += 1
            return 200, json.dumps({"token": TOKEN, "login": "$TRANSPARENCIA", "cpfNfe": None}).encode()
        if h.get("x-auth-token") != TOKEN:
            return 401, b'{"status":"SYSTEM_SESSAO_EXP","errors":null}'
        if self.expira and metodo == "folhaContratoController/getDadosDoPortal":
            self.expira = False
            return 401, b'{"status":"SYSTEM_SESSAO_EXP","errors":null}'
        if metodo == "folhaContratoController/getUltimoAnoMesDaFolhaFechada":
            return 200, json.dumps({"ano": self.ultimo[0], "mes": self.ultimo[1]}).encode()
        if metodo == "cargoController/autoComplete":
            t = corpo["tabela"]["descricao"].upper()
            return 200, json.dumps([{"id_cargo": i, "descricao": d} for i, d in self.cargos.items() if t in d]).encode()
        assert metodo == "folhaContratoController/getDadosDoPortal", metodo
        comp = f"{corpo['anoProventos']:04d}-{corpo['mesProventos']:02d}"
        linhas = self.folha.get((corpo["gestao"], comp, corpo["situacao"]), [])
        if corpo["cargo"] is not None:
            linhas = [r for r in linhas if r["cargo"] == self.cargos[corpo["cargo"]]]
        if corpo["funcao"] is not None:
            linhas = [r for r in linhas if r["funcao"] == self.cargos[corpo["funcao"]]]
        return 200, json.dumps(linhas).encode()


CARGOS = {9: "PREFEITO", 78: "VICE PREFEITO", 107: "ASS GABINETE PREFEITO", 604: "PREFEITO PENSAO VITALICIA",
          2: "VEREADOR", 3: "PRESIDENTE", 4: "ASSESSOR DE VEREADOR"}
PREF = {"ibge": "5205109", "uf": "GO", "municipio": "Teste", "orgao": "prefeitura",
        "link": "https://teste.prodataweb.inf.br/sig/app.html#/transparencia/transparencia-folha-pagamento/"}
CAM = PREF | {"orgao": "camara",
              "link": "https://teste.prodataweb.inf.br/sig/app.html#/transparencia/transparencia-folha-pagamento/1"}


def _folha_pref():
    f = {}
    for m in range(1, 11):
        comp = f"2026-{m:02d}"
        f[(None, comp, "A")] = [
            _r("ANA PREFEITA", "PREFEITO", mat=10, prov="41804.04", liq="30500.31"),
            # Como em Catalão: cargo "-", mandato na função.
            _r("BETO VICE", "-", "VICE PREFEITO", mat=11, prov="23628.38", liq="17322.95"),
            _r("CAIO ASSESSOR", "ASS GABINETE PREFEITO", mat=12, prov="3028.72", liq="2529.45", vinculo="EM COMISSAO"),
            _r("DORA EX", "PREFEITO PENSAO VITALICIA", mat=13, prov="9000.00", vinculo="PENSIONISTA"),
            # A folha sem gestão traz também a Câmara: na prefeitura não entra.
            _r("EVA VEREADORA", "VEREADOR", "VEREADOR", mat=14),
        ]
        f[(None, comp, "I")] = [_r("FABIO EXONERADO", "PREFEITO", mat=15, prov="0.00", liq="0.00")]
    return f


class TestProdata(unittest.TestCase):
    def test_raiz_e_gestao(self):
        self.assertEqual(pd.raiz(CAM["link"]), (BASE, 1))
        self.assertEqual(pd.raiz(PREF["link"]), (BASE, None))
        with self.assertRaises(SemConsulta):
            pd.raiz("https://outro.com.br/sig/app.html")
        self.assertEqual(pd.raiz("https://mineiros.gdc.net.br/sig/app.html#/transparencia/transparencia-folha-pagamento/"),
                         ("https://mineiros.gdc.net.br/sig", None))

    def test_mandato_do_cargo(self):
        self.assertEqual(pd.mandato_do_cargo("PREFEITO MUNICIPAL", False), "prefeito")
        self.assertEqual(pd.mandato_do_cargo("VICE-PREFEITO", False), "vice-prefeito")
        self.assertIsNone(pd.mandato_do_cargo("PREFEITO PENSAO VITALICIA", False))
        self.assertIsNone(pd.mandato_do_cargo("VEREADOR", False))   # prefeitura: só prefeito e vice
        self.assertIsNone(pd.mandato_do_cargo("CHEFE DE GABINETE DO PREFEITO", False))
        self.assertEqual(pd.mandato_do_cargo("VEREADOR", True), "vereador")
        self.assertEqual(pd.mandato_do_cargo("PRESIDENTE", True), "vereador")
        self.assertIsNone(pd.mandato_do_cargo("PRESIDENTE", False))
        self.assertIsNone(pd.mandato_do_cargo("PREFEITO", True))
        self.assertIsNone(pd.mandato_do_cargo("ASSESSOR DE VEREADOR", True))
        self.assertIsNone(pd.mandato_do_cargo("-", True))

    def test_prefeitura(self):
        http = HttpFalso(CARGOS, _folha_pref())
        linhas, resumo = pd.coletar(PREF, 3, pd.Portal(BASE, http))
        # 11/2026 é o "último fechado", mas sem linhas: os 3 meses são 10, 9 e 8.
        self.assertEqual(sorted({ln.competencia for ln in linhas}), ["2026-08", "2026-09", "2026-10"])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        por = {(ln.nome, ln.competencia): ln for ln in linhas}
        self.assertEqual(len(linhas), 6)   # prefeita e vice, 3 meses; nem assessor, nem pensão, nem vereadora
        a = por[("ANA PREFEITA", "2026-10")]
        self.assertEqual((a.mandato, a.cargo, a.bruto, a.liquido, a.situacao, a.empresa),
                         ("prefeito", "PREFEITO", 41804.04, 30500.31, "AGENTES POLITICOS", "prodataweb"))
        b = por[("BETO VICE", "2026-10")]
        self.assertEqual((b.mandato, b.cargo), ("vice-prefeito", "VICE PREFEITO"))
        self.assertNotIn("FABIO EXONERADO", {ln.nome for ln in linhas})
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        # Só pediu a folha pelos ids de mandato (9 e 78), nunca pelo assessor nem pela pensão.
        pedidos = {(c["cargo"], c["funcao"]) for m, c in http.pedidos if m.endswith("getDadosDoPortal")}
        self.assertEqual({x for par in pedidos for x in par if x is not None}, {9, 78})
        self.assertEqual(http.logins, 1)

    def test_camara_com_gestao(self):
        f = {(1, "2026-06", "A"): [_r("EVA VEREADORA", "VEREADOR", "VEREADOR", mat=14),
                                   _r("GIL", "PRESIDENTE", mat=16, prov="9000.00"),
                                   _r("HUGO", "ASSESSOR DE VEREADOR", mat=17, prov="3000.00")],
             (None, "2026-06", "A"): [_r("ANA PREFEITA", "PREFEITO", mat=10)]}
        linhas, resumo = pd.coletar(CAM, 12, pd.Portal(BASE, HttpFalso(CARGOS, f)))
        self.assertEqual(sorted((ln.nome, ln.mandato) for ln in linhas), [("EVA VEREADORA", "vereador"), ("GIL", "vereador")])
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertTrue(all(ln.fonte.endswith("/transparencia-folha-pagamento/1") for ln in linhas))

    def test_sessao_expira_no_meio(self):
        http = HttpFalso(CARGOS, _folha_pref(), expira_uma_vez=True)
        linhas, _ = pd.coletar(PREF, 1, pd.Portal(BASE, http))
        self.assertEqual(http.logins, 2)
        self.assertEqual(len(linhas), 2)

    def test_sem_cargo_de_mandato(self):
        with self.assertRaises(SemConsulta):
            pd.coletar(PREF, 3, pd.Portal(BASE, HttpFalso({107: "ASS GABINETE PREFEITO"}, {})))

    def test_nao_guarda_dado_pessoal(self):
        linhas, _ = pd.coletar(PREF, 1, pd.Portal(BASE, HttpFalso(CARGOS, _folha_pref())))
        texto = json.dumps([ln.__dict__ for ln in linhas])
        self.assertNotIn("2025-01-01", texto)     # data de admissão
        self.assertNotIn('"10"', texto)            # matrícula
        self.assertNotIn("GABINETE", texto)       # lotação


if __name__ == "__main__":
    unittest.main()
