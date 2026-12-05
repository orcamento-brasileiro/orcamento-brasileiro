"""Testes do robô da PortalTP, sem rede: um Http falso responde como o web service json_servidores.

    uv run -q python -m unittest tests.test_folha_municipal_portaltp
"""

from __future__ import annotations

import json
import re
import unittest
from datetime import date
from html import escape
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portaltp


def _servidor(nome, cargo, bruto, liquido, mes="11", situacao="Ativo"):
    r = {"ano": "2026", "mes": mes, "unidade_gestora": "Prefeitura Municipal de Alegre", "documento": "***.800.457-**",
         "nome": nome, "nome_social": "", "situacao": situacao, "cargo": cargo, "profissao": cargo,
         "regime": "Agente Politico"}
    verbas = [("Salario Base", bruto), ("Ferias", 0), ("13º Salario", 0), ("Vantagens Pessoais", 0),
              ("Outras Remuneracoes", 0), ("Indenizacoes", 0), ("Salario Bruto", bruto),
              ("Desconto Previdencia", 0), ("Desconto Imposto de Renda", 0), ("Abate Teto", 0),
              ("Outros Descontos", 0), ("Total de Desconto", bruto - liquido), ("Salario Liquido", liquido)]
    for i in range(1, 41):
        n, v = verbas[i - 1] if i <= len(verbas) else (None, 0)
        r[f"nome_rem{i:02d}"], r[f"valor_rem{i:02d}"] = n, float(v)
    return r


def _xml(regs) -> bytes:
    return ('<?xml version="1.0" encoding="utf-8"?>\r\n<string xmlns="http://tempuri.org/">'
            + escape(json.dumps(regs, ensure_ascii=False), quote=False) + "</string>").encode()


class HttpFalso:
    """{(ano, mes): [registros]}; pagina e tamanho como a API (fatia da lista)."""

    def __init__(self, folhas, status=200):
        self.folhas, self.status, self.urls = folhas, status, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        if self.status != 200:
            return self.status, b"<html>erro</html>"
        q = dict(re.findall(r"(\w+)=(\d+)", url.split("?", 1)[1]))
        ano, mes, pag, tam = (int(q[k]) for k in ("ano", "mes", "pagina", "tamanho"))
        regs = self.folhas.get((ano, mes), [])
        return 200, _xml(regs[(pag - 1) * tam: pag * tam])


PREF = {"ibge": "3200201", "uf": "ES", "municipio": "Alegre", "orgao": "prefeitura", "empresa": "portaltp",
        "link": "https://alegre-es.portaltp.com.br/consultas/pessoal/servidores.aspx"}
CAMARA = {"ibge": "3202603", "uf": "ES", "municipio": "Iúna", "orgao": "camara", "empresa": "portaltp",
          "link": "cmiuna-es.portaltp.com.br/consultas/pessoal/servidores.aspx"}


