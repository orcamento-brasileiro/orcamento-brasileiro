"""Robô da Horus sem rede: páginas falsas no formato do portal."""

import ssl
import unittest
import urllib.error
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import horusdm


def linha(nome, cargo, proventos, liquido, mais=False):
    # Como o portal manda: matrícula e CPF mascarado, que o robô tem de descartar; comentários entre as células.
    botao = '<td class="details-control"><span class="toggle-icon"> + </span></td>' if mais else ""
    return (f'<tr data-matricula="1" data-nome="{nome}">{botao}<!-- ===== MATRÍCULA ===== -->'
            f'<td align="right"> 20.335 </td><td> {nome} </td><td> 123.XXX.XXX-00 </td><td> {cargo} </td>'
            f'<td> PLENARIO DA CAMARA </td><td align="right"> R$\n   {proventos} </td>'
            f'<td align="right"> R$ 1,00 </td><td align="right"> R$ {liquido} </td></tr>')


def pagina(linhas, mais=False):
    cab = "<th>+</th>" if mais else ""
    return ('<html><body><select><option>2026</option></select>'
            '<table id="dataTableExample" class="table"><thead><tr>' + cab +
            "<th>Matrícula</th><th>Nome</th><th>CPF</th><th>Cargo</th><th>Unidade</th><th>Proventos</th>"
            "<th>Descontos</th><th>Valor Líquido</th></tr></thead><tbody>" + "".join(linhas) + "</tbody></table>"
            # o modelo do detalhamento, num script, também tem uma tabela com <th>
            "<script>let html = `<table><thead><tr><th> Evento </th></tr></thead></table>`;</script></body></html>")


CAMARA = [linha("ANA VEREADORA", "VEREADOR (A)", "8.947,43", "6.435,76"),
          linha("BETO VICE", "VICE PRESIDENTE DA CAMARA", "8.947,43", "7.000,00"),
          linha("CAIO PRESIDENTE", "PRESIDENTE DA CAMARA", "10.000,00", "8.000,00"),
          linha("DORA ASSESSORA", "ASSESSOR DA PRESIDÊNCIA", "6.772,57", "6.442,88")]
PREF = [linha("EVA PREFEITA", "PREFEITO (A)", "23.897,00", "17.000,00", mais=True),
        linha("FABIO VICE", "VICE-PREFEITO (A)", "7.965,67", "6.000,00", mais=True),
        linha("GIL CHEFE", "CHEFE DE GABINETE DO PREFEITO", "5.000,00", "4.000,00", mais=True),
        linha("HELO VICE PRES", "VICE PRESIDENTE DA CAMARA", "1,00", "1,00", mais=True)]


class Falso(horusdm.Horus):
    """Responde como o portal: folha até `ultimo`, `vazios` sem folha; `falha` são os hosts com erro de TLS."""

    def __init__(self, folha, ultimo=(2026, 10), vazios=(), falha=(), mais=False):
        super().__init__(pausa=0)
        self.folha, self.ultimo, self.vazios, self.falha, self.mais = folha, ultimo, set(vazios), set(falha), mais
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        if u.hostname in self.falha:
            raise ConnectionError(f"{url}: {urllib.error.URLError(ssl.SSLCertVerificationError('Hostname mismatch'))}")
        assert u.path == "/despesasPessoal", url
        q = dict(urllib.parse.parse_qsl(u.query))
        am = (int(q["FANO"]), int(q["FMES"]))
        linhas = [] if am > self.ultimo or am in self.vazios else self.folha
        return 200, pagina(linhas, self.mais).encode()


CAM = {"uf": "MG", "municipio": "Campina Verde", "orgao": "camara", "ibge": "3111101",
       "empresa": "outra:horusdm.com.br",
       "link": "https://cmcverde.horusdm.com.br/pagina/despesas-com-pessoal?FANO=2026&FMES=1"}
PM = CAM | {"orgao": "prefeitura", "empresa": "outra:horusdm.com", "link": "https://pmcverde.horusdm.com/despesasPessoal"}
HOJE = date(2026, 12, 5)


