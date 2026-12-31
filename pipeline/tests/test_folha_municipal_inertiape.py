"""Testes dos robôs inertiape, publicopessoal e jsfpe (Câmaras e prefeitura de Pernambuco), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_inertiape
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal import comum
from orcamento_pipeline.folha_municipal.robos import inertiape, jsfpe, publicopessoal

HOJE = "orcamento_pipeline.folha_municipal.robos._mensal.date"


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        r = self.respostas.get((url, json.dumps(form, sort_keys=True)) if form else url)
        if r is None:
            return 200, "application/json", b"[]"
        return 200, "application/json", r.encode()

    def texto(self, url, form=None, **kw):
        return self.pedir(url, form)[2].decode()


class TestInertia(unittest.TestCase):
    def test_so_o_mes_pedido_e_folha_normal(self):
        base = "https://www.granito.pe.gov.br/transparencia/recursos-humanos/remuneracao/export/json"
        linha = {"Nome do Servidor": "GEORGE", "Cargo / Função": "PREFEITO", "Vínculo": "Eletivo",
                 "Competência": "Julho/2026", "Tipo de Folha": "Normal", "Vantagens": "R$ 22.082,87",
                 "Líquido": "R$ 16.254,60", "CPF": "000.***.***-00"}
        julho = {"registros": [linha, {**linha, "Tipo de Folha": "13º Salário"}]}
        s = SessaoFalsa({f"{base}?ano=2026&mes={m}&tipo_folha=0": json.dumps(julho) for m in range(7, 13)})
        orgao = {"ibge": "2606309", "uf": "PE", "municipio": "Granito", "orgao": "prefeitura",
                 "link": "https://www.granito.pe.gov.br/transparencia/recursos-humanos/remuneracao?utm_source=x"}
        with mock.patch(HOJE, **{"today.return_value": date(2026, 9, 6)}):
            linhas, resumo = inertiape.coletar(orgao, 1, s)
        self.assertEqual([(x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-07", "prefeito", 22082.87, 16254.6)])
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_verificacao_anti_robo(self):
        class Bloqueada(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                return 403, "text/html", b'<script>window.location.href ="/transparencia/recursos-humanos/remuneracao";</script>'
        orgao = {"ibge": "2603009", "uf": "PE", "municipio": "Cabrobó", "orgao": "camara",
                 "link": "https://cabrobo.pe.leg.br/transparencia/recursos-humanos/remuneracao"}
        comum.limpar_barreiras()
        with mock.patch(HOJE, **{"today.return_value": date(2026, 12, 21)}):
            with self.assertRaisesRegex(ConnectionError, "403 a robôs"):
                inertiape.coletar(orgao, 3, Bloqueada({}))
        self.assertEqual(comum.barreiras_vistas(), {"anti-robo"})


CARTAO = """<div class="card shadow mb-2"><div class="card-header"><h5 class="mb-0"> Servidor: ALEX MENDES</h5>
<span class="text-right">Mês Referência: AGOSTO / 2026 </div><div class="card-body"><p>Cargo:</p><p> VEREADOR (1C)</p>
<p>Vínculo:</p><p> ELETIVO</p><p>Vantagens: </p><p> R$ 17.821,80</p><p>Lotação: </p><p> CAMARA</p>
<p>Tipo de Folha: </p><p>Normal</p><p>Data de Admissão: </p><p> 01/01/2017 </p><p>Data de Exoneração: </p><p> - </p>
<p>Carga Horária Semanal: </p><p>30</p></div></div>"""
TABELA = """<table><tr><td>brasão</td></tr></table><table class="table"><tr><th>Servidor</th><th>Mês Referência</th>
<th>Cargo</th><th>Vínculo</th><th>Lotação</th><th>Tipo de Folha</th><th>Remuneração</th></tr>
<tr><td>AILTON</td><td>OUTUBRO / 2026</td><td>VEREADOR(A)</td><td>ELETIVO</td><td>CAMARA</td><td>Normal</td>
<td>R$ 6.600,00</td></tr></table>"""


class TestPublicoPessoal(unittest.TestCase):
    def test_cartoes(self):
        self.assertEqual(publicopessoal.ler_pagina(CARTAO),
                         [{"nome": "ALEX MENDES", "ref": "AGOSTO / 2026", "cargo": "VEREADOR (1C)",
                           "situacao": "ELETIVO", "bruto": "R$ 17.821,80", "folha": "Normal"}])

    def test_tabela_depois_do_cabecalho(self):
        r = publicopessoal.ler_pagina(TABELA)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"]) for x in r], [("AILTON", "VEREADOR(A)", "R$ 6.600,00")])
        self.assertEqual(publicopessoal.referencia(r[0]["ref"]), (2026, 10))


class TestJsf(unittest.TestCase):
    def test_eletivo_com_codigo_e_verba(self):
        dados = [{"nome": "A", "cargo": "6C", "vinculo": "Eletivo", "tipo": "Normal", "totalVantagens": 9901.0,
                  "totalDescontos": 3279.96},
                 {"nome": "B", "cargo": "VERBA DE REPESENTACAO", "vinculo": "Eletivo", "tipo": "Normal",
                  "totalVantagens": 4950.0, "totalDescontos": 0.0}]
        r = jsfpe.linhas_do_mes(dados, "camara")
        self.assertEqual([(x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("VEREADOR (6C)", 9901.0, 6621.04), ("VERBA DE REPESENTACAO", 4950.0, 4950.0)])

    def test_base(self):
        self.assertEqual(jsfpe.base("http://162.214.186.142:16444/transparencia/iati/camara/remuneracao.faces"),
                         "http://162.214.186.142:16444/transparencia/iati/camara/")


if __name__ == "__main__":
    unittest.main()
