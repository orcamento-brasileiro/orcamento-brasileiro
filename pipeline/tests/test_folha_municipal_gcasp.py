"""Testes do robô do GCASP Portal (JLSOFT), sem rede: um portal falso que responde como os de Itapetininga e Itanhaém.

    uv run -q python -m unittest tests.test_folha_municipal_gcasp
"""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import _mensal, gcasp


class Hoje(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 6)


def pagina_filtros(orgaos) -> str:
    estado = {"vORGAO_MPAGE_Values": json.dumps({"isset": True, "s": "1", "v": orgaos}), "GX_AJAX_KEY": "X"}
    return (f"<html><form><input type=\"hidden\" name=\"GXState\" value='{html.escape(json.dumps(estado), quote=False)}'>"
            "</form></html>")


ITAPETININGA = [["1", "CÂMARA MUNICIPAL DE ITAPETININGA"], ["2", "PREFEITURA MUNICIPAL DE ITAPETININGA"],
                ["3", "SERVIÇO DE PREVIDÊNCIA MUNICIPAL"]]

# Câmara de Itapetininga: "Salário Bruto", "Desconto total", "Valor líquido"
CSV_CAMARA = ("﻿Matrícula;Nome;Organograma;Função;Vínculo;Salário Bruto;Férias;Abono de Permanência;"
              "Auxílio-alimentação;Desconto total;Valor líquido;P.P.R.\r\n"
              "      1015;ANDRE LUIZ BUENO;LEGISLATIVO;PRESIDENTE DA CAMARA;Cargo Eletivo - INSS;    12.551,01;"
              "         0,00;         0,00;         0,00;    -8.452,09;     4.098,92;         0,00\r\n"
              "      1060;CATARINA MOTTA;LEGISLATIVO;VEREADOR;Cargo Eletivo - INSS;     7.651,77;         0,00;"
              "         0,00;         0,00;    -1.828,25;     5.823,52;         0,00\r\n"
              "        14;ADRIANA ARAGON;EFETIVOS;OFICIAL LEGISLATIVO;Estatutário;    15.759,89;         0,00;"
              "         0,00;       746,00;    -9.433,18;     7.072,71;         0,00\r\n"
              "      2001;CLAUDIO OLIVA;APOSENTADOS PARLAMENTAR;VEREADOR APOSENTADO;Aposentado;         0,00;"
              "         0,00;         0,00;         0,00;    -3.428,92;     3.935,08;         0,00\r\n"
              "      9001;MARIA ASSESSORA;GABINETE;ASSESSOR DE VEREADOR;Comissão;     5.000,00;         0,00;"
              "         0,00;         0,00;    -1.000,00;     4.000,00;         0,00\r\n")

# Prefeitura de Itanhaém: sem coluna "Bruto"; o bruto é o líquido mais os descontos
CSV_PREFEITURA = ("﻿Matrícula;Nome;Organograma;Função;Vínculo;Horas Mensais;Horas Semanais;Referência Salarial;"
                  "Vencimentos (Salário e demais vantagens);Descontos (Previdenciários/tributários e faltas);"
                  "Liquido (Vencimentos - Sal. e demais vantagens) - (Descontos - Prev./Trib./faltas/Ded.Teto Máximo)\r\n"
                  "29488;TIAGO CERVANTES;Gabinete do Prefeito;PREFEITO ;Cargo Eletivo - INSS; 200; 40; 33.529,00;"
                  " 33.529,00; -9.028,10; 24.500,90\r\n"
                  "29489;JOSE OLIVA;Gabinete do Vice Prefeito;VICE-PREFEITO ;Cargo Eletivo - INSS; 200; 40; 17.882,00;"
                  " 17.882,00; -3.710,53; 14.171,47\r\n"
                  "29492;ELISEU CHAGAS;GABINETE;CHEFE DE GABINETE DO PREFEITO;Cargo Eletivo - INSS; 200; 40; 17.882,00;"
                  " 17.882,00; -4.725,17; 13.156,83\r\n")


