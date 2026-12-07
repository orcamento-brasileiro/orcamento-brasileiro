"""Robô dos portais Laravel com /transparencia/pessoal/folha-pagamento (Maranhão), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import laravelpessoal as lp

HOJE = date(2026, 12, 6)
CAMARA = {"uf": "MA", "municipio": "Zé Doca", "orgao": "camara", "ibge": "2114007",
          "link": "https://cmzedoca.ma.gov.br/transparencia/pessoal/folha-pagamento?f=relacao-de-servidores"}
PREFEITURA = {**CAMARA, "orgao": "prefeitura", "link": "https://tutoia.ma.gov.br/transparencia/pessoal/folha-pagamento"}

CAB_VALORES = ("<th> NOME </th><th> CPF </th><th> CARGO </th><th> LOTAÇÃO </th><th> PROVENTOS </th>"
               "<th> LÍQUIDO . </th>")
CAB_SEM_VALOR = "<th> NOME </th><th> CPF </th><th> CARGO </th><th> LOTAÇÃO </th><th></th>"


def pagina(ano, mes, regs, ultima=1, cab=CAB_VALORES):
    tipos = ('<select name="tipo"><option value="43">Folha mensal</option><option value="44">Folha Complementar'
             '</option><option value="45">13º Salário</option></select>')
    anos = "".join(f'<option {"selected=\"selected\"" if a == ano else ""} value="{a}">{a}</option>'
                   for a in (2025, 2026))
    meses = "".join(f'<option {"selected=\"selected\"" if m == mes else ""}\n value="{m}">M</option>'
                    for m in range(1, 13))
    corpo = "".join(f"<tr><td> {n} </td><td>***123456**</td><td>{c}</td><td>GABINETE</td><td>{b}</td><td>{l}</td></tr>"
                    for n, c, b, l in regs)
    nav = "".join(f'<a href="https://x/transparencia/pessoal/folha-pagamento?tipo=43&amp;page={n}">{n}</a>'
                  for n in range(2, ultima + 1))
    return (f'<form method="get">{tipos}<select name="ano" id="ano">{anos}</select>'
            f'<select name="mes" id="mes">{meses}</select><input name="nome"></form>'
            f'<table id="anexos_list"><thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table>{nav}')


class SessaoFalsa:
    """`folhas[(ano, mes)]` = {nome buscado ("" = todos): {página: [linhas]}}."""

    def __init__(self, folhas, cab=CAB_VALORES):
        self.folhas, self.cab, self.urls = folhas, cab, []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        if "mes" not in q:
            return pagina(2026, 11, [], cab=self.cab)
        ano, mes, page = int(q["ano"]), int(q["mes"]), int(q.get("page", 1))
        assert q["tipo"] == "43"
        por_nome = self.folhas.get((ano, mes), {})
        paginas = por_nome.get(q["nome"], {})
        return pagina(ano, mes, paginas.get(page, []), max(paginas or [1]), cab=self.cab)


class TestLaravelPessoal(unittest.TestCase):
    def test_partes(self):
        p = pagina(2026, 10, [("ANA", "VEREADOR(A)", "9.900,00", "R$ 0,00")], 3)
        self.assertEqual(lp.tipo_mensal(p), "43")
        self.assertEqual((lp.selecionado(p, "ano"), lp.selecionado(p, "mes")), ("2026", "10"))
        self.assertEqual(lp.ultima_pagina(p), 3)
        regs = lp.ler(p)
        self.assertEqual(regs, [{"NOME": "ANA", "CARGO": "VEREADOR(A)", "LOTACAO": "GABINETE", "PROVENTOS": "9.900,00",
                                 "LIQUIDO .": "R$ 0,00"}])
        self.assertEqual(lp.registro(regs[0]), {"nome": "ANA", "cargo": "VEREADOR(A)", "bruto": "9.900,00",
                                                "liquido": None})   # 0,00 = não informado
        self.assertTrue(lp.tem_valores(p))
        self.assertFalse(lp.tem_valores(pagina(2026, 10, [], cab=CAB_SEM_VALOR)))

    def test_camara_le_todas_as_paginas(self):
        s = SessaoFalsa({(2026, 11): {"": {1: [("ANA", "VEREADOR(A)", "9.900,00", "3.302,23"),
                                              ("JOSE", "ASSESSOR", "1.518,00", "1.400,00")],
                                          2: [("BIA", "PRESIDENTE DA CÂMARA", "12.000,00", "8.000,00")]}}})
        linhas, resumo = lp.coletar(CAMARA, 12, s, hoje=HOJE)
        self.assertEqual(s.urls[0], "https://cmzedoca.ma.gov.br/transparencia/pessoal/folha-pagamento")
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "ANA", 9900.0, 3302.23),
                          ("2026-11", "vereador", "BIA", 12000.0, 8000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 1))

    def test_prefeitura_grande_busca_pelo_nome(self):
        todos = {n: [("FULANO", "PROFESSOR", "1,00", "1,00")] for n in range(1, 101)}
        s = SessaoFalsa({(2026, 10): {"": todos,
                                      "JOAO SILVA": {1: [("JOAO SILVA SOUZA", "PREFEITO", "24.000,00", "17.592,38"),
                                                         ("JOAO SILVA LIMA", "VIGIA", "1.518,00", "1.400,00")]},
                                      "PEDRO SA": {1: [("PEDRO SA", "VICE-PREFEITO", "18.000,00", "13.242,38")]}}})
        with mock.patch.object(lp, "eleitos_2024", return_value=[("PREFEITO", "JOÃO SILVA SOUZA"),
                                                                  ("VICE-PREFEITO", "PEDRO SÁ"),
                                                                  ("VEREADOR", "OUTRO NOME")]):
            linhas, _ = lp.coletar(PREFEITURA, 1, s, hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome, x.bruto) for x in linhas],
                         [("prefeito", "JOAO SILVA SOUZA", 24000.0), ("vice-prefeito", "PEDRO SA", 18000.0)])
        self.assertFalse(any("page=50" in u for u in s.urls))   # não leu o mês inteiro

    def test_sem_valores(self):
        with self.assertRaises(SemConsulta):
            lp.coletar(CAMARA, 12, SessaoFalsa({}, cab=CAB_SEM_VALOR), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
