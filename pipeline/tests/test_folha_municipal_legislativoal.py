"""Testes do robô das Câmaras de Alagoas (`<cidade>.al.leg.br`), sem rede: páginas Inertia falsas e texto de PDF.

    uv run -q python -m unittest tests.test_folha_municipal_legislativoal
"""

from __future__ import annotations

import html
import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal import comum
from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import legislativoal as la

ORGAO = {"ibge": "2700201", "uf": "AL", "municipio": "Anadia", "orgao": "camara",
         "link": "https://anadia.al.leg.br/servidores"}
HOJE = date(2026, 12, 5)


def pessoa(i, nome, cargo, ref, bruto, liquido, regime="ELETIVO"):
    return {"id": i, "nome": nome, "cpf_format": "***.123.456-**", "regime": regime, "cargo": cargo,
            "secretaria": "CÂMARA MUNICIPAL", "referencia": ref, "admissao": "2025-01-01",
            "valor_bruto": bruto, "valor_liquido": liquido, "descontos": "0", "attachments": []}


def folha(i, nome, ref, url):
    return {"id": i, "nome": nome, "cpf_format": None, "regime": None, "cargo": None, "secretaria": None,
            "referencia": ref, "valor_bruto": "46743.48", "valor_liquido": "41985.90",
            "attachments": [{"id": i, "original_name": "x.pdf", "url": url}]}