class SessaoFalsa:
    """filtros-recursoshumanos devolve a página; prgeracsvrh.aspx devolve o CSV de (órgão, ano, mês) ou vazio."""

    def __init__(self, orgaos, csvs: dict):
        self.orgaos, self.csvs, self.pedidos = orgaos, csvs, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if "filtros-recursoshumanos" in url:
            return 200, "text/html", pagina_filtros(self.orgaos).encode()
        if "prgeracsvrh.aspx" in url:
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            assert q["TipoFichaCodigoFiltro"] == "1" and q["FuncaoCodigo"] == "0"
            corpo = self.csvs.get((q["POOrgao"], int(q["POExercicio"]), int(q["MesFiltro"])), "﻿")
            return 200, "text/csv", corpo.encode("utf-8")
        return 404, "", b""


def orgao(o, link):
    return {"ibge": "3522307", "uf": "SP", "municipio": "Itapetininga", "orgao": o, "link": link, "empresa": "gcasp"}


class TestPartes(unittest.TestCase):
    def test_base_e_orgaos(self):
        self.assertEqual(gcasp.base("https://govaberto.itapetininga.sp.gov.br/resultado-recursoshumanos"),
                         "https://govaberto.itapetininga.sp.gov.br")
        self.assertEqual(gcasp.orgaos_do_portal(pagina_filtros(ITAPETININGA))[1],
                         ("2", "PREFEITURA MUNICIPAL DE ITAPETININGA"))
        self.assertEqual(gcasp.orgaos_do_portal("<html></html>"), [])
        self.assertEqual(gcasp.escolher_orgao(gcasp.orgaos_do_portal(pagina_filtros(ITAPETININGA)), "camara")[0], "1")
        self.assertEqual(gcasp.escolher_orgao(gcasp.orgaos_do_portal(pagina_filtros(ITAPETININGA)), "prefeitura")[0],
                         "2")
        # Tatuí e Juquitiba: "PODER LEGISLATIVO" e "PODER EXECUTIVO"; o instituto de previdência não é a prefeitura
        lista = [("1", "PODER LEGISLATIVO"), ("4", "INSTITUTO DE PREVIDENCIA - TATUIPREV"), ("2", "PODER EXECUTIVO")]
        self.assertEqual(gcasp.escolher_orgao(lista, "camara")[0], "1")
        self.assertEqual(gcasp.escolher_orgao(lista, "prefeitura")[0], "2")
        with self.assertRaises(SemConsulta):
            gcasp.escolher_orgao([("3", "SERVIÇO DE PREVIDÊNCIA MUNICIPAL")], "prefeitura")

    def test_colunas_e_valores(self):
        ln = gcasp.ler_csv(CSV_PREFEITURA)
        col = gcasp.colunas_de_valor(list(ln[0]))
        self.assertIsNone(col["bruto"])
        self.assertTrue(col["liquido"].startswith("LIQUIDO") and col["desconto"].startswith("DESCONTOS"))
        self.assertEqual(gcasp.valores(ln[0], col), (33529.0, 24500.9))
        ln = gcasp.ler_csv(CSV_CAMARA)
        col = gcasp.colunas_de_valor(list(ln[0]))
        self.assertEqual((col["bruto"], col["liquido"], col["desconto"]),
                         ("SALARIO BRUTO", "VALOR LIQUIDO", "DESCONTO TOTAL"))
        self.assertEqual(gcasp.valores(ln[0], col), (12551.01, 4098.92))
        self.assertEqual(gcasp.ler_csv("﻿"), [])

    def test_aposentado_fica_de_fora_e_csv_sem_valor(self):
        nomes = [r["nome"] for r in gcasp.para_percorrer(gcasp.ler_csv(CSV_CAMARA))]
        self.assertNotIn("CLAUDIO OLIVA", nomes)
        self.assertIn("ADRIANA ARAGON", nomes)   # o percorrer é quem deixa só os eleitos
        with self.assertRaisesRegex(SemConsulta, "coluna de valor"):
            gcasp.para_percorrer(gcasp.ler_csv("Matrícula;Nome;Organograma;Função;Vínculo\r\n"
                                               "1;ANA;LEGISLATIVO;VEREADOR;Cargo Eletivo - INSS\r\n"))


