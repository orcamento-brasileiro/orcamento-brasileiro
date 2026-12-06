"""Testes dos leitores trabalhosos do sitesg1 (`robos/_sitesg1_extra.py`), sem rede: cada site com respostas falsas
pequenas. Os PDF falsos são texto começando com "%PDF-"; `texto_pdf` é trocado por uma leitura do texto.

    uv run -q python -m unittest tests.test_folha_municipal_sitesg1_extra
"""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import _sitesg1_extra as ex


def pdf(texto: str) -> bytes:
    return b"%PDF-" + texto.encode()


def ler_pdf_falso(corpo: bytes) -> str:
    return corpo[5:].decode()


class Sessao:
    """Responde pelo primeiro trecho de endereço que casar; guarda os pedidos (endereço, form)."""

    def __init__(self, respostas: dict):
        self.respostas, self.pedidos = respostas, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        for trecho, resposta in self.respostas.items():
            if trecho in url:
                if callable(resposta):
                    resposta = resposta(url, form)
                corpo = resposta if isinstance(resposta, bytes) else resposta.encode()
                return 200, "application/pdf" if corpo[:5] == b"%PDF-" else "text/html", corpo
        return 404, "text/html", b"<html>404</html>"

    def texto(self, url, form=None, **kw):
        st, _, corpo = self.pedir(url, form)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode()


@mock.patch.object(ex, "texto_pdf", ler_pdf_falso)
class TesteLinhasPdf(unittest.TestCase):
    def test_formatos_das_quatro_camaras(self):
        texto = "\n".join([
            "4 FULANO DE SOUZA VEREADOR Agente Político CAMARA MUNICIPAL 0,00 988,07 9.901,91 4.652,22 5.249,69",
            "136 BELTRANO MARTINS 013 - VEREADOR 10.321,74 2.646,10 7.675,64",
            "4 4 CICLANA BARBOSA VEREADOR PRESIDENTE 15.000,00 5.262,92 9.737,08",
            "13-1 JOSE DA SILVA 123X4X5X6XX7X8X900 VEREADOR ELETIVOS 01/01/2025 CAMARA - ELETIVOS 4.500,00 1.771,07 2.728,93",
            "17-1 OUTRO NOME 111X2X3X4XX5X6X777 CHEFE DE GABINETE DO PRESIDENTE 1.621,00 121,57 1.499,43",
            "2 MARIA ASSESSOR ESPECIAL DO PREFEITO 3.000,00 200,00 2.800,00",
            "CAMARA MUNICIPAL - ELETIVOS 11 84.500,00 27.306,46 57.193,54",
        ])
        ls = ex.linhas_texto(texto)
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"], x["liquido"]) for x in ls], [
            ("FULANO DE SOUZA", "VEREADOR", "9.901,91", "5.249,69"),
            ("BELTRANO MARTINS", "VEREADOR", "10.321,74", "7.675,64"),
            ("CICLANA BARBOSA", "VEREADOR PRESIDENTE", "15.000,00", "9.737,08"),
            ("JOSE DA SILVA", "VEREADOR", "4.500,00", "2.728,93"),
        ])
        self.assertFalse(any("X" in x["nome"] or any(c.isdigit() for c in x["nome"]) for x in ls))

    def test_mes_do_titulo(self):
        self.assertEqual(ex.mes_do_titulo("Folha Novembro-2026"), (2026, 11))
        self.assertEqual(ex.mes_do_titulo("Folha - Julho 2025"), (2025, 7))
        self.assertEqual(ex.mes_do_titulo("Folha Março - 2026"), (2026, 3))
        self.assertIsNone(ex.mes_do_titulo("Folha avulsa"))


