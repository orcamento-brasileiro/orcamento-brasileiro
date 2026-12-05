"""Robô da Agili, sem rede: um Http falso responde como a API do portal."""

from __future__ import annotations

import json
import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import agili
from orcamento_pipeline.folha_municipal.comum import SemConsulta

FILTROS = {"fields": [
    {"field": "Ano", "displayName": "Exercício", "value": "2026", "operatorDefault": 1, "type": 1},
    {"field": "Mes", "displayName": "Mês", "operatorDefault": 1, "type": 9},
    {"field": "DataAdmissao", "displayName": "Data de admissão", "value": "2026-06-07",
     "valueFinnaly": "2026-12-04", "operatorDefault": 5, "type": 3},
    {"field": "Cargo", "displayName": "Cargo", "operatorDefault": 12, "type": 2},
    {"field": "IdFormaIngressoFunc", "displayName": "Forma de ingresso", "operatorDefault": 1, "type": 9},
]}

# Folha da Câmara: setembro e outubro de 2026 publicados; novembro só com o 13º (a mensal ainda não saiu);
# dezembro sem nada.
FOLHA = [
    # o id é do vínculo: a linha do 13º tem o mesmo id da mensal, vem antes da mensal, e as duas são diferentes
    {"id": 1, "nomeRazaoSocial": "FULANO DE TAL", "cargoDescricao": "VEREADOR", "tipoCalculo": "13º Salário",
     "salarioBruto": 5000.0, "salarioLiquido": 4000.0},
    {"id": 1, "nomeRazaoSocial": "FULANO DE TAL ", "cargoDescricao": "VEREADOR ", "tipoCalculo": "Mensal",
     "salarioBruto": 10432.39, "salarioLiquido": 5112.53, "tipoSituacaoVincTrab": "Ativo", "cpf": "***.111.222-**"},
    {"id": 2, "nomeRazaoSocial": "BELTRANA", "cargoDescricao": "PRESIDENTE DA CAMARA", "tipoCalculo": "Mensal",
     "salarioBruto": 15000.0, "salarioLiquido": None, "tipoSituacaoVincTrab": "Ativo"},
    {"id": 4, "nomeRazaoSocial": "CICLANO", "cargoDescricao": "ASSESSOR DE VEREADOR", "tipoCalculo": "Mensal",
     "salarioBruto": 3000.0, "salarioLiquido": 2500.0},
    # na Câmara, o presidente às vezes vem só como "PRESIDENTE"; o que diz que é vereador é a forma de ingresso
    {"id": 6, "nomeRazaoSocial": "ROBERTO", "cargoDescricao": "PRESIDENTE", "tipoCalculo": "Mensal",
     "salarioBruto": 8700.0, "salarioLiquido": 7000.0, "idFormaIngressoFunc": -4},
    {"id": 7, "nomeRazaoSocial": "MARIA", "cargoDescricao": "1º SECRETARIO", "tipoCalculo": "Mensal",
     "salarioBruto": 8000.0, "salarioLiquido": 6500.0, "idFormaIngressoFunc": -4},
    {"id": 8, "nomeRazaoSocial": "ANA", "cargoDescricao": "PRESIDENTE DA COMISSAO DE LICITACAO", "tipoCalculo": "Mensal",
     "salarioBruto": 5000.0, "salarioLiquido": 4000.0, "idFormaIngressoFunc": -3},
    {"id": 5, "nomeRazaoSocial": "JOANA", "cargoDescricao": "AGENTE POLITICO (VEREADORA)", "tipoCalculo": "Mensal",
     "salarioBruto": 9000.0, "salarioLiquido": 7000.0},
]
PUBLICADOS = {(2026, 10), (2026, 9)}