class SiteFalso:
    """Faz o papel de comum.Http: GET /servidores?per_page=&page=&referencia= (LIKE) e os anexos."""

    def __init__(self, linhas, arquivos=None, componente="Transparencia/Servidores/Index"):
        self.linhas, self.arquivos, self.componente, self.urls = linhas, arquivos or {}, componente, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        u = urlsplit(url)
        assert u.netloc == "anadia.al.leg.br", url
        if u.path != "/servidores":
            return (200, self.arquivos[url]) if url in self.arquivos else (404, b"")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        achou = [x for x in self.linhas if q.get("referencia", "") in str(x["referencia"])]
        por, pg = int(q["per_page"]), int(q.get("page", 1))
        itens = {"current_page": pg, "data": achou[(pg - 1) * por: pg * por], "per_page": por,
                 "last_page": max(1, -(-len(achou) // por)), "total": len(achou)}
        pagina = {"component": self.componente, "props": {"items": itens, "filters": q}, "url": "/servidores"}
        corpo = f'<div id="app" data-page="{html.escape(json.dumps(pagina))}"></div>'
        return 200, corpo.encode()


class TestReferencia(unittest.TestCase):
    def test_jeitos_de_escrever_o_mes(self):
        self.assertEqual(la.mes_da_referencia("11/2026"), (2026, 11))
        self.assertEqual(la.mes_da_referencia("9/2026"), (2026, 9))
        self.assertEqual(la.mes_da_referencia("2026-01"), (2026, 1))
        self.assertEqual(la.mes_da_referencia("2026-2"), (2026, 2))
        self.assertIsNone(la.mes_da_referencia("13/2026"))
        self.assertIsNone(la.mes_da_referencia(None))

    def test_valor(self):
        self.assertEqual(la.valor("5.193,72"), 5193.72)
        self.assertEqual(la.valor("528.62"), 528.62)
        self.assertEqual(la.valor("0,00"), 0.0)
        self.assertIsNone(la.valor("01/01/2025"))
        self.assertIsNone(la.valor("36.706020,500"))


class TestPessoas(unittest.TestCase):
    def test_cargo_ou_regime(self):
        self.assertEqual(la.cargo_de_mandato({"cargo": "VEREADOR", "regime": "ELETIVO"}),
                         ("vereador", "VEREADOR", "ELETIVO"))
        # Campo Alegre troca as colunas
        self.assertEqual(la.cargo_de_mandato({"cargo": "ELETIVO NOVO", "regime": "VEREADOR"}),
                         ("vereador", "VEREADOR", "ELETIVO NOVO"))
        self.assertEqual(la.cargo_de_mandato({"cargo": "SUBSIDIOS VEREADORES", "regime": "VEREADOR"}),
                         ("vereador", "VEREADOR", "SUBSIDIOS VEREADORES"))
        self.assertEqual(la.cargo_de_mandato({"cargo": "SUBSIDIOS VEREADORES", "regime": ""}),
                         ("vereador", "SUBSIDIOS VEREADORES", ""))
        # regime "ELETIVO" de assessor não faz vereador, nem regime VEREADOR com cargo de outro
        self.assertIsNone(la.cargo_de_mandato({"cargo": "ASSESSOR PARLAMENTAR", "regime": "ELETIVO"}))
        self.assertIsNone(la.cargo_de_mandato({"cargo": "CHEFE DE GABINETE", "regime": "VEREADOR"}))
        self.assertIsNone(la.cargo_de_mandato({"cargo": "ASSESSOR DE VEREADOR", "regime": "COMISSIONADO"}))

    def test_repetida_no_mes(self):
        regs = [pessoa(1, "ANA", "VEREADOR", "07/2026", "5500.00", "4738.03"),
                pessoa(9, "ANA", "VEREADOR", "07/2026", "5500.00", "4800.00"),
                pessoa(3, "BIA", "VEREADOR", "07/2026", "5500.00", "4738.03")]
        ps = la.pessoas(regs, {"vereador"})
        self.assertEqual(sorted((r["nome"], r["id"]) for r, *_ in ps), [("ANA", 9), ("BIA", 3)])


class TestColetar(unittest.TestCase):
    def test_linha_por_pessoa(self):
        linhas = [pessoa(1, "RAYMI BARRETO", "VEREADOR", "11/2026", "10400.00", "2184.53"),
                  pessoa(2, "MARIA RIBEIRO", "AUXILIAR LEGISLATIVO", "11/2026", "1621.00", "968.15",
                         regime="EFETIVO"),
                  pessoa(3, "RAYMI BARRETO", "VEREADOR", "10/2026", "10400.00", "2184.53", regime=None),
                  pessoa(4, "RAYMI BARRETO", "VEREADOR", "10/2026", "10400.00", "2184.53", regime=None),
                  pessoa(5, "RAYMI BARRETO", "VEREADOR", "2026-01", "10400.00", "2100.00"),
                  pessoa(6, "RAYMI BARRETO", "VEREADOR", "2025-12", "10400.00", "2000.00"),
                  pessoa(7, "JOAO", "ELETIVO NOVO", "1/2026", "0.00", "3704.65", regime="VEREADOR"),
                  pessoa(8, "PREFEITO X", "PREFEITO", "11/2026", "20000.00", "15000.00")]
        site = SiteFalso(linhas)
        out, resumo = la.coletar(ORGAO, 3, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)
        got = sorted((x.competencia, x.nome, x.cargo, x.bruto, x.liquido, x.situacao) for x in out)
        self.assertEqual(got, [
            ("2026-01", "JOAO", "VEREADOR", None, 3704.65, "ELETIVO NOVO"),   # bruto 0,00 não é bruto
            ("2026-01", "RAYMI BARRETO", "VEREADOR", 10400.0, 2100.0, "ELETIVO"),
            ("2026-10", "RAYMI BARRETO", "VEREADOR", 10400.0, 2184.53, ""),
            ("2026-11", "RAYMI BARRETO", "VEREADOR", 10400.0, 2184.53, "ELETIVO"),
        ])
        self.assertEqual({x.mandato for x in out}, {"vereador"})   # o prefeito não é da Câmara
        self.assertEqual({x.fonte for x in out}, {"https://anadia.al.leg.br/servidores"})
        self.assertEqual(resumo, {"consulta": "servidores", "ultimo_mes": "2026-11", "meses_publicados": 3,
                                  "cargos": "VEREADOR"})
        self.assertTrue(all("referencia=2026" in u for u in site.urls))   # 3 meses em 2026: não pede 2025
        self.assertNotIn("123", repr(out))   # o CPF mascarado não é lido

    def test_folha_de_outra_camara(self):
        nossos, deles = ["ANA SOUZA", "BIA LIMA", "CAIO REIS"], ["DAVI", "EVA", "FABIO"]
        linhas = [pessoa(10 * m + i, n, "VEREADOR", f"{m:02d}/2026", "5500.00", "4738.03")
                  for m in (7, 8, 9) for i, n in enumerate(nossos)]
        linhas += [pessoa(100 + i, n, "VEREADOR", "10/2026", "7100.00", "5512.78") for i, n in enumerate(deles)]
        site = SiteFalso(linhas)
        out, resumo = la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)
        self.assertEqual(sorted({x.competencia for x in out}), ["2026-07", "2026-08", "2026-09"])
        self.assertEqual(resumo["ultimo_mes"], "2026-09")

    def test_parou_de_publicar(self):
        site = SiteFalso([folha(1, "FOLHA VEREADORES", "12/2019", "https://anadia.al.leg.br/a.html"),
                          folha(2, "FOLHA COMISSIONADOS", "2024-03", "https://anadia.al.leg.br/b.html")])
        with self.assertRaisesRegex(SemConsulta, "último mês na página é 03/2024"):
            la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)

    def test_verificacao_anti_robo(self):
        class Bloqueado:
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, b"<html><head><title>Security Check Required</title></head><body>...</body></html>"
        comum.limpar_barreiras()
        with self.assertRaisesRegex(ConnectionError, "anti-robô"):
            la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", Bloqueado()), hoje=HOJE)
        self.assertEqual(comum.barreiras_vistas(), {"anti-robo"})

    def test_outra_pagina(self):
        site = SiteFalso([], componente="Home/Index")
        with self.assertRaisesRegex(SemConsulta, "outra coisa"):
            la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)


BELO_MONTE = """Estado de Alagoas
CÂMARA MUNICIPAL DE BELO MONTE
Resumo Analítico da Folha - Todos Folha: Novembro/2026
Departamento : 0001 - CÂMARA - VEREADORES
Matricula Servidor* Dt.Admissão Cargo Bruto Descontos Líquido
00000001 ANGELA PETRUCIA SOARES LIMA 01/01/2025 VEREADOR(A) 5.193,72 528.62 4.665,10
00000003 BRUNO FERREIRA DE BARROS C. 01/01/2025 VEREADOR(A) 5.193,72 528.62 4.665,10
00000004 EDSON MAURICIO 0 011/0/011/2/2002153 VEREADOR(A) 36.706020,500 324202.0389 3.422,42
Total de Registros : 0000009 46.743,48 4.757,58 41.985,90
"""