@mock.patch.object(ex, "texto_pdf", ler_pdf_falso)
class TesteLeitoresPdf(unittest.TestCase):
    def test_souto_soares(self):
        lista = ('<tr><td>Folha Novembro-2026</td> <td id="numero"><a href="upload/aaa.pdf">Anexo</a></td></tr>'
                 '<tr><td>Folha - Outubro 2026</td> <td id="numero"><a href="upload/bbb.pdf">Anexo</a></td></tr>')
        s = Sessao({"servidores.php": lista, "upload/aaa.pdf": pdf("1 FULANO VEREADOR Agente 0,00 9.901,91 1,00 9.900,91")})
        o = {"link": "https://cmsoutosoares.ba.gov.br/transparencia/servidores.php"}
        base = "https://cmsoutosoares.ba.gov.br"
        self.assertEqual(ex.soutosoares(s, base, 2026, 11, o)[0]["liquido"], "9.900,91")
        self.assertEqual(ex.soutosoares(s, base, 2026, 9, o), [])
        self.assertEqual(sum("servidores.php" in u for u, _ in s.pedidos), 1)   # a lista é lida uma vez

    def test_valente_mes_pelo_cabecalho(self):
        cal = ("events: [{title: 'Folha de Pagamento', url: 'getPublicationRh.php?id=617', start: '2026-11-20'},"
               "{title: 'Diárias', url: 'getPublicationRh.php?id=618', start: '2026-11-21'}]")
        s = Sessao({"cidade3.php": cal,
                    "id=617": "<script>location.href='publish/Valente - BA-20-11-2026_1_FOLHA.pdf';</script>",
                    "publish/Valente%20-%20BA": pdf("Mês/Ano: Outubro/2026\n130 FULANO 013 - VEREADOR 10.321,74 6.046,02 4.275,72")})
        o = {"link": "https://transparenciaoficial.com/cidade3.php?q=3&id=77"}
        base = "https://transparenciaoficial.com"
        ls = ex.valente(s, base, 2026, 10, o)   # publicado em novembro, folha de outubro
        self.assertEqual((ls[0]["nome"], ls[0]["bruto"]), ("FULANO", "10.321,74"))
        self.assertEqual(ex.valente(s, base, 2026, 11, o), [])

    def test_aracagi(self):
        s = Sessao({"folha-de-pagamento-marco-2026/": '<a href="https://cmaracagi.pb.gov.br/wp-content/uploads/2026/04/Marco 26.pdf">x</a>',
                    "Marco%2026.pdf": pdf("4 4 FULANO VEREADOR PRESIDENTE 15.000,00 5.262,92 9.737,08")})
        ls = ex.aracagi(s, "https://cmaracagi.pb.gov.br", 2026, 3, {})
        self.assertEqual(ls[0]["cargo"], "VEREADOR PRESIDENTE")
        self.assertEqual(ex.aracagi(s, "https://cmaracagi.pb.gov.br", 2026, 4, {}), [])

    def test_boqueirao(self):
        s = Sessao({"exercicio-2026/": '<a href="https://x.leg.br/wp-content/uploads/2026/07/2026-06-FOLHADEPAGAMENTO.pdf">',
                    "2026-06-FOLHADEPAGAMENTO.pdf": pdf("7-1 FULANO 123X4X5X6XX7X8X900 VEREADOR ELETIVOS 01/01/2025 C 6.750,00 1.408,84 5.341,16")})
        o = {}
        self.assertEqual(ex.boqueirao(s, "https://x.leg.br", 2026, 6, o)[0]["nome"], "FULANO")
        self.assertEqual(ex.boqueirao(s, "https://x.leg.br", 2026, 7, o), [])