class PortalTP(unittest.TestCase):
    def _coletar(self, orgao, folhas, meses=12, **kw):
        http = HttpFalso(folhas, **kw)
        p = portaltp.PortalTP(portaltp.host_do_link(orgao["link"]), http)
        return portaltp.coletar(orgao, meses, p, hoje=date(2026, 12, 4)), http

    def test_prefeitura_so_prefeito_e_vice(self):
        folha = [_servidor("NEMROD EMERICK", "PREFEITO", 19190.66, 14210.18),
                 _servidor("KAYDMAN M. JORDEM", "VICE-PREFEITO", 9500, 7079.88),
                 _servidor("FULANO", "DIRETOR DE GESTAO DO GABINETE DO PREFEITO", 5000, 4000),
                 _servidor("BELTRANO", "VEREADOR", 7000, 6000),  # numa prefeitura, não conta
                 _servidor("CICRANO", "AGENTE FISCAL MUNICIPAL", 1688.2, 1500)]
        (linhas, resumo), http = self._coletar(PREF, {(2026, 11): folha, (2026, 10): folha}, meses=2)
        self.assertEqual(len(linhas), 4)
        self.assertEqual({(x.mandato, x.competencia) for x in linhas},
                         {("prefeito", "2026-11"), ("vice-prefeito", "2026-11"),
                          ("prefeito", "2026-10"), ("vice-prefeito", "2026-10")})
        p = next(x for x in linhas if x.mandato == "prefeito")
        self.assertEqual((p.nome, p.cargo, p.bruto, p.liquido, p.situacao),
                         ("NEMROD EMERICK", "PREFEITO", 19190.66, 14210.18, "Ativo"))
        self.assertEqual(p.fonte, "https://alegre-es.portaltp.com.br/consultas/pessoal/servidores.aspx")
        self.assertEqual(resumo, {"consulta": "json_servidores", "meses_publicados": 2, "ultimo_mes": "2026-11",
                                  "cargos": "PREFEITO; VICE-PREFEITO"})
        # dezembro vazio, novembro e outubro com folha: para ao juntar os 2 meses pedidos
        self.assertEqual(len(http.urls), 3)
        self.assertNotIn("***", repr(linhas))  # o CPF mascarado não é guardado

    def test_camara_pula_mes_vazio_e_pagina(self):
        folha = [_servidor(f"VEREADOR {i}", "VEREADOR(A)", 7795.7, 5913.26) for i in range(5)] + \
                [_servidor("ASSESSOR", "ASSISTENTE PARLAMENTAR", 3000, 2500)]
        with mock.patch.object(portaltp, "TAMANHO", 4):
            (linhas, resumo), http = self._coletar(CAMARA, {(2026, 10): folha, (2026, 8): folha}, meses=12)
        self.assertEqual(len(linhas), 10)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-08", "2026-10"])
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        self.assertTrue(any("pagina=2" in u for u in http.urls))
        self.assertEqual(len(http.urls), portaltp.OLHAR_PARA_TRAS + 2)  # 24 meses + a 2ª página de cada mês cheio

    def test_portal_que_ignora_a_paginacao(self):
        # Itabuna-BA: toda página traz a folha inteira; o robô não pode ficar pedindo a próxima para sempre.
        folha = [_servidor(f"SERVIDOR {i}", "PROFESSOR", 3000, 2500) for i in range(6)] + \
                [_servidor("PREFEITO X", "PREFEITO", 20000, 15000)]

        class Ignora(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                self.urls.append(url)
                return 200, _xml(folha if "mes=11" in url else [])

        for tamanho in (4, 7):  # mais registros que o pedido; ou exatamente o pedido e a página 2 repete a 1
            with self.subTest(tamanho=tamanho), mock.patch.object(portaltp, "TAMANHO", tamanho):
                http = Ignora({})
                p = portaltp.PortalTP("itabuna-ba.portaltp.com.br", http)
                linhas, _ = portaltp.coletar(PREF, 1, p, hoje=date(2026, 12, 4))
                self.assertEqual([x.nome for x in linhas], ["PREFEITO X"])
                self.assertLessEqual(len(http.urls), 3)

    def test_cargo_subsidios(self):
        # Sumidouro-RJ: "Subsídios (Prefeito)" e "Subsídios (Vice-Prefeito)"
        folha = [_servidor("A", "Subsídios (Prefeito)", 20000, 15000),
                 _servidor("B", "Subsídios (Vice-Prefeito)", 10000, 8000),
                 _servidor("C", "Subsídios (Secretário Municipal)", 9000, 7000)]
        (linhas, _), _ = self._coletar(PREF, {(2026, 11): folha}, meses=1)
        self.assertEqual([(x.nome, x.mandato, x.cargo) for x in linhas],
                         [("A", "prefeito", "Subsídios (Prefeito)"), ("B", "vice-prefeito", "Subsídios (Vice-Prefeito)")])

    def test_sem_folha_publicada(self):
        with self.assertRaises(SemConsulta):
            self._coletar(PREF, {})

    def test_sem_a_api(self):
        with self.assertRaises(SemConsulta):
            self._coletar(PREF, {}, status=404)

    def test_link_fora_do_portaltp(self):
        with self.assertRaises(SemConsulta):
            portaltp.host_do_link("https://alegre.es.gov.br/transparencia")

    def test_nome_da_verba_do_bruto(self):
        # Belo Campo-BA: "Total de Vencimentos" em vez de "Salario Bruto"
        r = {"nome_rem01": "Salerio Base", "valor_rem01": 22000.0, "nome_rem05": "Total de Vencimentos",
             "valor_rem05": 22000.0, "nome_rem09": "Total de Descontos", "valor_rem09": 9078.2,
             "nome_rem10": "Salario Liquido", "valor_rem10": 12921.8}
        self.assertEqual(portaltp.verba(r, portaltp.BRUTO), 22000.0)
        self.assertEqual(portaltp.verba(r, r"l[ií]quid"), 12921.8)
        # Itapé-BA: "Total de vencimentos" (só as verbas além do salário) vem antes do "Salario Bruto"
        r = {"nome_rem01": "Salario Base", "valor_rem01": 23800.0, "nome_rem04": "Total de vencimentos",
             "valor_rem04": 0.0, "nome_rem05": "Salario Bruto", "valor_rem05": 23800.0}
        self.assertEqual(portaltp.verba(r, portaltp.BRUTO), 23800.0)
        # Câmara de Apiacá-ES: sem verba de bruto; soma os ganhos e deixa de fora os descontos
        nomes = ["Salario Base", "Ferias", "13° Salario", "Outras Renumeracoes", "Indenizacoes",
                 "Desconto Previdencia", "Abate Teto", "Outros Descontos", "Total de Descontos", "Salario Liquido"]
        valores = [6400.0, 100.0, 0.0, 50.0, 0.0, 697.5, 0.0, 0.0, 0.0, 0.0]
        r = {f"nome_rem{i:02d}": n for i, n in enumerate(nomes, 1)} | \
            {f"valor_rem{i:02d}": v for i, v in enumerate(valores, 1)}
        self.assertEqual(portaltp.bruto(r), 6550.0)
        self.assertIsNone(portaltp.bruto({"nome_rem01": "Desconto IRRF", "valor_rem01": 5.0}))
        # Câmara de Itarana-ES: "Remuneracao Mensal" + auxílio; bruto = líquido + descontos
        nomes = ["Remuneracao Mensal", "13 Salario", "Auxilio Alimentacao", "Desconto INSS", "Desconto IRRF",
                 "Outros Descontos", "Remuneracao Liquida"]
        valores = [5900.0, 0.0, 650.0, 627.5, 296.01, 0.0, 5626.49]
        r = {f"nome_rem{i:02d}": n for i, n in enumerate(nomes, 1)} | \
            {f"valor_rem{i:02d}": v for i, v in enumerate(valores, 1)}
        self.assertEqual(portaltp.bruto(r), 6550.0)
        self.assertEqual(portaltp.verba(r, r"l[ií]quid"), 5626.49)
        # Câmara de Nova Venécia-ES: "Total das Remunerações"
        r = {"nome_rem01": "Salario Base", "valor_rem01": 10000.0, "nome_rem02": "Vale alimentação",
             "valor_rem02": 979.08, "nome_rem03": "Total das Remunerações", "valor_rem03": 10979.08}
        self.assertEqual(portaltp.bruto(r), 10979.08)
        # Câmara de Itabirinha-MG: nomes deslocados dos valores; bruto menor que o líquido vira líquido + descontos
        nomes = ["Salario Base", "Ferias", "Decimo Terceiro Salario", "Outras Remuneracoes", "Vantagens Pesoais",
                 "Indenizacoes", "Salario Bruto", "Outros Descontos", "Total de Descontos", "Salario Liquido",
                 "Outros Descontos", "Total dos Descontos", "Salario Liquido"]
        valores = [6542.31, 0.0, 0.0, 0.0, 6542.31, 717.42, 585.57, 1001.98, 2304.97, 4237.34, 0.0, 0.0, 0.0]
        r = {f"nome_rem{i:02d}": n for i, n in enumerate(nomes, 1)} | \
            {f"valor_rem{i:02d}": v for i, v in enumerate(valores, 1)}
        self.assertEqual(portaltp.bruto(r), 6542.31)
        # Câmara de Nova Friburgo-RJ: "Salário Bruto" zerado com o salário preenchido; soma os ganhos
        r = {"nome_rem01": "Salário Base", "valor_rem01": 15500.0, "nome_rem02": "Vantagens Pessoais",
             "valor_rem02": 1050.0, "nome_rem03": "Salário Bruto", "valor_rem03": 0.0,
             "nome_rem04": "Desconto Previdenciário", "valor_rem04": 988.07, "nome_rem05": "Salário Líquido",
             "valor_rem05": 0.0}
        self.assertEqual(portaltp.bruto(r), 16550.0)
        # tudo zerado continua zero (Juruaia-MG publica o prefeito sem valores)
        r = {"nome_rem01": "Salario Base", "valor_rem01": 0.0, "nome_rem02": "Salario Bruto", "valor_rem02": 0.0,
             "nome_rem03": "Desconto de Imposto de Renda", "valor_rem03": 4272.34}
        self.assertEqual(portaltp.bruto(r), 0.0)

    def test_xml_com_caracteres_escapados(self):
        regs = [_servidor("JOÃO D'ÁVILA & FILHOS <JR>", "PREFEITO", 1, 1)]
        self.assertEqual(portaltp.ler_resposta(_xml(regs))[0]["nome"], "JOÃO D'ÁVILA & FILHOS <JR>")


if __name__ == "__main__":
    unittest.main()
