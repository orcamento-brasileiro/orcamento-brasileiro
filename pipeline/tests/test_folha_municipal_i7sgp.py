"""Testes do robô do i7SGP, sem rede: uma API falsa que responde como a de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_i7sgp
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import i7sgp

ORIGEM = "https://tcloud-colnizamt.i7sgp.app.br"


def _linha(i, nome, cargo, vinculo, prov, desc, mes=11):
    return {"EMPRESA": "1", "REFERENCIA": 400 + mes, "REFERENCIA_NOME": f"Folha Mensal - M{mes}", "ID": i,
            "CONTRATO": 1, "NOME": nome + "   ", "CARGO": cargo, "VINCULO": vinculo, "PROVENTOS": prov,
            "DESCONTOS": desc, "CPF": "0", "CPFFORMATADO": "123.XXX.XXX-45", "DATAADMISSAO": "2025-01-01"}


class HttpFalso:
    """Guarda os pedidos e responde a /api/entidade e /api/firebird/.../servidores (com filtro de cargo e páginas)."""

    def __init__(self, folhas, entidade=None):
        self.folhas = folhas          # {(ano, mes): [linhas]}
        self.entidade = entidade if entidade is not None else {"slug": "x", "nome": "Câmara", "empresaSip": 1}
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        if u.path.startswith("/api/entidade/"):
            return 200, json.dumps(self.entidade).encode()
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        assert u.path.endswith("/pessoal/servidores"), url
        assert q["empresa"] == "1" and q["referencia"] == "Folha Mensal", q
        linhas = self.folhas.get((int(q["exercicio"]), int(q["mes"])), [])
        filtrado = "cargo" in q
        if filtrado:
            linhas = [r for r in linhas if q["cargo"].upper() in r["CARGO"].upper()]
        lim, pag = int(q["limit"]), int(q["page"])
        total = -(-len(linhas) // lim)
        # como a API: com filtro, TOTAL_PAGINAS vem 0
        return 200, json.dumps({"DADOS": linhas[(pag - 1) * lim: pag * lim],
                                "TOTAL_PAGINAS": 0 if filtrado else total}).encode()


CAMARA = {
    (2026, 11): [_linha(1, "ANA", "VEREADOR", "VEREADORES", 10876.4, 6364.65),
                 _linha(2, "BIA", "PRESIDENTE", "VEREADORES", 15000.0, 5000.0),
                 _linha(3, "CAIO", "VEREADOR", "FUNCIONÁRIOS - EFETIVOS", 10876.4, 6195.629999999999),
                 _linha(4, "DUDA", "VEREADOR 1º  SECRETARIO", "CORPO LEGISLATIVO", 10000.0, 1000.0),
                 _linha(5, "EDU", "ASSESSOR DA PRESIDENCIA", "COMISSIONADOS", 5000.0, 500.0),
                 _linha(6, "FLA", "CONTADOR", "FUNCIONÁRIOS - EFETIVOS", 18138.55, 5338.16)],
    (2026, 10): [_linha(1, "ANA", "VEREADOR", "VEREADORES", 10000.0, 1000.0, mes=10)],
    (2026, 8): [_linha(1, "ANA", "VEREADOR", "VEREADORES", 9000.0, 1000.0, mes=8)],
}
PREFEITURA = {
    (2026, 11): [_linha(1, "EVA", "PREFEITO - MUNICIPAL", "ELETIVO", 20000.0, 5000.0),
                 _linha(2, "FABIO", "VICE PREFEITO", "ELETIVO", 10000.0, 2000.0),
                 _linha(3, "GIL", "CHEFE DE GABINETE DO PREFEITO", "COMISSIONADO", 8000.0, 1000.0),
                 _linha(4, "HUGO", "CONSELHEIRO TUTELAR", "ELETIVO", 3000.0, 300.0)]
    + [_linha(10 + i, f"SERV{i:03d}", "PROFESSOR", "EFETIVO", 4000.0, 400.0) for i in range(250)],
}

ORGAO_CAMARA = {"ibge": "5103254", "uf": "MT", "municipio": "Colniza", "orgao": "camara", "empresa": "outra:i7sgp.app.br",
                "link": ORIGEM + "/dashboard/camara-colniza-mt/servidores"}
ORGAO_PREF = ORGAO_CAMARA | {"orgao": "prefeitura", "link": ORIGEM + "/dashboard/prefeitura-colniza-mt/servidores"}


def _coletar(orgao, folhas, meses=12, **kw):
    h = HttpFalso(folhas, **kw)
    portal = i7sgp.Portal(*i7sgp.ler_link(orgao["link"]), http=h)
    return i7sgp.coletar(orgao, meses, portal=portal, hoje=date(2026, 12, 5)), h


class TestLink(unittest.TestCase):
    def test_link(self):
        self.assertEqual(i7sgp.ler_link(ORGAO_CAMARA["link"]), (ORIGEM, "camara-colniza-mt"))
        self.assertEqual(i7sgp.ler_link("https://TCLOUD-X.i7sgp.app.br/dashboard/prefeitura-x-mt"),
                         ("https://tcloud-x.i7sgp.app.br", "prefeitura-x-mt"))

    def test_link_ruim(self):
        with self.assertRaises(SemConsulta):
            i7sgp.ler_link("https://outro.com.br/dashboard/x/servidores")
        with self.assertRaises(SemConsulta):
            i7sgp.ler_link(ORIGEM + "/")


class TestColetar(unittest.TestCase):
    def test_camara(self):
        (linhas, resumo), _ = _coletar(ORGAO_CAMARA, CAMARA)
        nov = {l.nome: l for l in linhas if l.competencia == "2026-11"}
        self.assertEqual(set(nov), {"ANA", "BIA", "CAIO", "DUDA"})
        self.assertTrue(all(l.mandato == "vereador" for l in linhas))
        self.assertEqual((nov["ANA"].bruto, nov["ANA"].liquido), (10876.4, 4511.75))
        self.assertEqual(nov["CAIO"].liquido, 4680.77)
        self.assertEqual(nov["BIA"].situacao, "VEREADORES")
        out = sorted((l.competencia, l.nome, l.bruto) for l in linhas if l.competencia != "2026-11")
        self.assertEqual(out, [("2026-08", "ANA", 9000.0), ("2026-10", "ANA", 10000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR; VEREADOR 1º SECRETARIO")
        self.assertEqual(resumo["consulta"], ORGAO_CAMARA["link"])

    def test_prefeitura_so_mandato(self):
        (linhas, _), h = _coletar(ORGAO_PREF, PREFEITURA, meses=1)
        self.assertEqual(sorted((l.mandato, l.nome, l.bruto, l.liquido) for l in linhas),
                         [("prefeito", "EVA", 20000.0, 15000.0), ("vice-prefeito", "FABIO", 10000.0, 8000.0)])
        # na prefeitura, a folha inteira não é pedida: só uma linha para saber se o mês saiu, e o resto por cargo
        sem_cargo = [u for u in h.pedidos if "servidores" in u and "cargo=" not in u]
        self.assertTrue(all("limit=1&" in u for u in sem_cargo))

    def test_paginacao_sem_total(self):
        folha = {(2026, 11): [_linha(i, f"PREF{i}", "PREFEITO", "ELETIVO", 1000.0 + i, 0.0) for i in range(5)]}
        p = i7sgp.Portal(ORIGEM, "prefeitura-colniza-mt", http=HttpFalso(folha))
        self.assertEqual(len(p.folha(2026, 11, cargo="PREFEIT", limite=2)), 5)

    def test_nada_sensivel(self):
        (linhas, _), _ = _coletar(ORGAO_CAMARA, CAMARA, meses=1)
        texto = json.dumps([asdict(l) for l in linhas])
        self.assertNotIn("XXX", texto)
        self.assertNotIn("2025-01-01", texto)

    def test_sem_folha(self):
        (linhas, resumo), h = _coletar(ORGAO_CAMARA, {})
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))
        self.assertLessEqual(len(h.pedidos), i7sgp.MESES_VAZIOS + 1)

    def test_sem_empresa_de_folha(self):
        with self.assertRaises(SemConsulta):
            i7sgp.Portal(ORIGEM, "x", http=HttpFalso({}, entidade={"slug": "x", "empresaSip": 0}))
        with self.assertRaises(SemConsulta):
            i7sgp.Portal(ORIGEM, "x", http=HttpFalso({}, entidade={}))


if __name__ == "__main__":
    unittest.main()