class TesteLeitoresHtml(unittest.TestCase):
    def test_jacuipe_abre_so_o_detalhe_dos_eleitos(self):
        url = "https://www.jacuipe.al.leg.br/transparencia/portal/salarios-subsidios"
        lista = ("<table><tr onclick=\"location.href = '" + url + "-detalhes&matricula=1&mes=09&ano=2026';\">"
                 "<td>FULANA</td><td>VEREADOR (A)</td><td>09 / 2026</td></tr>"
                 "<tr onclick=\"location.href = '" + url + "-detalhes&matricula=2&mes=09&ano=2026';\">"
                 "<td>BELTRANO</td><td>MOTORISTA</td><td>09 / 2026</td></tr></table>")
        detalhe = ("<table><tr><th>Vínculo</th><td>ELETIVO</td></tr><tr><th>Servidor</th><td>FULANA</td></tr>"
                   "<tr><th>Cargo</th><td>VEREADOR (A)</td></tr><tr><th>CPF</th><td>***.***.***-**</td></tr>"
                   "<tr><th>Remuneração</th><td>R$ 6.600,00</td></tr><tr><th>Abono</th><td>R$ 100,00</td></tr>"
                   "<tr><th>Eventuais</th><td>R$ 0,00</td></tr><tr><th>Salário Líquido</th><td>R$ 507,63</td></tr></table>")
        s = Sessao({"matricula=1": detalhe, "salarios-subsidios": lista})
        ls = ex.jacuipe(s, "https://www.jacuipe.al.leg.br", 2026, 9, {})
        self.assertEqual(ls, [{"nome": "FULANA", "cargo": "VEREADOR (A)", "bruto": 6700.0, "liquido": "R$ 507,63",
                               "situacao": "ELETIVO"}])
        self.assertEqual(s.pedidos[0][1]["mes"], "09")
        self.assertFalse(any("matricula=2" in u for u, _ in s.pedidos))

    def test_limoeiro_viewstate_e_periodo_sem_zero(self):
        inicio = ('<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc" />'
                  '<select name="ctl00$mp1$listAno"><option value="2026">2026</option></select>')
        resposta = ("<table><tr><td>9/2026</td><td>1</td><td>FULANO</td><td>VEREADOR</td><td>CAMARA</td>"
                    "<td>ELETIVO</td><td>R$ 13.200,00</td><td>R$ 8.613,32</td><td>R$ 4.586,68</td></tr></table>")
        s = Sessao({"pessoal.aspx": lambda url, form: resposta if form else inicio})
        o = {"_sessao_tls": s}
        ls = ex.limoeiro(None, "https://www.cml.pe.gov.br", 2026, 9, o)
        self.assertEqual((ls[0]["nome"], ls[0]["bruto"], ls[0]["liquido"]), ("FULANO", "R$ 13.200,00", "R$ 4.586,68"))
        form = s.pedidos[1][1]
        self.assertEqual((form["__VIEWSTATE"], form["ctl00$mp1$listMes"]), ("abc", "09"))
        self.assertEqual(ex.limoeiro(None, "https://www.cml.pe.gov.br", 2025, 9, o), [])   # ano fora da lista

    def test_contexto_limoeiro_tem_o_yr1(self):
        self.assertIn("BEGIN CERTIFICATE", ex.LETS_ENCRYPT_YR1)
        self.assertTrue(ex.contexto_limoeiro().check_hostname)

    def test_girau_le_so_o_csv_da_prefeitura(self):
        lista = ('<table><tr><td>EDUCAÇÃO</td><td>Junho/2026</td><td><a href="https://agora.app.br/public/g/transparencia/remuneracao-nominal/101/download">B</a></td></tr>'
                 '<tr><td>PREFEITURA</td><td>Junho/2026</td><td><a href="https://agora.app.br/public/g/transparencia/remuneracao-nominal/102/download">B</a></td></tr></table>')
        csv_pref = ("﻿MATRICULA,NOME,CPF,REGIME,CARGO,BRUTO,DESCONTOS,LIQUIDO,MES,ANO\n"
                    "1,FULANO,***.***.***-**,AGENTE POLITICO,PREFEITO,22500.00,12587.09,9912.91,6,2026\n")
        s = Sessao({"/101/download": "x", "/102/download": csv_pref, "remuneracao-nominal?": lista})
        ls = ex.girau(s, "https://agora.app.br", 2026, 6, {"link": "https://agora.app.br/public/g/transparencia/remuneracao-nominal"})
        self.assertEqual(ls, [{"nome": "FULANO", "cargo": "PREFEITO", "bruto": "22500.00", "liquido": "9912.91",
                               "situacao": "AGENTE POLITICO"}])
        self.assertFalse(any("/101/" in u for u, _ in s.pedidos))
        self.assertNotIn("CPF", str(ls))


if __name__ == "__main__":
    unittest.main()