class TestHorus(unittest.TestCase):
    def test_bases(self):
        self.assertEqual(horusdm.bases(CAM["link"]),
                         ["https://cmcverde.horusdm.com.br", "https://cmcverde.horusdm.com"])
        self.assertEqual(horusdm.bases("pmcgomes.horusdm.com/pagina/x"),
                         ["https://pmcgomes.horusdm.com", "https://pmcgomes.horusdm.com.br"])
        with self.assertRaises(SemConsulta):
            horusdm.bases("chrome-extension://abc/http://cmcomendadorgomes.dyndns.org:81/horus/x.pdf")

    def test_tabela_descarta_cpf_e_matricula(self):
        pessoas = horusdm.tabela(pagina(CAMARA[:1]))
        self.assertEqual(pessoas, [{"nome": "ANA VEREADORA", "cargo": "VEREADOR (A)", "unidade": "PLENARIO DA CAMARA",
                                    "bruto": 8947.43, "liquido": 6435.76}])
        self.assertNotIn("XXX", repr(pessoas))

    def test_tabela_com_coluna_mais(self):
        pessoas = horusdm.tabela(pagina(PREF[:1], mais=True))
        self.assertEqual((pessoas[0]["nome"], pessoas[0]["cargo"], pessoas[0]["bruto"]),
                         ("EVA PREFEITA", "PREFEITO (A)", 23897.0))

    def test_tabela_vazia_e_sem_tabela(self):
        self.assertEqual(horusdm.tabela(pagina([])), [])
        self.assertIsNone(horusdm.tabela("<html>erro</html>"))

    def test_coleta_camara(self):
        f = Falso(CAMARA, ultimo=(2026, 10), vazios=[(2026, 8)])
        linhas, resumo = horusdm.coletar(CAM, 3, f, hoje=HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)   # 10 e 9 (8 sem folha)
        self.assertEqual(resumo["consulta"], "https://cmcverde.horusdm.com.br/despesasPessoal")
        self.assertEqual({(l.nome, l.mandato) for l in linhas},
                         {("ANA VEREADORA", "vereador"), ("BETO VICE", "vereador"), ("CAIO PRESIDENTE", "vereador")})
        self.assertEqual(sorted({l.competencia for l in linhas}), ["2026-09", "2026-10"])
        ana = next(l for l in linhas if l.nome == "ANA VEREADORA" and l.competencia == "2026-10")
        self.assertEqual((ana.bruto, ana.liquido, ana.empresa), (8947.43, 6435.76, "horusdm"))
        self.assertEqual(ana.fonte, "https://cmcverde.horusdm.com.br/despesasPessoal?FANO=2026&FMES=10")
        # 12 e 11 vazios, 10 com folha, depois 9 e 8
        self.assertEqual(len(f.pedidos), 5)

    def test_coleta_prefeitura_e_outro_dominio(self):
        f = Falso(PREF, falha={"pmcverde.horusdm.com"}, mais=True)
        linhas, resumo = horusdm.coletar(PM, 1, f, hoje=HOJE)
        self.assertEqual(resumo["consulta"], "https://pmcverde.horusdm.com.br/despesasPessoal")
        self.assertEqual({(l.nome, l.mandato) for l in linhas},
                         {("EVA PREFEITA", "prefeito"), ("FABIO VICE", "vice-prefeito")})
        self.assertEqual(resumo["cargos"], "PREFEITO (A); VICE-PREFEITO (A)")

    def test_os_dois_dominios_falham_e_erro(self):
        f = Falso(PREF, falha={"pmcverde.horusdm.com", "pmcverde.horusdm.com.br"})
        with self.assertRaises(ConnectionError):
            horusdm.coletar(PM, 1, f, hoje=HOJE)

    def test_sem_folha_nenhum_mes(self):
        f = Falso(CAMARA, ultimo=(2020, 1))
        linhas, resumo = horusdm.coletar(CAM, 12, f, hoje=HOJE)
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))
        self.assertEqual(len(f.pedidos), horusdm.MESES_VAZIOS)

    def test_pagina_sem_tabela_e_sem_consulta(self):
        class SemTabela(Falso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, b"<html><body>Portal</body></html>"
        with self.assertRaises(SemConsulta):
            horusdm.coletar(CAM, 1, SemTabela(CAMARA), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
