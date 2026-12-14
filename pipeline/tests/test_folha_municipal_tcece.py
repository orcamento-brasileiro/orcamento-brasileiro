"""Robô da API de dados abertos do TCE-CE (SIM), sem rede, com linhas reais recortadas.

Os valores, cargos, CBOs e nomes dos eleitos são os de Iguatu (prefeitura, 10/2026) e de Maranguape (Câmara, 10/2026).
O código da pessoa (`cpf_agente`/`cpf_servidor`, que no TCE-CE já não é o CPF) foi trocado por códigos inventados;
quem não é eleito aparece com nome inventado."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tcece

HOJE = date(2026, 12, 14)
IGUATU = {"uf": "CE", "municipio": "Iguatu", "orgao": "prefeitura", "ibge": "2305506",
          "link": "https://api-dados-abertos.tce.ce.gov.br/sim/orgaos?codigo_municipio=074&exercicio_orcamento=202600"}
MARANGUAPE = {"uf": "CE", "municipio": "Maranguape", "orgao": "camara", "ibge": "2307700",
              "link": "https://api-dados-abertos.tce.ce.gov.br/sim/orgaos?codigo_municipio=100&exercicio_orcamento=202600"}

MUNICIPIOS = [{"codigo_municipio": "074", "nome_municipio": "IGUATU", "codigo_municipio_ibge": "2305506"},
              {"codigo_municipio": "100", "nome_municipio": "MARANGUAPE", "codigo_municipio_ibge": "2307700"}]
ORGAOS = {"074": [{"codigo_orgao": "01", "nome_orgao": "Camara Municipal de Iguatu", "codigo_tipo_unidade": "02"},
                  {"codigo_orgao": "03", "nome_orgao": "Secretaria do Gabinete", "codigo_tipo_unidade": "90"},
                  {"codigo_orgao": "05", "nome_orgao": "Secretaria da Fazenda Municipal",
                   "codigo_tipo_unidade": "90"}],
          "100": [{"codigo_orgao": "01", "nome_orgao": "CAMARA MUNICIPAL DE MARANGUAPE", "codigo_tipo_unidade": "02"},
                  {"codigo_orgao": "02", "nome_orgao": "GABINETE DO PREFEITO", "codigo_tipo_unidade": "01"}]}
ITENS = {"074": [(1002, "R", "O", "VENCIMENTO BASE-LEI 990/05"), (1005, "R", "O", "SUBSIDIO"),
                 (1900, "D", " ", "INSS"), (1910, "D", " ", "IRRF"), (1950, "R", "O", "13 SALARIO")],
         "100": [(2001, "R", "O", "VENCIMENTO"), (2016, "R", "O", "SUBSIDIO VEREADOR"),
                 (2030, "R", "O", "1/3 DE FERIAS"), (2040, "R", "E", "SALARIO FAMILIA"),
                 (2900, "D", " ", "INSS"), (2901, "D", " ", "IRRF")]}


def cad(org, cod, nome, cargo, cbo, vinc, ato, tipo="90", ingresso="E"):
    return {"codigo_orgao": org, "cpf_servidor": cod, "codigo_ingresso": ingresso, "codigo_vinculo": vinc,
            "numero_expediente_nomeacao": ato, "codigo_ocupacao_cbo": cbo, "tipo_cargo": tipo,
            "nm_tipo_cargo": cargo, "nome_servidor": nome, "codigo_programa_social": "00000000000"}


# Cadastro de janeiro (o ano todo) e de agosto (só quem mudou).
CADASTRO = {
    ("074", 202601): [
        cad("03", "P1", "CARLOS ROBERTO COSTA FILHO", "PREFEITO MUNICIPAL" + " " * 70, "111250", "L", "1/2025", "00"),
        cad("03", "P2", "ANTONIO FERREIRA DE SOUZA", "VICE-PREFEITO MUNICIPAL", "111255", "L", "2/2025", "01"),
        cad("03", "P3", "FULANO ASSESSOR", "ASSESSOR ESPECIAL DO GABINETE DO PREFEITO", "410105", "E", "9/2025"),
        # ex-prefeito afastado, cargo "RESPONSAVEL" com o CBO de prefeito: não é o prefeito
        cad("03", "P4", "EX PREFEITO", "RESPONSAVEL", "111250", "L", "3/2017", "56"),
        cad("05", "P5", "PENSIONISTA", "PENSIONISTA(PREFEITO)", "111250", "P", "4/2010"),
        # vereador de Iguatu: não entra na prefeitura
        cad("01", "P6", "DIEGO GOMES FELIPE", "VEREADOR PRESIDENTE", "111120", "L", "5/2025", "02"),
    ],
    ("100", 202601): [
        # Maranguape manda o cargo como "PADRÃO": vale o CBO, só no vínculo eletivo
        cad("01", "V1", "JOSE VALBER MENEZES DOS SANTOS", "PADRÃO", "111120", "L", "001/2025", "02"),
        cad("01", "V2", "EMILLY CAROLINE SANTIAGO MARTINS", "PADRÃO", "111120", "L", "002/2025"),
        cad("01", "V2", "EMILLY CAROLINE SANTIAGO MARTINS", "PADRÃO", "241040", "E", "050/2020"),
        cad("01", "V3", "SERVIDOR COM CBO DE VEREADOR", "PADRÃO", "111120", "E", "060/2020", ingresso="N"),
        cad("01", "S1", "SERVIDORA DA CAMARA", "PADRÃO", "241040", "E", "007/2026", ingresso="N"),
    ],
    ("100", 202608): [
        cad("01", "V4", "FRANCISCO CLECIO FEITOSA FREITAS", "VEREADOR", "111120", "L", "003/2026", "58"),
    ],
}


def it(org, comp, tf, cod, vinc, ato, item, valor, cls="O"):
    return {"codigo_orgao": org, "data_competencia_folha": comp, "tipo_folha": tf, "cpf_agente": cod,
            "codigo_vinculo": vinc, "numero_expediente_nomeacao": ato, "codigo_item": item, "valor_item": valor,
            "tipo_classificacao": cls}


FOLHA = {
    ("074", "03", 202610): [
        it("03", 202610, "AN", "P1", "L", "1/2025", 1005, 15900.0),
        it("03", 202610, "AN", "P1", "L", "1/2025", 1900, 988.07, " "),
        it("03", 202610, "AN", "P1", "L", "1/2025", 1910, 3139.91, " "),
        it("03", 202610, "AN", "P2", "L", "2/2025", 1005, 13500.0),
        it("03", 202610, "AN", "P2", "L", "2/2025", 1900, 988.07, " "),
        it("03", 202610, "AN", "P2", "L", "2/2025", 1910, 2427.77, " "),
        it("03", 202610, "AN", "P3", "E", "9/2025", 1002, 1370.1),
        it("03", 202610, "AN", "P4", "L", "3/2017", 1005, 15900.0),
    ],
    ("074", "03", 202609): [
        it("03", 202609, "AN", "P1", "L", "1/2025", 1005, 15900.0),
        it("03", 202609, "AD", "P1", "L", "1/2025", 1950, 7950.0),
        it("03", 202609, "AN", "P2", "L", "2/2025", 1005, 13500.0),
    ],
    ("074", "05", 202610): [it("05", 202610, "PN", "P5", "P", "4/2010", 1005, 9000.0)],
    ("100", "01", 202610): [
        it("01", 202610, "AN", "V1", "L", "001/2025", 2016, 13200.0),
        it("01", 202610, "AN", "V1", "L", "001/2025", 2900, 988.07, " "),
        # a vereadora também é servidora: o vencimento do outro vínculo não entra no subsídio
        it("01", 202610, "AN", "V2", "L", "002/2025", 2016, 13200.0),
        it("01", 202610, "AN", "V2", "L", "002/2025", 2030, 4400.0),
        it("01", 202610, "AN", "V2", "E", "050/2020", 2001, 3658.16),
        it("01", 202610, "AN", "V3", "E", "060/2020", 2001, 2500.0),
        # ato diferente do cadastro, mas um só vínculo eletivo da pessoa: junta pelo vínculo
        it("01", 202610, "AN", "V4", "L", "3/2026", 2016, 13200.0),
        it("01", 202610, "AN", "V4", "L", "3/2026", 2040, 65.0, "E"),
        it("01", 202610, "AC", "V1", "L", "001/2025", 2016, 1500.0),
        it("01", 202610, "AN", "S1", "E", "007/2026", 2001, 2072.29),
    ],
}
# Meses com folha no tribunal (o resto volta vazio).
PUBLICADOS = {("074", 202610): ["01", "03", "05"], ("074", 202609): ["03"], ("100", 202610): ["01", "02"]}


class HttpFalso:
    def __init__(self, pagina_extra=None):
        self.urls = []

    def chamar(self, url):
        self.urls.append(url)
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        recurso = u.path.rsplit("/", 1)[-1]
        mun = q.get("codigo_municipio")
        ref = int(q.get("data_referencia_doc", 0))
        if recurso == "municipios":
            el = MUNICIPIOS
        elif recurso == "orgaos":
            el = ORGAOS.get(mun, [])
        elif recurso == "itens_remuneratorios":
            el = [{"codigo_item": c, "tipo_item": t, "tipo_classificacao": k, "descricao_item": d}
                  for c, t, k, d in ITENS.get(mun, [])]
        elif recurso == "agentes_publicos_municipais":
            el = CADASTRO.get((mun, ref), [])
        elif recurso == "folhas_pagamentos":
            el = [{"codigo_orgao": o, "tipo_folha": "AN"} for o in PUBLICADOS.get((mun, ref), [])]
        elif recurso == "agentes_publicos_folha":
            el = FOLHA.get((mun, q["codigo_orgao"], ref), [])
        else:
            return 404, b"{}"
        inicio = int(q.get("$start_index", 0))
        return 200, json.dumps({"name": recurso, "elements": el[inicio:inicio + tcece.PAGINA]}).encode()


class TestTcece(unittest.TestCase):
    def setUp(self):
        tcece._cache.clear()

    def test_prefeitura_iguatu(self):
        http = HttpFalso()
        linhas, resumo = tcece.coletar(IGUATU, 12, hoje=HOJE, http=http)
        por = {(x.competencia, x.nome): x for x in linhas}
        self.assertEqual({n for _, n in por}, {"CARLOS ROBERTO COSTA FILHO", "ANTONIO FERREIRA DE SOUZA"})
        p = por[("2026-10", "CARLOS ROBERTO COSTA FILHO")]
        self.assertEqual((p.mandato, p.cargo, p.bruto, p.liquido), ("prefeito", "PREFEITO MUNICIPAL", 15900.0, 11772.02))
        self.assertEqual(p.situacao, "Eletivo")
        self.assertIn("codigo_orgao=03", p.fonte)
        self.assertIn("data_referencia_doc=202610", p.fonte)
        v = por[("2026-10", "ANTONIO FERREIRA DE SOUZA")]
        self.assertEqual((v.mandato, v.bruto, v.liquido), ("vice-prefeito", 13500.0, 10084.16))
        # 13º à parte: fora do bruto, sem líquido
        s = por[("2026-09", "CARLOS ROBERTO COSTA FILHO")]
        self.assertEqual((s.bruto, s.liquido), (15900.0, None))
        self.assertIn("13º R$ 7.950,00", s.situacao)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        # só a folha dos órgãos com eleitos é pedida (a Câmara e a Fazenda não)
        folhas = [u for u in http.urls if "agentes_publicos_folha" in u]
        self.assertTrue(folhas and all("codigo_orgao=03" in u for u in folhas))

    def test_camara_pelo_cbo_e_pelo_vinculo(self):
        linhas, resumo = tcece.coletar(MARANGUAPE, 12, hoje=HOJE, http=HttpFalso())
        por = {x.nome: x for x in linhas}
        self.assertEqual(set(por), {"JOSE VALBER MENEZES DOS SANTOS", "EMILLY CAROLINE SANTIAGO MARTINS",
                                    "FRANCISCO CLECIO FEITOSA FREITAS"})
        j = por["JOSE VALBER MENEZES DOS SANTOS"]
        self.assertEqual((j.cargo, j.mandato, j.bruto, j.liquido), ("VEREADOR", "vereador", 13200.0, None))
        self.assertIn("cargo pelo CBO", j.situacao)
        self.assertIn("folha complementar R$ 1.500,00", j.situacao)
        e = por["EMILLY CAROLINE SANTIAGO MARTINS"]
        self.assertEqual(e.bruto, 13200.0)   # sem o vencimento do vínculo de servidora
        self.assertIn("1/3 DE FERIAS R$ 4.400,00", e.situacao)
        f = por["FRANCISCO CLECIO FEITOSA FREITAS"]
        self.assertEqual((f.cargo, f.bruto, f.liquido), ("VEREADOR", 13200.0, None))   # salário-família: sem líquido
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_nao_guarda_o_codigo_da_pessoa(self):
        linhas, _ = tcece.coletar(MARANGUAPE, 12, hoje=HOJE, http=HttpFalso())
        texto = json.dumps([asdict(x) for x in linhas])
        for cod in ("V1", "V2", "V4", "00000000000"):
            self.assertNotIn(f'"{cod}"', texto)
        self.assertNotIn("cpf", texto.lower())
        self.assertFalse(any("cpf_servidor" in c or "codigo_programa_social" in c
                             for c in tcece.CAMPOS_CADASTRO + tcece.CAMPOS_FOLHA))

    def test_paginas(self):
        velho = tcece.PAGINA
        tcece.PAGINA = 2
        try:
            http = HttpFalso()
            linhas, _ = tcece.coletar(IGUATU, 1, hoje=HOJE, http=http)
        finally:
            tcece.PAGINA = velho
        self.assertTrue(any("%24start_index=2" in u for u in http.urls))
        self.assertEqual(len(linhas), 2)

    def test_municipio_fora_da_tabela(self):
        with self.assertRaises(SemConsulta):
            tcece.coletar({**IGUATU, "ibge": "2300000"}, 12, hoje=HOJE, http=HttpFalso())

    def test_sem_folha_publicada(self):
        with self.assertRaises(SemConsulta):
            tcece.coletar(IGUATU, 12, hoje=date(2030, 6, 1), http=HttpFalso())

    def test_tabela_de_itens_velha(self):
        # Farias Brito, 10/2026: a tabela diz que 1103 é desconto ("FARMACIA GENTIL"); a linha da folha diz provento
        tabela = {1103: ("D", "", "FARMACIA GENTIL"), 1504: ("D", "", "INSS"), 1508: ("D", "", "IRRF")}
        linhas = [it("02", 202610, "AN", "X", "L", "1", 1103, 22525.27),
                  it("02", 202610, "AN", "X", "L", "1", 1504, 988.07, " "),
                  it("02", 202610, "AN", "X", "L", "1", 1508, 5014.0, " ")]
        self.assertEqual(tcece.valores(linhas, tabela), (22525.27, 16523.2, ""))

    def test_classificar(self):
        self.assertEqual(tcece.classificar({"nm_tipo_cargo": "VICE - PREFEITO", "codigo_vinculo": "L"}),
                         ("vice-prefeito", "VICE - PREFEITO"))
        self.assertEqual(tcece.classificar({"nm_tipo_cargo": "PADRÃO", "codigo_vinculo": "L",
                                            "codigo_ocupacao_cbo": "111250"}), ("prefeito", "PREFEITO"))
        self.assertEqual(tcece.classificar({"nm_tipo_cargo": "SECRETARIO CHEFE DE GABINETE DO PREFEITO",
                                            "codigo_vinculo": "S", "codigo_ocupacao_cbo": "111415"}), (None, ""))


if __name__ == "__main__":
    unittest.main()
