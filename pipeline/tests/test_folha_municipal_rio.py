"""Robô do CSV mensal da Prefeitura do Rio de Janeiro, sem rede."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import rio as rio

PREF = {"uf": "RJ", "municipio": "Rio de Janeiro", "orgao": "prefeitura", "ibge": "3304557",
        "link": rio.LISTA}
ELEITOS = [("PREFEITO", "EDUARDO DA COSTA PAES"),
           ("VICE-PREFEITO", "EDUARDO CAVALIERE GONCALVES PINTO"),
           ("VEREADOR", "FULANO DE TAL VEREADOR")]
CAB = ("NOME; MATRICULA; SIGLA_UA; TIPO_FOLHA; REMUNERAÇÃO BRUTA; DESCONTOS DE PREVIDÊNCIA; DESCONTOS DE IR; "
       "OUTROS DESCONTOS; DESCONTOS EXCEDENTE DE TETO; REMUNERAÇÃO LÍQUIDA")


def mes(*linhas):
    return "\r\n".join([CAB] + [";".join(x) for x in linhas])


def linha(nome, sigla, tipo, bruto, liquido):
    return [nome, "1234567", sigla, tipo, bruto, "988,07", "0,00", "0,00", "0,00", liquido]


class HttpFalso:
    def __init__(self, respostas: dict[str, str]):
        self.r, self.pedidos = respostas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for trecho, texto in self.r.items():
            if trecho in url:
                return 200, texto.encode("latin-1")
        return 404, b""


class TestRio(unittest.TestCase):
    def test_dois_meses_vice_e_prefeito(self):
        c = HttpFalso({
            "ArquivoTC202611.csv": mes(
                linha("EDUARDO CAVALIERE GONÇALVES PINTO", "PCRJ", "NORMAL", "37285,41", "27224,30"),
                linha("EDUARDO CAVALIERE GONÇALVES PINTO", "PCRJ", "DECIMO TERCEIRO", "39486,61", "8603,29"),
                linha("ADRIANA LINS DOS SANTOS", "PCRJ", "NORMAL", "13648,58", "10087,60"),
                linha("FULANO DE TAL VEREADOR", "PCRJ", "NORMAL", "10000,00", "8000,00"),
                linha("EDUARDO DA COSTA PAES", "FUNDO DE OUTRO ORGAO", "NORMAL", "99999,00", "1,00")),
            "ArquivoTC202610.csv": mes(
                linha("EDUARDO DA COSTA PAES", "PCRJ", "NORMAL", "35608,27", "26034,80"),
                linha("EDUARDO CAVALIERE GONÇALVES PINTO", "PCRJ", "NORMAL", "41828,32", "30517,91")),
        })
        with tempfile.TemporaryDirectory() as pasta, \
                mock.patch.object(rio, "CACHE", Path(pasta)), \
                mock.patch.object(rio, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = rio.coletar(PREF, 2, http=c, hoje=date(2026, 12, 13))

        self.assertEqual([(x.competencia, x.mandato, x.cargo, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "PREFEITO", "EDUARDO CAVALIERE GONÇALVES PINTO", 37285.41, 27224.30),
                          ("2026-10", "prefeito", "PREFEITO", "EDUARDO DA COSTA PAES", 35608.27, 26034.80),
                          ("2026-10", "vice-prefeito", "VICE-PREFEITO", "EDUARDO CAVALIERE GONÇALVES PINTO",
                           41828.32, 30517.91)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertTrue(all(x.situacao == "ATIVO" and x.empresa == "rio" for x in linhas))
        # 202612 ainda não existe: o robô pede a lista e segue para 202611
        self.assertTrue(any("ArquivoTC202612" in u for u in c.pedidos))
        self.assertIn(rio.LISTA, c.pedidos)

    def test_lista_de_meses(self):
        html = ('<a href="https://contrachequedoc.rio.gov.br/repositorio/ArquivoTC202611.csv">202611</a>'
                '<a href="https://contrachequedoc.rio.gov.br/repositorio/ArquivoTC202610.csv">202610</a>')
        self.assertEqual(rio._lista(HttpFalso({rio.LISTA: html})), {
            "2026-11": "https://contrachequedoc.rio.gov.br/repositorio/ArquivoTC202611.csv",
            "2026-10": "https://contrachequedoc.rio.gov.br/repositorio/ArquivoTC202610.csv"})

    def test_mes_sem_arquivo_e_pulado(self):
        c = HttpFalso({"ArquivoTC202611.csv": mes(
            linha("EDUARDO DA COSTA PAES", "PCRJ", "NORMAL", "35608,27", "26034,80"))})
        with tempfile.TemporaryDirectory() as pasta, \
                mock.patch.object(rio, "CACHE", Path(pasta)), \
                mock.patch.object(rio, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = rio.coletar(PREF, 1, http=c, hoje=date(2026, 12, 13))

        self.assertEqual([(x.competencia, x.mandato, x.nome) for x in linhas],
                         [("2026-11", "prefeito", "EDUARDO DA COSTA PAES")])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertTrue(any("ArquivoTC202612" in u for u in c.pedidos))

    def test_sem_eleito(self):
        c = HttpFalso({"ArquivoTC202611.csv": mes(
            linha("ADRIANA LINS DOS SANTOS", "PCRJ", "NORMAL", "13648,58", "10087,60"))})
        with tempfile.TemporaryDirectory() as pasta, \
                mock.patch.object(rio, "CACHE", Path(pasta)), \
                mock.patch.object(rio, "eleitos_2024", return_value=ELEITOS), \
                self.assertRaises(SemConsulta):
            rio.coletar(PREF, 1, http=c, hoje=date(2026, 12, 13))

    def test_sem_tse(self):
        with mock.patch.object(rio, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            rio.coletar(PREF, 1, http=HttpFalso({}), hoje=date(2026, 12, 13))

    def test_camara_sem_consulta(self):
        cam = PREF | {"orgao": "camara"}
        with self.assertRaises(SemConsulta):
            rio.coletar(cam, 1, http=HttpFalso({}), hoje=date(2026, 12, 13))


if __name__ == "__main__":
    unittest.main()