SATUBA = """Câmara Municipal de Satuba
Folha : 08/2026
Matricula Servidor Dt.AdmissãoC P F Cargo Sal.Base Gratificação Quinquênio Sal.Familia S.Maternida Outros P. Bruto Descontos Liquido
00000041 ALAN REGIS BARBOSA LOPES 01/01/2025 123.456.789-09 VEREADOR 5.734,54 0,00 0,00 0,00 0,00 0,00 5.734,54 890,52 4.844,02
00000003 DIEGO ACIOLY DE ARAÚJO 01/01/2021 98765432100 VEREADOR 5.734,54 0,00 0,00 0,00 0,00 5.734,54 11.469,08 4.286,78 7.182,30
00000050 PEDRO ASSESSOR 01/01/2025 111.222.333-44 ASSESSOR PARLAMENTAR 2.000,00 0,00 0,00 0,00 0,00 0,00 2.000,00 100,00 1.900,00
"""


class TestPdf(unittest.TestCase):
    def test_linhas_e_mes(self):
        self.assertEqual(la.mes_do_pdf(BELO_MONTE), (2026, 11))
        self.assertEqual(la.mes_do_pdf(SATUBA), (2026, 8))
        self.assertEqual(la.linhas_do_pdf(BELO_MONTE), [
            ("ANGELA PETRUCIA SOARES LIMA", "VEREADOR(A)", 5193.72, 4665.10),
            ("BRUNO FERREIRA DE BARROS C.", "VEREADOR(A)", 5193.72, 4665.10),
        ])   # a linha embaralhada não fecha a conta e fica de fora

    def test_cpf_sai_antes(self):
        texto = la._CPF.sub(" ", SATUBA)
        self.assertNotIn("123.456", texto)
        self.assertNotIn("98765432100", texto)
        self.assertEqual(la.linhas_do_pdf(texto), [
            ("ALAN REGIS BARBOSA LOPES", "VEREADOR", 5734.54, 4844.02),
            ("DIEGO ACIOLY DE ARAÚJO", "VEREADOR", 11469.08, 7182.30),
            ("PEDRO ASSESSOR", "ASSESSOR PARLAMENTAR", 2000.0, 1900.0),
        ])

    def test_camada_de_baixo(self):
        def ch(texto, x, top=182.5):
            return [{"text": t, "x0": x + 4 * i, "x1": x + 4 * i + 4, "top": top} for i, t in enumerate(texto)]
        nova, velha, nome = ch("3.762,50", 410), ch("6.000,00", 411), ch("00000002 ANTONIO", 41)
        outra_linha = ch("1.000,00", 411, top=200)
        sai = la.camada_de_baixo(nova + velha + nome + outra_linha)
        self.assertEqual(sai, {id(c) for c in velha})

    def test_coletar_pelo_pdf(self):
        url, url13, url_errado = ("https://anadia.al.leg.br/storage/servidores/v.pdf",
                                  "https://anadia.al.leg.br/storage/servidores/13.pdf",
                                  "https://anadia.al.leg.br/storage/servidores/out.pdf")
        linhas = [folha(1, "FOLHA VEREADORES", "2026-11", url), folha(2, "FOLHA ADMINISTRATIVO", "2026-11", url),
                  folha(3, "FOLHA VEREADORES 13º", "2026-11", url13),
                  folha(4, "FOLHA VEREADORES", "2026-10", url_errado)]
        arquivos = {url: b"%PDF-novembro", url13: b"%PDF-13", url_errado: b"%PDF-novembro"}
        textos = {b"%PDF-novembro": BELO_MONTE}
        antes = la.texto_pdf
        la.texto_pdf = lambda dados: textos[dados]
        try:
            site = SiteFalso(linhas, arquivos)
            out, resumo = la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)
        finally:
            la.texto_pdf = antes
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto, x.liquido, x.fonte) for x in out), [
            ("2026-11", "ANGELA PETRUCIA SOARES LIMA", 5193.72, 4665.10, url),
            ("2026-11", "BRUNO FERREIRA DE BARROS C.", 5193.72, 4665.10, url),
        ])   # o PDF de outubro diz novembro: fica de fora; o 13º nem é baixado
        self.assertNotIn(url13, site.urls)
        self.assertEqual(resumo["consulta"], "pdf")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_anexo_que_nao_le(self):
        url = "https://anadia.al.leg.br/storage/servidores/v.pdf"
        site = SiteFalso([folha(1, "FOLHA VEREADORES", "2026-11", url)], {url: b"<html>"})
        with self.assertRaisesRegex(SemConsulta, "não se lê"):
            la.coletar(ORGAO, 12, la.Portal("https://anadia.al.leg.br", site), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
