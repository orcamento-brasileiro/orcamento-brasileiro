"""Testes dos robôs dos órgãos avulsos de Alagoas (servidoresdetalhe, servidoresphp, folhapornome, folhawptabelas,
folhaxpdf), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_kalanaavulsos
"""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import (folhapornome, folhawptabelas, folhaxpdf, servidoresdetalhe,
                                                      servidoresphp)

HOJE = "orcamento_pipeline.folha_municipal.robos._mensal.date"


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        chave = (url, tuple(sorted(form.items()))) if form else url
        return self.respostas.get(chave, "")


class TestServidoresDetalhe(unittest.TestCase):
    def test_lista_e_detalhe(self):
        lista = """<tr><td>00000154</td><td>ALINE</td><td>PROFESSOR</td><td>SEC EDUCACAO</td><td>40</td>
        <td>01/01/2001</td><td><a href="https://x/servidores/76?competencia=4_2026">Detalhes</a></td></tr>"""
        self.assertEqual(servidoresdetalhe.linhas_da_lista(lista), [{"id": "76", "nome": "ALINE", "cargo": "PROFESSOR"}])
        det = "<div>04/2026</div> Cargo PREFEITO Vínculo Eletivo Salário Bruto R$ 15.000,00 03/2026 Cargo X"
        self.assertEqual(servidoresdetalhe.bruto_do_mes(det, 2026, 4), "R$ 15.000,00")
        self.assertEqual(servidoresdetalhe.competencias('<select name="competencia"><option value="">Última</option>'
                                                        '<option value="4_2026">4/2026</option></select>'), {"4_2026"})


class TestServidoresPhp(unittest.TestCase):
    def test_mes_e_liquido_zerado(self):
        pagina = """<tr><th>Nome</th></tr>
        <tr><td>JOSE</td><td>VICE-PREFEITO</td><td>Abril/2026</td><td>R$ 11.401,50</td><td>R$ 4.323,02</td>
        <td>R$ 7.078,48</td><td>Ver</td></tr>
        <tr><td>RICARDO</td><td>PREFEITO</td><td>Abril/2026</td><td>R$ 22.803,00</td><td>R$ 2.678,92</td>
        <td>R$ 0,00</td><td>Ver</td></tr>
        <tr><td>RICARDO</td><td>PREFEITO</td><td>Março/2026</td><td>R$ 22.803,00</td><td>R$ 2.678,92</td>
        <td>R$ 20.124,08</td><td>Ver</td></tr>"""
        r = servidoresphp.linhas_da_lista(pagina, 2026, 4)
        self.assertEqual([(x["nome"], x["liquido"]) for x in r], [("JOSE", "R$ 7.078,48"), ("RICARDO", None)])


class TestFolhaPorNome(unittest.TestCase):
    def test_busca_pelo_nome_do_eleito(self):
        url = "https://roteiro.al.gov.br" + folhapornome.CAMINHO
        resp = """<tr><td>10/2026</td><td>2836</td><td>PAULO JOSE LEITE TEIXEIRA</td><td>***.***.***-**</td>
        <td>PREFEITO</td><td>ELETIVOS</td><td>R$ 26.000,00</td><td>R$ 26.000,00</td><td>R$ 6.905,48</td>
        <td>R$ 19.094,52</td></tr>
        <tr><td>10/2026</td><td>9</td><td>PAULO JOSE LEITE TEIXEIRA JUNIOR</td><td>x</td><td>PREFEITO</td><td>x</td>
        <td>1</td><td>1</td><td>0</td><td>1</td></tr>"""
        form = {"nome": "PAULO JOSE LEITE TEIXEIRA", "cpf": "", "mes": "", "ano": "2026", "pesq": "pesq"}
        s = SessaoFalsa({(url, tuple(sorted(form.items()))): resp})
        orgao = {"ibge": "2707800", "uf": "AL", "municipio": "Roteiro", "orgao": "prefeitura", "link": url}
        with mock.patch.object(folhapornome, "eleitos_2024", return_value=[("PREFEITO", "PAULO JOSÉ LEITE TEIXEIRA"),
                                                                           ("VEREADOR", "OUTRO")]), \
                mock.patch(HOJE, **{"today.return_value": date(2026, 11, 6)}):
            linhas, _ = folhapornome.coletar(orgao, 1, s)
        self.assertEqual([(x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", 26000.0, 19094.52)])


class TestFolhaWpTabelas(unittest.TestCase):
    def test_aba_por_mes_sem_13(self):
        tab = ("<table><tr><td>MATRICULA</td><td>SERVIDOR</td><td>CARGO</td><td>ORGAO</td><td>SALARIO BASE</td>"
               "<td>BRUTO</td><td>DESCONTOS</td><td>LIQUIDO</td></tr><tr><td>5457</td><td>FRANCIS</td>"
               "<td>PREFEITO</td><td>GABINETE</td><td>R$ 20.000,00</td><td>R$ 20.000,00</td><td>R$ 9.411,78</td>"
               "<td>R$ 10.588,22</td></tr></table>")
        pagina = (f"<h2>FOLHA DE PESSOAL 2026</h2><a>JANEIRO</a>{tab}<a>DEZEMBRO 13º</a>{tab}")
        r = folhawptabelas.tabelas_por_mes(pagina)
        self.assertEqual(list(r), [(2026, 1)])
        self.assertEqual(r[(2026, 1)][0]["liquido"], "R$ 10.588,22")


class TestFolhaxPdf(unittest.TestCase):
    def test_lotacoes_do_csv(self):
        texto = '﻿Lotação;Referência;Servidores;"Bruto (R$)"\n"CAMARA MUNICIPAL DE JUNDIA";"09 / 2026";14;1\n'
        self.assertEqual(folhaxpdf.lotacoes(texto), ["CAMARA MUNICIPAL DE JUNDIA"])
        self.assertEqual(folhaxpdf.lotacoes("Lotação;Referência\n"), [])

    def test_endereco(self):
        self.assertEqual(folhaxpdf.relatorios("https://www.jundia.al.leg.br/transparencia/portal/folhax"),
                         "https://www.jundia.al.leg.br/transparencia/portal/relatorios/")


if __name__ == "__main__":
    unittest.main()
