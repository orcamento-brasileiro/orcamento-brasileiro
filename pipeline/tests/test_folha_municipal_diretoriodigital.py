"""Robô da Diretório Digital (Amazonas), sem rede: leiautes de folha em texto e um portal falso.

    uv run -q python -m unittest tests.test_folha_municipal_diretoriodigital
"""

from __future__ import annotations

import html
import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import diretoriodigital as dd

HOJE = date(2026, 12, 6)
PREF = {"uf": "AM", "municipio": "Exemplo", "orgao": "prefeitura", "ibge": "1300000",
        "link": dd.PORTAL + "/transparencia/pm-exemplo/recursos_humanos/folha_pagamento"}
CAM = {**PREF, "orgao": "camara", "link": dd.PORTAL + "/transparencia/cm-exemplo/recursos-humanos/folha_pagamento"}
ELEITOS_PREF = [("PREFEITO", "ANA MARIA SOUZA"), ("VICE-PREFEITO", "BRUNO LIMA COSTA")]
ELEITOS_CAM = [("VEREADOR", "CARLOS PEREIRA"), ("VEREADOR", "DORA NUNES SILVA")]


class Valores(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(dd.valores("123 ANA  PREFEITO  21.000,00  4.500,10  16.499,90"), [21000.0, 4500.1, 16499.9])
        self.assertEqual(dd.valores("R$ 12,490.00 R$ 5,605.12"), [12490.0, 5605.12])
        self.assertEqual(dd.valores("VEREADOR R$ 2 3.760,00"), [23760.0])     # o PDF quebrou o número
        self.assertEqual(dd.valores("01/01/2025 matricula 1.234"), [])


class CargoNaLinha(unittest.TestCase):
    def test_cargo_de_mandato(self):
        self.assertEqual(dd.cargo_na_linha("12 ANA MARIA SOUZA PREFEITO MUNICIPAL 20.000,00", {"prefeito", "vice-prefeito"})[1],
                         "prefeito")

    def test_nao_conta_cargo_de_gabinete(self):
        q = {"prefeito", "vice-prefeito"}
        self.assertIsNone(dd.cargo_na_linha("12 JOAO SILVA CHEFE DE GABINETE DO PREFEITO 5.000,00", q))
        self.assertIsNone(dd.cargo_na_linha("12 JOAO SILVA SECRETARIO DO PREFEITO 5.000,00", q))

    def test_camara_nao_leva_prefeito(self):
        self.assertIsNone(dd.cargo_na_linha("12 ANA MARIA SOUZA PREFEITO 20.000,00", {"vereador"}))


class LerTexto(unittest.TestCase):
    def test_bruto_descontos_liquido(self):
        texto = ("MATRICULA NOME CARGO BRUTO DESCONTOS LIQUIDO\n"
                 "0012 ANA MARIA SOUZA PREFEITO 21.000,00 4.500,10 16.499,90\n"
                 "0013 BRUNO LIMA COSTA 01/01/2025 VICE-PREFEITO 10.500,00 2.000,00 8.500,00\n"
                 "0014 JOAO SILVA CHEFE DE GABINETE DO PREFEITO 5.000,00 900,00 4.100,00\n")
        r = dd.ler_texto(texto, PREF, ELEITOS_PREF)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in r],
                         [("ANA MARIA SOUZA", "PREFEITO", 21000.0, 16499.9),
                          ("BRUNO LIMA COSTA", "VICE-PREFEITO", 10500.0, 8500.0)])

    def test_valor_unico_sob_cabecalho_de_liquido(self):
        texto = "MAT NOME CARGO VALOR LIQUIDO\n0007 CARLOS PEREIRA VEREADOR 7.900,00\n"
        r = dd.ler_texto(texto, CAM, ELEITOS_CAM)
        self.assertEqual([(x["nome"], x["bruto"], x["liquido"]) for x in r], [("CARLOS PEREIRA", None, 7900.0)])

    def test_valor_unico_e_o_bruto(self):
        texto = "MAT NOME CARGO REMUNERACAO BRUTA\n0007 CARLOS PEREIRA VEREADOR 9.000,00\n"
        r = dd.ler_texto(texto, CAM, ELEITOS_CAM)
        self.assertEqual([(x["bruto"], x["liquido"]) for x in r], [(9000.0, None)])

    def test_holerite_em_bloco(self):
        texto = ("0007 CARLOS PEREIRA VEREADOR\n"
                 "001 SUBSIDIO 9.000,00\n"
                 "Proventos Descontos Liquido\n"
                 "9.000,00 1.200,00 7.800,00\n"
                 "0008 DORA NUNES SILVA VEREADOR\n"
                 "Base Prev: 9.000,00 Total 9.000,00 1.100,00 7.900,00\n")
        r = dd.ler_texto(texto, CAM, ELEITOS_CAM)
        self.assertEqual([(x["nome"], x["bruto"], x["liquido"]) for x in r],
                         [("CARLOS PEREIRA", 9000.0, 7800.0), ("DORA NUNES SILVA", 9000.0, 7900.0)])

    def test_sem_cargo_na_linha_pelo_nome_do_eleito(self):
        texto = "DORA NUNES SILVA AGENTE POLITICO 9.000,00 7.900,00\n"
        r = dd.ler_texto(texto, CAM, ELEITOS_CAM)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"]) for x in r], [("DORA NUNES SILVA", "VEREADOR", 9000.0)])

    def test_coluna_quebrada_nao_vira_nome(self):
        # sem matrícula no começo, o pedaço de nome de uma coluna quebrada não vale
        texto = "MORAIS MARIANO PREFEITO 2.200,00 2.000,00\n"
        self.assertEqual(dd.ler_texto(texto, PREF, ELEITOS_PREF), [])

    def test_nome_quebrado_completa_com_o_eleito(self):
        texto = "0012 ANA MARIA 01/01/2025 PREFEITO 21.000,00 16.499,90\nSOUZA\n"
        r = dd.ler_texto(texto, PREF, ELEITOS_PREF)
        self.assertEqual([(x["nome"], x["cargo"]) for x in r], [("ANA MARIA SOUZA", "PREFEITO")])

    def test_zerado_fica_de_fora(self):
        texto = "0012 ANA MARIA SOUZA PREFEITO 0,00 0,00\n"
        self.assertEqual(dd.ler_texto(texto, PREF, ELEITOS_PREF), [])


