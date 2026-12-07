"""Testes do robô do portal da Ecos Sistemas em icontainer.run, sem rede: uma API falsa que responde como a de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_icontainer
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import icontainer

BASE = "https://transparencia.vps7615.panel.icontainer.run"
SLUG = "camara-municipal-de-poco-brancorn"


def _serv(i, nome, cargo, bruto, liquido, periodo):
    return {"id": f"s{i}", "matricula": str(i), "nomeCompleto": nome, "cpfMascarado": "***.***.***-00",
            "cargo": cargo, "funcao": cargo, "vinculo": "Outros", "lotacao": "CM POÇO BRANCO/RN",
            "tipoFolha": "Regular",
            "folhaPeriodo": {"periodoRef": f"{periodo}-01T00:00:00.000Z", "tipoFolha": "Regular",
                             "remuneracao": {"salarioBruto": bruto, "salarioLiquido": liquido, "valorFixo": bruto}}}


# (ano, mês) -> pessoas da folha
FOLHAS = {
    (2026, 11): [_serv(1, "ANA", "Vereador(a)", "7107.32", "5516.37", "2026-11"),
                 _serv(2, "BIA", "Presidente", "8778.37", "3333.93", "2026-11"),
                 _serv(3, "CAIO", "Assessor Parlamentar", "2000", "1800", "2026-11"),
                 _serv(4, "DUDA", "Vereador/Presidente", "6600", "3072.5", "2026-11")]
    + [_serv(10 + i, f"VEREADORA {i}", "Vereador (a)", "5300", "4647.65", "2026-11") for i in range(5)],
    (2026, 10): [_serv(1, "ANA", "Vereador(a)", "7107.32", "5500", "2026-10")],
    # setembro sem folha
    (2026, 8): [_serv(1, "ANA", "Vereador(a)", "7000", "5400", "2026-08")],
}


class HttpFalso:
    def __init__(self, folhas, ultimo="2026-11", orgao_existe=True):
        self.folhas, self.ultimo, self.existe = folhas, ultimo, orgao_existe
        self.urls = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        if not self.existe:
            return 404, b'{"error":"\xc3\x93rg\xc3\xa3o n\xc3\xa3o encontrado"}'
        if u.path == f"/api/v1/{SLUG}":
            return 200, json.dumps({"slug": SLUG, "ultimoPeriodoFolha": self.ultimo}).encode()
        assert u.path == f"/api/v1/{SLUG}/servidores", url
        pessoas = self.folhas.get((int(q["ano"]), int(q["mes"])), [])
        termo = q["busca"].lower()
        achados = [p for p in pessoas if termo in (p["nomeCompleto"] + p["cargo"] + p["lotacao"]).lower()]
        limite, pagina = int(q["limit"]), int(q.get("page", 1))
        lote = achados[(pagina - 1) * limite: pagina * limite]
        return 200, json.dumps({"servidores": lote, "total": len(achados), "page": pagina, "limit": limite}).encode()


ORGAO = {"uf": "RN", "municipio": "Poço Branco", "orgao": "camara", "ibge": "2410108",
         "link": f"{BASE}/{SLUG}/remuneracao"}


class TestIcontainer(unittest.TestCase):
    def _api(self, http):
        return icontainer.Api(BASE, SLUG, http)

    def test_ler_link(self):
        self.assertEqual(icontainer.ler_link(f"{BASE}/camara-municipal-de-jandairarn/remuneracao/123/2026-04-01"),
                         (BASE, "camara-municipal-de-jandairarn"))
        self.assertEqual(icontainer.ler_link(f"{BASE}/{SLUG}/remuneracao"), (BASE, SLUG))
        with self.assertRaises(SemConsulta):
            icontainer.ler_link(BASE + "/")

    def test_mandato(self):
        m = icontainer.mandato_do
        self.assertEqual(m({"cargo": "Vereador (a)"}, "camara"), "vereador")
        self.assertEqual(m({"cargo": "Vereador(a)/Presidente"}, "camara"), "vereador")
        self.assertEqual(m({"cargo": "Presidente"}, "camara"), "vereador")
        self.assertIsNone(m({"cargo": "Presidente"}, "prefeitura"))
        self.assertIsNone(m({"cargo": "Assessor Parlamentar"}, "camara"))
        self.assertEqual(m({"cargo": "Prefeito Municipal"}, "prefeitura"), "prefeito")

    def test_coleta(self):
        http = HttpFalso(FOLHAS)
        linhas, resumo = icontainer.coletar(ORGAO, 3, api=self._api(http), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["consulta"], f"{BASE}/{SLUG}/remuneracao")
        nov = [ln for ln in linhas if ln.competencia == "2026-11"]
        self.assertEqual(len(nov), 8)   # ANA, BIA (Presidente), DUDA e as 5 vereadoras; sem o assessor
        self.assertEqual({ln.mandato for ln in linhas}, {"vereador"})
        bia = next(ln for ln in nov if ln.nome == "BIA")
        self.assertEqual((bia.bruto, bia.liquido, bia.cargo, bia.situacao), (8778.37, 3333.93, "Presidente", "Regular"))
        self.assertEqual(bia.fonte, f"{BASE}/{SLUG}/remuneracao?periodo=2026-11")
        self.assertEqual(bia.empresa, "icontainer")
        self.assertEqual(sorted(ln.competencia for ln in linhas if ln.nome == "ANA"), ["2026-08", "2026-10", "2026-11"])
        self.assertNotIn("CAIO", {ln.nome for ln in linhas})
        # Nenhuma linha leva o CPF mascarado.
        self.assertFalse(any("***" in str(v) for ln in linhas for v in vars(ln).values()))
        # Pediu só os cargos de mandato (fora o total do mês, com limit=1).
        buscas = {urllib.parse.parse_qs(urllib.parse.urlsplit(u).query, keep_blank_values=True)["busca"][0]
                  for u in http.urls if "servidores" in u and "limit=1&" not in u and not u.endswith("limit=1")}
        self.assertEqual(buscas, set(icontainer.BUSCA_CARGOS))

    def test_pagina(self):
        icontainer.POR_PAGINA, antes = 3, icontainer.POR_PAGINA
        try:
            linhas, _ = icontainer.coletar(ORGAO, 1, api=self._api(HttpFalso(FOLHAS)), hoje=date(2026, 12, 5))
        finally:
            icontainer.POR_PAGINA = antes
        self.assertEqual(len(linhas), 8)

    def test_para_depois_de_meses_vazios(self):
        http = HttpFalso({(2026, 11): FOLHAS[(2026, 11)]})
        linhas, resumo = icontainer.coletar(ORGAO, 12, api=self._api(http), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertEqual(len([u for u in http.urls if "limit=1" in u and "busca=&" in u]), 1 + icontainer.MESES_VAZIOS)

    def test_sem_ultimo_periodo_usa_hoje(self):
        http = HttpFalso(FOLHAS, ultimo=None)
        _, resumo = icontainer.coletar(ORGAO, 1, api=self._api(http), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_orgao_que_nao_existe(self):
        with self.assertRaises(SemConsulta):
            icontainer.coletar(ORGAO, 1, api=self._api(HttpFalso(FOLHAS, orgao_existe=False)))


if __name__ == "__main__":
    unittest.main()
