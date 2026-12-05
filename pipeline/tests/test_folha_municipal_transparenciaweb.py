"""Robô do TransparenciaWeb (Pessoal.Servidor.aspx, ES), sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparenciaweb as tw

LINK = ("https://transparencia.exemplo.es.gov.br/Pessoal.Servidor.aspx?municipioId=1&ctbUnidadeGestoraId=6"
        "&exercicio=2026&periodicidade=Mensal&periodo=tpAbril")
ORGAO = {"uf": "ES", "municipio": "Exemplo", "orgao": "prefeitura", "ibge": "3201308", "link": LINK}


def pagina(api="https://wstransparencia.exemplo.es.gov.br/api", total="8.995", tabela="", periodo=""):
    acao = "./Pessoal.Servidor.aspx?exercicio=2026" + (f"&amp;periodicidade=Mensal&amp;periodo={periodo}" if periodo else "")
    return (f'<form name="aspnetForm" method="post" action="{acao}" id="aspnetForm">'
            f'<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc" />'
            f'<input type="hidden" name="ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$hfUrlAPI" '
            f'id="ctl00_ctl00_ContentPlaceHolder1_ContentPlaceHolder1_hfUrlAPI" value="{api}" />'
            f'<select name="ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$ucpServidor$ddlItens">'
            f'<option selected="selected" value="15">15</option><option value="9999">Todos</option></select>'
            f'<span id="ctl00_ctl00_ContentPlaceHolder1_ContentPlaceHolder1_lblValorTotalServidores">{total}</span>'
            f'{tabela}</form>')


def tabela(*linhas):
    cab = ("<thead><tr><th><a>Matricula</a></th><th><a>Servidor</a></th><th><a>Lota&#231;&#227;o</a></th>"
           "<th><a>Quadro</a></th><th><a>Cargo</a></th><th><a>Data Admissao</a></th><th><a>Data Exonera&#231;&#227;o"
           "</a></th><th><a>Remunera&#231;&#227;o Bruta</a></th><th><a>Descontos</a></th>"
           "<th><a>Remunera&#231;&#227;o L&#237;quida</a></th></tr></thead>")
    corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in ln) + "</tr>" for ln in linhas)
    return ('<table class="Searchable GridView" id="ctl00_ctl00_ContentPlaceHolder1_ContentPlaceHolder1_'
            f'gvVencimentoServidor">{cab}<tbody>{corpo}</tbody></table>')


def servidor(nome, cargo, bruto, liquido, quadro="Comissionado                  "):
    return {"ServidorNome": nome, "cd_Servidor": 1, "LotacaoServidorNome": "GP.GP", "RemuneracaoBruta": bruto,
            "Descontos": 0.0, "RemuneracaoLiquida": liquido, "QuadroNome": quadro, "Matricula": "1",
            "CargoEfetivoNome": cargo, "CargoNome": cargo}


class SessaoApi:
    def __init__(self, folhas):
        self.folhas, self.pedidos = folhas, []

    def pedir(self, url, form=None, repetir_5xx=True):
        self.pedidos.append((url, form))
        if "/api/pessoal/servidor" in url:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            return 200, json.dumps(self.folhas.get((q["exercicio"][0], q["mes"][0]), []))
        if "Pessoal.Servidor.aspx" in url:
            return 200, pagina()
        raise AssertionError(url)


class SessaoPagina:
    """A API responde 500 (Vila Velha); a página filtra pelo começo do nome. Como o portal, novembro e dezembro
    (ainda sem folha) redirecionam para outubro, o último mês publicado."""

    def __init__(self):
        self.pedidos = []
        self.sessoes = 0

    def esquecer(self):
        self.sessoes += 1

    def pedir(self, url, form=None, repetir_5xx=True):
        self.pedidos.append((url, form))
        if "/api/" in url:
            return 500, '{"Message": "An error has occurred."}'
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        periodo = q.get("periodo", ["tpAbril"])[0]
        if periodo in ("tpNovembro", "tpDezembro") and q.get("exercicio") == ["2026"]:
            periodo = "tpOutubro"
        if form is None:
            return 200, pagina(api="https://wstransparencia.exemplo.es.gov.br\\api", periodo=periodo,
                               total="11.777" if periodo in ("tpOutubro", "tpSetembro") else "0")
        nome = form["ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$txbPesquisa"]
        assert form["ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$ucpServidor$ddlItens"] == "9999"
        linhas = {"Arnaldo": [["1/1", "Arnaldo Borgo Filho", "Gabinete do Prefeito", "Estatut&#225;rio-RGPS",
                               "PREFEITO MUNICIPAL", "01/01/2025", "-", "29.850,00", "7.782,62", "22.067,38"],
                              ["2/2", "ARNALDO DO AMARAL", "Educa&#231;&#227;o", "Estatut&#225;rio-RPPS",
                               "AUXILIAR DE SECRETARIA ESCOLAR", "16/04/2021", "-", "2.941,41", "284,18", "2.657,23"]],
                  "Carlos": [["3/3", "Carlos Aurelio Linhalis", "Governo", "Estatut&#225;rio-RGPS",
                              "VICE PREFEITO MUNICIPAL", "01/01/2025", "-", "26.080,00", "6.745,87", "19.334,13"]]}
        return 200, pagina(tabela=tabela(*linhas.get(nome.title(), [])))  # a busca ignora maiúsculas


class TestTransparenciaWeb(unittest.TestCase):
    def test_api_guarda_so_prefeito_e_vice(self):
        folhas = {("2026", "10"): [servidor("EUCLERIO JUNIOR", "PREFEITO", 24570.0, 12915.21),
                                   servidor("SHYMENNE CASTRO", "VICE-PREFEITO", 24150.0, 14495.81),
                                   servidor("FULANO", "CHEFE DE GABINETE DO PREFEITO", 15000.0, 11000.0),
                                   servidor("BELTRANO", "AGENTE ADMINISTRATIVO", 2315.25, 1991.11)],
                  ("2026", "9"): [servidor("EUCLERIO JUNIOR", "PREFEITO", 24570.0, 12915.21)]}
        s = SessaoApi(folhas)
        linhas, resumo = tw.coletar(ORGAO, 12, tw.Portal(LINK, s), hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido, x.situacao) for x in linhas],
                         [("2026-10", "prefeito", "EUCLERIO JUNIOR", 24570.0, 12915.21, "Comissionado"),
                          ("2026-10", "vice-prefeito", "SHYMENNE CASTRO", 24150.0, 14495.81, "Comissionado"),
                          ("2026-09", "prefeito", "EUCLERIO JUNIOR", 24570.0, 12915.21, "Comissionado")])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(resumo["consulta"], "https://wstransparencia.exemplo.es.gov.br/api")
        self.assertIn("periodo=tpOutubro", linhas[0].fonte)

    def test_camara_so_vereadores(self):
        folhas = {("2026", "3"): [servidor("ABNER DIAS", "ASSESSOR DE GABINETE DO VEREADOR", 5000.0, 4000.0),
                                  servidor("FULANA", "VEREADOR", 15000.0, 11000.0),
                                  servidor("SICRANO", "PRESIDENTE DA CAMARA", 18000.0, 13000.0)]}
        org = {**ORGAO, "orgao": "camara"}
        linhas, resumo = tw.coletar(org, 1, tw.Portal(LINK, SessaoApi(folhas)), hoje=date(2026, 4, 1))
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas), [("FULANA", "vereador"), ("SICRANO", "vereador")])
        self.assertEqual(resumo["ultimo_mes"], "2026-03")

    def test_api_quebrada_usa_a_pagina_pelo_nome(self):
        s = SessaoPagina()
        eleitos = [("PREFEITO", "ARNALDO BORGO FILHO"), ("VICE-PREFEITO", "CARLOS AURÉLIO LINHALIS"),
                   ("VEREADOR", "JOAO DA SILVA")]
        with mock.patch.object(tw, "eleitos_2024", return_value=eleitos):
            linhas, resumo = tw.coletar(ORGAO, 12, tw.Portal(LINK, s), hoje=date(2026, 12, 5))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas[:2]],
                         [("2026-10", "prefeito", "Arnaldo Borgo Filho", "PREFEITO MUNICIPAL", 29850.0, 22067.38),
                          ("2026-10", "vice-prefeito", "Carlos Aurelio Linhalis", "VICE PREFEITO MUNICIPAL",
                           26080.0, 19334.13)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        # a API só é tentada uma vez; depois, a página com o primeiro nome de cada eleito do órgão
        self.assertEqual(sum("/api/" in u for u, f in s.pedidos), 1)
        self.assertEqual({f["ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$txbPesquisa"]
                          for u, f in s.pedidos if f}, {"ARNALDO", "CARLOS"})
        # cada mês abre numa sessão nova (o portal lembraria o "Todos" do filtro anterior)
        self.assertEqual(s.sessoes, sum(1 for u, f in s.pedidos if f is None and "Pessoal.Servidor" in u) - 1)
        self.assertIn("periodo=tpOutubro", linhas[0].fonte)

    def test_mes_da_pagina(self):
        self.assertEqual(tw.mes_da_pagina(pagina(periodo="tpMarco")), (2026, 3))
        self.assertIsNone(tw.mes_da_pagina(pagina()))

    def test_desafio_anti_robo(self):
        class S:
            def pedir(self, url, form=None, repetir_5xx=True):
                return 200, '<html><script>window["bobcmn"] = "..."; /TSbd/0123</script></html>'
        with self.assertRaises(SemConsulta):
            tw.Portal("https://transparencia.vitoria.es.gov.br/Pessoal.Servidor.aspx", S())

    def test_url_do_mes(self):
        u = tw.url_do_mes(LINK, 2025, 12)
        self.assertIn("exercicio=2025", u)
        self.assertIn("periodo=tpDezembro", u)
        self.assertIn("ctbUnidadeGestoraId=6", u)


if __name__ == "__main__":
    unittest.main()
