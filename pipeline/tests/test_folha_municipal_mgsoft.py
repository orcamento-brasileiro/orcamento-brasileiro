"""Testes do robô da RS Developer (salários e subsídios), sem rede: a lista da DataTables, o detalhe e os casos sem
consulta. Nomes inventados; o CPF é sempre mascarado.

    uv run -q python -m unittest tests.test_folha_municipal_mgsoft
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import mgsoft

LINK = "https://fazenda.cidadeteste.mgsoft.srv.br/transparencia/salarios-subsidios"
ORGAO = {"ibge": "2700000", "uf": "AL", "municipio": "Cidade Teste", "orgao": "prefeitura",
         "empresa": mgsoft.EMPRESAS[0], "link": LINK, "site": ""}


def pagina(cargos=(("0071", "PREFEITO                       "), ("0065", "VICE - PREFEITO          "),
                   ("0100", "SECRETARIO DO PREFEITO"), ("0200", "PROFESSOR"))):
    ops = "".join(f'<option value="{v}">{r}</option>' for v, r in cargos)
    return ('<meta name="csrf-token" content="TOKEN123">'
            f'<select class="form-control" name="cargo" id="cargo"><option value="">Todos</option>{ops}</select>'
            '<select class="form-control" name="ano"><option value="2025">2025</option>'
            '<option value="2026">2026</option></select>')


def linha(nome, cargo, liquido, ano, mes, codigo, parcela="000"):
    return {"cpf": "***.111.222-**", "matricula": "00000001", "nome": nome, "valor_liquido": f"R$ {liquido}",
            "ano": str(ano), "mes": f"{mes:02d}", "parcela": parcela, "cargo": cargo,
            "competencia": f"{mes:02d}/{ano}/{parcela}",
            "detalhar": f'<a href="javascript:void(0)" onclick="detalhar(\'{codigo}\')">Saiba Mais</a>'}


class Sessao:
    """Responde como o portal: a página, a lista por cargo e mês, o detalhe por código."""

    def __init__(self, folha, detalhes, status_pagina=200, corpo_pagina=None):
        self.folha, self.detalhes, self.pedidos = folha, detalhes, []
        self.status_pagina, self.corpo_pagina = status_pagina, corpo_pagina

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form, cabecalhos or {}))
        p = urlsplit(url)
        if p.query:
            q = {k: v[0] for k, v in parse_qs(p.query, keep_blank_values=True).items()}
            dados = self.folha.get((q["cargo"], int(q["ano"]), int(q["mes"])), [])
            return 200, "application/json", json.dumps({"draw": 1, "data": dados}).encode()
        if form is not None:
            assert cabecalhos["X-CSRF-TOKEN"] == "TOKEN123"
            return 200, "application/json", json.dumps([self.detalhes[p.path.rsplit("/", 1)[1]]]).encode()
        return self.status_pagina, "text/html", (self.corpo_pagina or pagina()).encode()


class TesteMgsoft(unittest.TestCase):
    def test_coletar(self):
        folha = {("0071", 2026, 11): [linha("FULANO DE TAL", "PREFEITO      ", "9.000,00", 2026, 11, "aaa111")],
                 ("0065", 2026, 11): [linha("BELTRANO SILVA", "VICE - PREFEITO   ", "7.000,00", 2026, 11, "bbb222"),
                                      linha("BELTRANO SILVA", "VICE - PREFEITO", "1.000,00", 2026, 11, "ccc333",
                                            parcela="001")],
                 ("0071", 2026, 10): [linha("FULANO DE TAL", "PREFEITO", "9.000,00", 2026, 10, "ddd444")]}
        detalhes = {"aaa111": {"cpf": "111.222", "valor_bruto": "20.000,00", "valor_liquido": "9.000,00",
                               "situacao": "ADMITIDO"},
                    "bbb222": {"valor_bruto": "10.000,00", "situacao": "ADMITIDO"},
                    "ddd444": {"valor_bruto": "20.000,00", "situacao": "ADMITIDO"}}
        s = Sessao(folha, detalhes)
        linhas, resumo = mgsoft.coletar(ORGAO, 2, mgsoft.Portal(LINK, s), hoje=date(2026, 12, 7))
        self.assertEqual([(x.mandato, x.nome, x.competencia, x.bruto, x.liquido, x.situacao) for x in linhas], [
            ("prefeito", "FULANO DE TAL", "2026-11", 20000.0, 9000.0, "ADMITIDO"),
            ("vice-prefeito", "BELTRANO SILVA", "2026-11", 10000.0, 7000.0, "ADMITIDO"),
            ("prefeito", "FULANO DE TAL", "2026-10", 20000.0, 9000.0, "ADMITIDO")])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE - PREFEITO")
        self.assertTrue(all(x.fonte == LINK for x in linhas))
        # nenhum pedido pelo cargo do secretário nem do professor
        cargos = {parse_qs(urlsplit(u).query)["cargo"][0] for u, f, _ in s.pedidos if urlsplit(u).query}
        self.assertEqual(cargos, {"0071", "0065"})
        self.assertNotIn("111.222", repr(linhas))

    def test_qualquer_endereco_com_o_caminho(self):
        p = mgsoft.Portal("https://fazenda.outracidade.net.br/transparencia/salarios-subsidios?x=1", Sessao({}, {}))
        self.assertEqual(p.url, "https://fazenda.outracidade.net.br/transparencia/salarios-subsidios")
        with self.assertRaises(SemConsulta):
            mgsoft.Portal("https://app.cidade.mgsoft.srv.br/outra-coisa", Sessao({}, {}))

    def test_sem_prefeito_na_lista_de_cargos(self):
        s = Sessao({}, {}, corpo_pagina=pagina(cargos=(("0300", "GUARDA MUNICIPAL"),)))
        with self.assertRaises(SemConsulta) as e:
            mgsoft.coletar(ORGAO, 12, mgsoft.Portal(LINK, s), hoje=date(2026, 12, 7))
        self.assertIn("agentes políticos", str(e.exception))

    def test_mod_security(self):
        s = Sessao({}, {}, status_pagina=406, corpo_pagina="<h1>Not Acceptable!</h1> Mod_Security")
        with self.assertRaises(SemConsulta):
            mgsoft.coletar(ORGAO, 12, mgsoft.Portal(LINK, s), hoje=date(2026, 12, 7))

    def test_nada_publicado(self):
        with self.assertRaises(SemConsulta):
            mgsoft.coletar(ORGAO, 12, mgsoft.Portal(LINK, Sessao({}, {})), hoje=date(2026, 12, 7))


if __name__ == "__main__":
    unittest.main()