class HttpFalso:
    """Responde como a API da Agili; guarda os pedidos para o teste conferir."""

    def __init__(self, ucs=("camjuara-mt",), seletor=(), mudou=None):
        self.ucs, self.seletor, self.mudou, self.pedidos = set(ucs), list(seletor), mudou or {}, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        uc = (cabecalhos or {}).get("uc", "")
        self.pedidos.append((url, uc, corpo))
        if url.endswith("/api/seletor/get"):
            return 200, json.dumps(self.seletor).encode()
        if uc in self.mudou:
            return 410, json.dumps({"type": 2, "data": [{"novaUrl": self.mudou[uc]}]}).encode()
        if uc not in self.ucs:
            return 404, b'{"status":404}'
        if "/api/filtro/get/" in url:
            return 200, json.dumps(FILTROS).encode()
        if "/obterdadosservidores/" in url:
            valores = {c["field"]: (c["value"], c["operatorValue"]) for c in corpo}
            ano, mes = valores["Ano"][0], valores["Mes"][0]
            cargo, op = valores["Cargo"]
            forma, _ = valores["IdFormaIngressoFunc"]
            linhas = FOLHA if (ano, mes) in PUBLICADOS else []
            if (ano, mes) == (2026, 11) and PUBLICADOS:
                linhas = [r for r in FOLHA if r["tipoCalculo"] != "Mensal"]
            if cargo:
                assert op == agili.CONTEM
                linhas = [r for r in linhas if cargo in r["cargoDescricao"]]
            if forma is not None:
                linhas = [r for r in linhas if r.get("idFormaIngressoFunc") == forma]
            tamanho = int(re.search(r"size=(\d+)", url).group(1))
            pagina = int(re.search(r"page=(\d+)", url).group(1))
            parte = linhas[pagina * tamanho:(pagina + 1) * tamanho]
            return 200, json.dumps({"data": parte, "totalResult": len(linhas),
                                    "totalPages": -(-len(linhas) // tamanho)}).encode()
        return 500, b"{}"


ORGAO = {"ibge": "5105101", "uf": "MT", "municipio": "Juara", "orgao": "camara", "empresa": "agili",
         "link": "https://transparencia.agilicloud.com.br/camjuara-mt/pessoal/servidores"}
HOJE = date(2026, 12, 4)


class Agili(unittest.TestCase):
    def test_coleta(self):
        h = HttpFalso()
        linhas, resumo = agili.coletar(ORGAO, 2, agili.Agili(h), HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "1º SECRETARIO; AGENTE POLITICO (VEREADORA); PRESIDENTE; "
                                           "PRESIDENTE DA CAMARA; VEREADOR")
        self.assertIn("fora: 13º Salário 2", resumo["consulta"])  # o 13º não entra, mas fica contado
        # novembro só tem o 13º: não conta como mês publicado
        self.assertEqual({x.competencia for x in linhas}, {"2026-10", "2026-09"})
        self.assertEqual(len(linhas), 10)  # 5 eleitos x 2 meses; o assessor, a da licitação e o 13º ficam fora
        f = [x for x in linhas if x.nome == "FULANO DE TAL" and x.competencia == "2026-10"][0]
        self.assertEqual((f.cargo, f.mandato, f.bruto, f.liquido, f.situacao),
                         ("VEREADOR", "vereador", 10432.39, 5112.53, "Ativo"))
        self.assertTrue(f.fonte.endswith("/camjuara-mt/pessoal/servidores"))
        self.assertNotIn("111.222", json.dumps([x.__dict__ for x in linhas]))  # o CPF não passa
        # o cabeçalho uc vai em todas as chamadas, e o pedido de cargo usa "Contém"
        self.assertTrue(all(uc == "camjuara-mt" for _, uc, _ in h.pedidos))

    def test_link_antigo_pelo_seletor(self):
        h = HttpFalso(ucs={"jangada"}, seletor=[
            {"shortname": "camjangada-mt", "uf": "MT  ", "municipio": "JANGADA", "nomeRazaoSocial": "CAMARA MUNICIPAL"},
            {"shortname": "jangada", "uf": "MT  ", "municipio": "JANGADA", "nomeRazaoSocial": "MUNICIPIO DE JANGADA"},
            {"shortname": "prevjangada-mt", "uf": "MT  ", "municipio": "JANGADA",
             "nomeRazaoSocial": "FUNDO MUNICIPAL DE PREVIDENCIA DE JANGADA"}])
        o = ORGAO | {"municipio": "Jangada", "orgao": "prefeitura",
                     "link": "https://portal.prefjangada-mt.agilicloud.com.br/Cidadao/ConsultaServidores.aspx"}
        _, resumo = agili.coletar(o, 1, agili.Agili(h), HOJE)
        self.assertTrue(resumo["consulta"].startswith("transparencia.agilicloud.com.br/jangada"))

    def test_mudou_de_endereco(self):
        h = HttpFalso(ucs={"camnobres-mt"}, mudou={"camnobres-velho": "https://transparencia.nobres.mt.gov.br/camnobres-mt"})
        o = ORGAO | {"link": "https://transparencia.agilicloud.com.br/camnobres-velho/pessoal/servidores"}
        linhas, resumo = agili.coletar(o, 1, agili.Agili(h), HOJE)
        self.assertTrue(resumo["consulta"].startswith("transparencia.nobres.mt.gov.br/camnobres-mt"))
        self.assertTrue(linhas[0].fonte.startswith("https://transparencia.nobres.mt.gov.br/camnobres-mt/"))

    def test_aviso_com_host_errado(self):
        # Assú/RN: o 410 manda para agilicloud.agilirn.com.br, que não tem o órgão; o certo é transparencia.agilirn
        class Http(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                if "//agilicloud.agilirn.com.br/" in url:
                    return 404, b"{}"
                return super().chamar(url, corpo, cabecalhos)

        h = Http(ucs={"camassu-rn"}, mudou={"camassu-velho": "https://agilicloud.agilirn.com.br/camassu-rn"})
        o = ORGAO | {"link": "https://transparencia.agilicloud.com.br/camassu-velho/pessoal/servidores"}
        _, resumo = agili.coletar(o, 1, agili.Agili(h), HOJE)
        self.assertTrue(resumo["consulta"].startswith("transparencia.agilirn.com.br/camassu-rn"))

    def test_orgao_que_nao_existe(self):
        o = ORGAO | {"link": "https://portal.prefsanharo-pe.agilicloud.com.br/Cidadao/ConsultaServidores.aspx"}
        with self.assertRaises(SemConsulta):
            agili.coletar(o, 1, agili.Agili(HttpFalso()), HOJE)

    def test_sem_folha_publicada(self):
        global PUBLICADOS
        antes, PUBLICADOS = PUBLICADOS, set()
        try:
            with self.assertRaises(SemConsulta):
                agili.coletar(ORGAO, 1, agili.Agili(HttpFalso()), HOJE)
        finally:
            PUBLICADOS = antes

    def test_prefeitura_nao_conta_eletivo(self):
        # na prefeitura, "Eletivo" sem nome de mandato (ex.: conselheiro tutelar) não é eleito
        r = {"idFormaIngressoFunc": -4}
        self.assertIsNone(agili.eleito(r, "CONSELHEIRO TUTELAR", {"orgao": "prefeitura"}))
        self.assertEqual(agili.eleito(r, "PRESIDENTE", {"orgao": "camara"}), "vereador")

    def test_folha_sem_eleitos(self):
        # a folha existe, mas não tem prefeito, vice nem vereador: sem-eleitos (lista vazia), não sem-consulta
        global FOLHA
        antes, FOLHA = FOLHA, [r for r in FOLHA if r["id"] == 4]
        try:
            linhas, resumo = agili.coletar(ORGAO | {"orgao": "prefeitura"}, 2, agili.Agili(HttpFalso()), HOJE)
        finally:
            FOLHA = antes
        self.assertEqual((linhas, resumo["ultimo_mes"]), ([], "2026-09"))

    def test_mes_vazio_nao_pede_folha_inteira(self):
        h = HttpFalso()
        agili.coletar(ORGAO, 2, agili.Agili(h), HOJE)
        sem_filtro = [c for _, _, c in h.pedidos if c and not any(x["value"] for x in c
                                                                   if x["field"] not in ("Ano", "Mes"))]
        self.assertEqual(sem_filtro, [])

    def test_paginas(self):
        a = agili.Agili(HttpFalso())
        _, campos = None, FILTROS["fields"]
        total, linhas = a.buscar("transparencia.agilicloud.com.br", "camjuara-mt", campos, 2026, 10, tamanho=2)
        self.assertEqual((total, len(linhas)), (len(FOLHA), len(FOLHA)))

    def test_ler_link(self):
        self.assertEqual(agili.ler_link("https://transparencia.agilicloud.com.br/prefjuruena-mt"),
                         ("transparencia.agilicloud.com.br", "prefjuruena-mt"))
        self.assertEqual(agili.ler_link("http://portal.prefnovaubirata-mt.agilicloud.com.br/Cidadao/X.aspx"),
                         ("transparencia.agilicloud.com.br", "prefnovaubirata-mt"))
        self.assertEqual(agili.ler_link("https://transparencia.agilicloud.com.br/camjuruena-mt/pessoal/servidores"
                                        "?id=16&mes=0&exercicio=undefined"),
                         ("transparencia.agilicloud.com.br", "camjuruena-mt"))


if __name__ == "__main__":
    unittest.main()