def pub(ano, mes, descricao, texto_url):
    anexos = html.escape(json.dumps([{"label": "PDF", "url": texto_url + ".pdf"}, {"label": "Texto", "url": texto_url}]),
                         quote=True)
    return {"competence": str(ano), "number_month": "%02d" % mes, "description": descricao,
            "action": f"<a data-attachments='{anexos}'>ver</a>"}


class SessaoFalsa:
    PAGINA = """<script>var entity = '77'; var subcategory = '501';</script>
    <form><input type="hidden" name="_token" value="tk"></form>"""

    def __init__(self, pubs, arquivos):
        self.pubs, self.arquivos, self.urls = pubs, arquivos, []

    def texto(self, url, **kw):
        return self.PAGINA

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.urls.append(url)
        if url.endswith("/transparencia/editions"):
            assert form["_token"] == "tk" and form["entity_id"] == "77" and form["subcategory_id"] == "501"
            return 200, "application/json", json.dumps({"recordsTotal": len(self.pubs), "data": self.pubs}).encode()
        return 200, "text/plain", self.arquivos.get(url, "").encode()


class Coletar(unittest.TestCase):
    def setUp(self):
        self.eleitos = dd.eleitos_2024
        dd.eleitos_2024 = lambda uf, municipio: ELEITOS_PREF + ELEITOS_CAM

    def tearDown(self):
        dd.eleitos_2024 = self.eleitos

    def test_le_so_a_folha_mensal(self):
        linha = "0012 ANA MARIA SOUZA PREFEITO 21.000,00 4.500,10 16.499,90\n"
        pubs = [pub(2026, 11, "Folha de Pagamento - Novembro de 2026", "https://x/nov.txt"),
                pub(2026, 11, "Resumo da Folha - Novembro de 2026", "https://x/resumo.txt"),
                pub(2026, 10, "Folha de Pagamento - Outubro de 2026", "https://x/out.txt"),
                pub(2026, 10, "Folha de 13º Salário - 2026", "https://x/13.txt")]
        s = SessaoFalsa(pubs, {"https://x/nov.txt": linha, "https://x/out.txt": linha, "https://x/resumo.txt": linha,
                               "https://x/13.txt": linha})
        linhas, resumo = dd.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "ANA MARIA SOUZA", 21000.0, 16499.9),
                          ("2026-10", "prefeito", "ANA MARIA SOUZA", 21000.0, 16499.9)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertNotIn("https://x/resumo.txt", s.urls)
        self.assertNotIn("https://x/13.txt", s.urls)
        self.assertNotIn("https://x/nov.txt.pdf", s.urls)      # o TXT basta

    def test_folha_sem_eleito_conta_o_mes(self):
        # Uarini: a folha sai todo mês, mas sem prefeito nem vice; o mês conta como publicado, sem linha
        pubs = [pub(2026, 11, "Folha de Pagamento - Novembro de 2026", "https://x/nov.txt")]
        s = SessaoFalsa(pubs, {"https://x/nov.txt": "0099 JOAO SILVA PROFESSOR 3.000,00 2.700,00\n"})
        linhas, resumo = dd.coletar(PREF, 12, s, hoje=HOJE)
        self.assertEqual((linhas, resumo["ultimo_mes"], resumo["meses_publicados"]), ([], "2026-11", 1))

    def test_sem_folha_mensal(self):
        s = SessaoFalsa([pub(2026, 11, "Resumo Contábil da Folha - Novembro de 2026", "https://x/r.txt")], {})
        with self.assertRaisesRegex(SemConsulta, "não tem folha mensal"):
            dd.coletar(PREF, 12, s, hoje=HOJE)

    def test_link_fora_do_portal(self):
        with self.assertRaises(SemConsulta):
            dd.coletar({**PREF, "link": "https://exemplo.am.gov.br/folha-de-pagamento/"}, 12, SessaoFalsa([], {}))


if __name__ == "__main__":
    unittest.main()