@mock.patch.object(_mensal, "date", Hoje)
class TestColetar(unittest.TestCase):
    def test_camara(self):
        s = SessaoFalsa(ITAPETININGA, {("1", 2026, 11): CSV_CAMARA, ("1", 2026, 10): CSV_CAMARA,
                                       ("2", 2026, 11): CSV_PREFEITURA})
        link = "https://transparencia2.camaraitapetininga.sp.gov.br/filtros-recursoshumanos"
        linhas, r = gcasp.coletar(orgao("camara", link), 12, gcasp.Portal(link, s))
        self.assertEqual(r["ultimo_mes"], "2026-11")
        self.assertEqual(r["meses_publicados"], 2)
        self.assertIn("CSV do órgão 1", r["consulta"])
        self.assertEqual({(x.competencia, x.nome, x.mandato, x.bruto, x.liquido) for x in linhas},
                         {(c, n, "vereador", b, liq) for c in ("2026-11", "2026-10")
                          for n, b, liq in (("ANDRE LUIZ BUENO", 12551.01, 4098.92),
                                            ("CATARINA MOTTA", 7651.77, 5823.52))})
        self.assertTrue(all(x.empresa == "gcasp" and x.situacao == "Cargo Eletivo - INSS" for x in linhas))
        self.assertFalse(any("POOrgao=2" in u for u in s.pedidos))   # o CSV da prefeitura não foi pedido

    def test_prefeitura(self):
        s = SessaoFalsa(ITAPETININGA, {("2", 2026, 10): CSV_PREFEITURA})
        link = "https://govaberto.itapetininga.sp.gov.br/resultado-recursoshumanos"
        linhas, r = gcasp.coletar(orgao("prefeitura", link), 12, gcasp.Portal(link, s))
        self.assertEqual([(x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", "TIAGO CERVANTES", "PREFEITO", 33529.0, 24500.9),
                          ("vice-prefeito", "JOSE OLIVA", "VICE-PREFEITO", 17882.0, 14171.47)])
        self.assertEqual(r["ultimo_mes"], "2026-10")

    def test_sem_folha(self):
        s = SessaoFalsa([["1", "PODER LEGISLATIVO"], ["2", "PREFEITURA MUNICIPAL DE TATUI"]], {})
        link = "https://transparencia.camaratatui.sp.gov.br/home"
        with self.assertRaises(SemConsulta):
            gcasp.coletar(orgao("camara", link), 12, gcasp.Portal(link, s))

    def test_csv_so_vale_quando_duas_respostas_seguidas_sao_iguais(self):
        respostas = [b"\x00" * 50, "\ufeffoutro;cliente\r\n1;2\r\n".encode(), CSV_PREFEITURA.encode(),
                     CSV_PREFEITURA.encode()]

        class Misturada(SessaoFalsa):
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                if "prgeracsvrh" in url:
                    self.pedidos.append(url)
                    return 200, "text/csv", respostas.pop(0)
                return super().pedir(url, form, json_corpo, cabecalhos)

        s = Misturada(ITAPETININGA, {})
        p = gcasp.Portal("https://x.sp.gov.br/", s)
        self.assertEqual(p.folha("2", 2026, 10)[0]["NOME"], "TIAGO CERVANTES")
        self.assertEqual(len(s.pedidos), 4)

    def test_csv_que_nunca_se_repete_e_erro(self):
        class Sempre(SessaoFalsa):
            n = 0

            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                Sempre.n += 1
                return 200, "text/csv", f"\ufeffA;B\r\n{Sempre.n};x\r\n".encode()

        with self.assertRaisesRegex(ConnectionError, "diferente a cada pedido"):
            gcasp.Portal("https://x.sp.gov.br/", Sempre([], {})).folha("1", 2026, 10)

    def test_pagina_que_nao_e_do_gcasp(self):
        class Outra(SessaoFalsa):
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                return 200, "text/html", b"<html>outro portal</html>"
        link = "https://x.sp.gov.br/"
        with self.assertRaisesRegex(SemConsulta, "GCASP"):
            gcasp.coletar(orgao("camara", link), 12, gcasp.Portal(link, Outra([], {})))


if __name__ == "__main__":
    unittest.main()
