"""Testes do robô das planilhas mensais (CSV por mês em endereço próprio), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_planilhamensal
"""

from __future__ import annotations

import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import planilhamensal as pm

HOJE = date.today()
ITAPEVA = {"ibge": "3522406", "uf": "SP", "municipio": "Itapeva", "orgao": "camara", "empresa": "planilha-mensal",
           "link": "https://www.camaraitapeva.sp.gov.br/site/transparencia/rh/remuneracao?nome=&mes=4&ano=2023"}
SSVA = {"ibge": "3164431", "uf": "MG", "municipio": "São Sebastião da Vargem Alegre", "orgao": "prefeitura",
        "empresa": "planilha-mensal", "link": "https://saosebastiaodavargemalegre.mg.gov.br/pessoal/folha-salarial"}
CSV_ITAPEVA = ('﻿Referência;Matrícula;Nome;Cargo;"Vencimentos (R$)";"Descontos (R$)";"Líquido (R$)"\n'
               '10/2026;5345;"AUREA A. ROSA";VEREADOR;9.900,00;2.530,12;7.369,88\n'
               '10/2026;5389;"CARLOS A. F. M. SOUZA";"ASSESSOR PARLAMENTAR 2";5.148,48;551,90;4.596,58\n')
CSV_SSVA = ('﻿Competência;Servidor;Cargo;"Tipo de pagamento";Situação;"Remuneração bruta";"Remuneração líquida"\n'
            '2026-09-01;"Arcedino";"Prefeito Municipal";Mensal;Ativo;14596,40;10774,77\n'
            '2026-09-01;"Arcedino";"Prefeito Municipal";"13º salário";Ativo;7298,20;6000,00\n'
            '2026-09-01;"Flavia";Vice-prefeito;Mensal;Ativo;7298,20;5714,24\n')
CSV_OURI = ('"Matrícula","Nome","CPF","Cargo","Lotação","Vínculo","Bruto","Descontos","Líquido"\n'
            '"000181","AUDERISA","038.XXX.XXX-16","VEREADOR(A)","PLENARIO","ELETIVO","10.400,00","6.301,74","4.098,26"\n')
CSV_GOI = ('\ufeffMatricula;Nome;Cargo/Funcao;Referencia;"Tipo de Folha";Proventos;Descontos\n'
           '1045;"HIAGO";"VEREADOR / PRESIDENTE DA CAMARA";10/2026;Normal;14761.05;3386.18\n'
           '1045;"HIAGO";"VEREADOR / PRESIDENTE DA CAMARA";10/2026;Ferias;4920.35;0.00\n')
HTML_PRAD = ("<html><table><thead><tr><th>Nome</th><th>Cargo</th><th>Lota&ccedil;&atilde;o</th><th>Admiss&atilde;o</th>"
             "<th>V&iacute;nculo</th><th>Remunera&ccedil;&atilde;o</th><th>Descontos</th><th>L&iacute;quido</th>"
             "<th>Situa&ccedil;&atilde;o</th></tr></thead><tbody><tr><td>MATHEUS</td><td>PRESIDENTE DA CAMARA</td>"
             "<td>LEGISLATIVO</td><td>01/01/2025</td><td>Fun&ccedil;&atilde;o de Confian&ccedil;a</td><td>R$ 5.900,00</td>"
             "<td>R$ 871,37</td><td>R$ 5.028,63</td><td>Ativo</td></tr></tbody></table></html>")


class SessaoFalsa:
    def __init__(self, folhas, recusas=0):
        self.folhas, self.urls, self.recusas = folhas, [], recusas

    def pedir(self, url, **kw):
        self.urls.append(url)
        if self.recusas:
            self.recusas -= 1
            return 403, "text/html", b"Forbidden"
        q = parse_qs(urlsplit(url).query)
        corpo = self.folhas.get((int(q["ano"][0]), int(q["mes"][0])), CSV_ITAPEVA.split("\n")[0] + "\n")
        return 200, "text/csv", corpo.encode()


class TestPlanilhaMensal(unittest.TestCase):
    def test_modelo_pelo_host(self):
        self.assertIn("/lista/csv?", pm.modelo(ITAPEVA["link"]))
        self.assertIn("mes={mes:02d}", pm.modelo("https://www.saosebastiaodavargemalegre.mg.gov.br/"))
        with self.assertRaises(SemConsulta):
            pm.modelo("https://outra.camara.sp.gov.br/folha")

    def test_ler_colunas_pelo_nome(self):
        regs = pm.ler(CSV_ITAPEVA.encode())
        self.assertEqual(regs[0], {"nome": "AUREA A. ROSA", "cargo": "VEREADOR", "bruto": "9.900,00",
                                   "liquido": "7.369,88", "situacao": ""})
        self.assertEqual(pm.ler(CSV_ITAPEVA.split("\n")[0].encode()), [])   # só o cabeçalho: mês sem folha

    def test_so_o_pagamento_mensal(self):
        regs = pm.ler(CSV_SSVA.encode())
        self.assertEqual([(r["nome"], r["bruto"]) for r in regs], [("Arcedino", "14596,40"), ("Flavia", "7298,20")])

    def test_cpf_nao_sai(self):
        r = pm.ler(CSV_OURI.encode())[0]
        self.assertNotIn("038", " ".join(str(v) for v in r.values()))
        self.assertEqual((r["cargo"], r["situacao"]), ("VEREADOR(A)", "ELETIVO"))

    def test_liquido_pelos_descontos(self):
        self.assertIn("export_format=csv", pm.modelo("https://acessoainformacao.camaragoianesia.go.gov.br/folha-de-pagamento-pd/"))
        self.assertEqual(pm.ler(CSV_GOI.encode()), [{"nome": "HIAGO", "cargo": "VEREADOR / PRESIDENTE DA CAMARA",
                                                     "bruto": "14761.05", "liquido": 11374.87, "situacao": ""}])

    def test_tabela_html(self):
        self.assertEqual(pm.ler(HTML_PRAD.encode()), [{"nome": "MATHEUS", "cargo": "PRESIDENTE DA CAMARA",
                                                       "bruto": "R$ 5.900,00", "liquido": "R$ 5.028,63",
                                                       "situacao": "Função de Confiança"}])
        self.assertEqual(pm.ler(b"<html><p>sem folha</p></html>"), [])

    def test_sem_nome(self):
        with self.assertRaises(SemConsulta):
            pm.ler("Cargo;Bruto\nVEREADOR;100,00\n".encode())

    def test_coletar(self):
        s = SessaoFalsa({(HOJE.year, HOJE.month): CSV_ITAPEVA})
        linhas, resumo = pm.coletar(ITAPEVA, 1, s)
        self.assertEqual([(x.nome, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("AUREA A. ROSA", "vereador", 9900.0, 7369.88)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")
        self.assertIn(f"mes={HOJE.month}&ano={HOJE.year}", s.urls[0])

    def test_recusa_passageira(self):
        esperas = []
        pm.espera, antes = esperas.append, pm.espera
        try:
            s = SessaoFalsa({(HOJE.year, HOJE.month): CSV_ITAPEVA}, recusas=1)
            linhas, _ = pm.coletar(ITAPEVA, 1, s)
        finally:
            pm.espera = antes
        self.assertEqual(len(linhas), 1)
        self.assertEqual(esperas, [pm.ESPERA])


if __name__ == "__main__":
    unittest.main()
