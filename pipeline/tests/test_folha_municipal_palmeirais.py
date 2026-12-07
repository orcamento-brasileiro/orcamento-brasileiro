"""Robô do site da Câmara de Palmeirais (PI), TanStack Start com server functions, sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_palmeirais
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import palmeirais as pal

HOJE = date(2026, 12, 7)
CAM = {"uf": "PI", "municipio": "Palmeirais", "orgao": "camara", "ibge": "2207504",
       "link": "https://palmeirais.pi.leg.br/transparencia/recursos-humanos/folha-pagamento"}
H_LISTA = "4a" * 32
H_DETALHE = "82" * 32
H_OUTRA = "ff" * 32

PAGINA = ('<html><head><link rel="modulepreload" href="/assets/index-AAA.js"/>'
          '<link rel="modulepreload" href="/assets/transparencia.recursos-humanos.folha-pagamento-XyZ1.js"/>'
          '<link rel="modulepreload" href="/assets/transparencia.functions-QwE2.js"/></head></html>')
MODULO = ('import{a2 as H,j as e}from"./index-AAA.js";import{j as se,i as oe}from"./transparencia.functions-QwE2.js";'
          'const u=P(oe);')
FUNCOES = ('import{a8 as e,a9 as a}from"./index-AAA.js";'
           f'const d=e({{method:"POST"}}).handler(a("{H_OUTRA}")),'
           f't=e({{method:"POST"}}).handler(a("{H_LISTA}")),f=e({{method:"POST"}}).handler(a("{H_DETALHE}"));'
           'export{d as a,t as i,f as j};')


def serializar(v, ids=None):
    """Resposta no formato seroval, como o servidor manda."""
    return pal.seroval(v, ids)


def linha(comp, tipo, cargo, nome, bruto, liq):
    return {"id": "x", "competencia": f"{comp}-01", "tipo_folha": tipo, "updated_at": "2026-10-22T12:00:00+00:00",
            "bruto": bruto, "descontos": bruto - liq, "inss": 1.0, "irrf": 1.0, "liquido": liq, "cargo": cargo,
            "lotacao": "Lotação 1", "servidor": {"matricula": "00001", "nome": nome}}


LINHAS = {
    2026: [linha("2026-09", "0", "VEREADOR PRESIDENTE", "ANA PRESIDENTA", 7000, 2827.92),
           linha("2026-09", "0", "VEREADOR", "BRUNO VEREADOR", 7000, 5463.74),
           linha("2026-09", "1", "VEREADOR", "BRUNO VEREADOR", 7000, 5463.74),       # 13º: fora
           linha("2026-09", "0", "CHEFE DE GABINETE", "CARLA CHEFE", 3000, 2700.0),
           linha("2026-08", None, "VEREADOR PRESIDENTE", "ANA PRESIDENTA", 7000, 2827.92),   # importação sem tipo
           linha("2026-08", "0", "VEREADOR PRESIDENTE", "ANA PRESIDENTA", 7000, 2827.92),
           linha("2026-07", None, "VEREADOR", "BRUNO VEREADOR", 7000, 5000.0),           # só sem tipo: vale
           linha("2026-03", "0", "VEREADOR", "BRUNO VEREADOR", 7000, 5000.0)],
    2025: [linha("2025-12", "0", "VEREADOR VICE-PRESIDENTE", "DORA VICE", 6000, 4000.0)],
}


class SessaoFalsa:
    def __init__(self, funcoes=FUNCOES, linhas=LINHAS):
        self.funcoes, self.linhas, self.chamadas = funcoes, linhas, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        if "/_serverFn/" in url:
            h = url.rsplit("/", 1)[1]
            assert cabecalhos["x-tsr-serverFn"] == "true"
            data = pal.de_seroval(json_corpo["t"])["data"]
            self.chamadas.append((h, data))
            if h == H_LISTA:
                rows = self.linhas.get(data["ano"], [])
                r = {"result": {"rows": rows, "total": len(rows), "error": None}, "error": None, "context": {}}
            elif h == H_DETALHE:
                r = {"result": {"row": None}, "error": None, "context": {}}
            else:
                return 500, "", b"nao deveria chamar"
            return 200, "application/json", json.dumps(serializar(r)).encode()
        if url.endswith("folha-pagamento-XyZ1.js"):
            return 200, "text/javascript", MODULO.encode()
        if url.endswith("functions-QwE2.js"):
            return 200, "text/javascript", self.funcoes.encode()
        return 200, "text/html", PAGINA.encode()


class TestSeroval(unittest.TestCase):
    def test_ida_e_volta(self):
        v = {"q": "VEREADOR", "ano": 2026, "mes": None, "lista": [1, "a"], "x": {"y": True}}
        self.assertEqual(pal.de_seroval(pal.seroval(v)), {**v, "mes": None})

    def test_referencia_e_escape(self):
        no = {"t": 9, "i": 0, "a": [{"t": 10, "i": 1, "p": {"k": ["s"], "v": [{"t": 1, "s": "a\\u003Cb\\\"c"}]}, "o": 0},
                                    {"t": 4, "i": 1}], "o": 0}
        self.assertEqual(pal.de_seroval(no), [{"s": 'a<b"c'}, {"s": 'a<b"c'}])


class TestPalmeirais(unittest.TestCase):
    def test_vereadores_da_folha_normal(self):
        s = SessaoFalsa()
        linhas, resumo = pal.coletar(CAM, 12, s, hoje=HOJE)
        got = [(x.competencia, x.cargo, x.nome, x.bruto, x.liquido) for x in linhas]
        self.assertEqual(got, [
            ("2026-09", "VEREADOR PRESIDENTE", "ANA PRESIDENTA", 7000.0, 2827.92),
            ("2026-09", "VEREADOR", "BRUNO VEREADOR", 7000.0, 5463.74),
            ("2026-08", "VEREADOR PRESIDENTE", "ANA PRESIDENTA", 7000.0, 2827.92),
            ("2026-07", "VEREADOR", "BRUNO VEREADOR", 7000.0, 5000.0),
            ("2026-03", "VEREADOR", "BRUNO VEREADOR", 7000.0, 5000.0),
            ("2025-12", "VEREADOR VICE-PRESIDENTE", "DORA VICE", 6000.0, 4000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-09", 5))
        self.assertTrue(linhas[-1].fonte.endswith("folha-pagamento?ano=2025"))
        # só as funções que o módulo da folha importa; a outra (d) nunca é chamada
        self.assertNotIn(H_OUTRA, {h for h, _ in s.chamadas})
        self.assertEqual({h for h, _ in s.chamadas}, {H_DETALHE, H_LISTA})

    def test_hash_descoberto_no_arquivo(self):
        self.assertEqual(pal.hashes(FUNCOES), {"a": H_OUTRA, "i": H_LISTA, "j": H_DETALHE})
        self.assertEqual(pal.importadas(MODULO), ("transparencia.functions-QwE2.js", ["j", "i"]))

    def test_site_mudou(self):
        with self.assertRaisesRegex(SemConsulta, "hash"):
            pal.coletar(CAM, 12, SessaoFalsa(funcoes="export{}"), hoje=HOJE)
        with self.assertRaisesRegex(SemConsulta, "módulo"):
            pal.modulo_da_folha("<html></html>")

    def test_sem_folha(self):
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha"):
            pal.coletar(CAM, 12, SessaoFalsa(linhas={}), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
