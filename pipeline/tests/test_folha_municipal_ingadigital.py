"""Robô da Ingá Digital sem rede: páginas falsas do portal e robôs de destino falsos."""

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import ingadigital as inga

BASE = "https://www.ingadigital.com.br/transparencia/index.php?id_cliente=60&sessao="


def menu(*itens):
    """A página inicial: o menu lateral com os itens (rótulo, código da sessão)."""
    links = "".join(f'<a href="{BASE}ab12cd34ef{c}ab" target="_self" class="list-group-item">'
                    f'<i class="glyphicon"></i> {r}</a>' for r, c in itens)
    return f'<html><body><div class="menu">{links}</div><div class="coluna_centro"><h2>Início</h2></div></body></html>'


def pagina_de_links(*urls):
    lis = "".join(f'<li><a href="{u}" target="_blank">consulta</a></li>' for u in urls)
    return (f'<a href="{BASE}x&origem=diario&redir=link">Diário</a><div class="coluna_centro"><h2>Servidores</h2>'
            f'<ul class="treeview">{lis}</ul></div><div class="panel"><h2>Fale Conosco</h2>'
            f'<a href="http://assischateaubriand.pr.gov.br">Voltar ao Site</a></div>')


def passagem(url):
    return f"<html><script>window.open('{url}','_self')</script><div class=\"coluna_centro\"></div></html>"


class HttpFalso:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        if url not in self.paginas:
            return 404, b""
        return 200, self.paginas[url].encode()


def linha(nome, cargo, mand, empresa="betha", fonte="https://x"):
    return Linha(ibge=4102000, uf="PR", municipio="Assis Chateaubriand", orgao="prefeitura", empresa=empresa,
                 mandato=mand, nome=nome, cargo=cargo, competencia="2026-11", bruto=30000.0, liquido=22000.0,
                 situacao="ELETIVO", fonte=fonte, coletado_em="2026-12-05")


ORGAO = {"uf": "PR", "municipio": "Assis Chateaubriand", "orgao": "prefeitura", "ibge": "4102000",
         "empresa": "inga-digital", "link": "https://www.ingadigital.com.br/transparencia/?id_cliente=60",
         "site": "https://assischateaubriand.pr.gov.br"}


class RoboFalso:
    """Um robô de destino: devolve linhas prontas e guarda o link que recebeu."""

    def __init__(self, linhas=None, erro=None):
        self.linhas, self.erro, self.links = linhas or [], erro, []

    def coletar(self, orgao, meses, *resto):
        self.links.append(orgao["link"])
        if self.erro:
            raise self.erro
        return list(self.linhas), {"consulta": "x", "ultimo_mes": "2026-11", "meses_publicados": 12, "cargos": "P"}


class TestMenu(unittest.TestCase):
    def test_itens_na_ordem_de_preferencia(self):
        p = menu(("Estatuto dos Servidores", "es"), ("Servidores", "yy"), ("Servidores / Salários", "ss"),
                 ("Remuneração Agentes Públicos", "ag"), ("Servidores Temporários", "st"))
        self.assertEqual(inga.itens_do_menu(p), [BASE + "ab12cd34efssab", BASE + "ab12cd34efagab",
                                                 BASE + "ab12cd34efyyab"])

    def test_destinos_da_pagina_de_passagem_e_do_miolo(self):
        self.assertEqual(inga.destinos(passagem("http://45.225.146.100:8090/portaltransparencia/2/servidores")),
                         ["http://45.225.146.100:8090/portaltransparencia/2/servidores"])
        p = pagina_de_links("https://webapp1-assis.cidade360.cloud/pronimtb/index.asp?acao=4&amp;item=5",
                            "https://www.controlemunicipal.com.br/inga/sistema/arquivos/60/tabela.pdf")
        # sem o site do órgão (no rodapé), sem a Ingá e sem os arquivos
        self.assertEqual(inga.destinos(p, "https://assischateaubriand.pr.gov.br"),
                         ["https://webapp1-assis.cidade360.cloud/pronimtb/index.asp?acao=4&item=5"])
        self.assertEqual(inga.arquivos(p), ["https://www.controlemunicipal.com.br/inga/sistema/arquivos/60/tabela.pdf"])

    def test_robo_do_link(self):
        nome = lambda u: (inga.robo_do_link(u) or ("",))[0]
        self.assertEqual(nome("http://45.225.146.100:8090/portaltransparencia/2/servidores"), "elotech")
        self.assertEqual(nome("https://transparencia.betha.cloud/#/aWfQ==/consulta/24747"), "betha")
        self.assertEqual(nome("https://iguatupr.equiplano.com.br:7340/transparencia/srhRelacaoDeServidoresSalarios"),
                         "equiplano")
        self.assertEqual(nome("https://webapp1-assis.cidade360.cloud/pronimtb/index.asp?acao=4&item=5"), "cidade360")
        self.assertEqual(nome("http://portal.cammirador-pr.agilicloud.com.br/Cidadao/ConsultaServidores.aspx"), "agili")
        self.assertIsNone(inga.robo_do_link("http://186.224.65.91:7474/esportal/srhrelacaoservidores.list.logic"))


class TestColetar(unittest.TestCase):
    def setUp(self):
        inga.robo_do_link("https://x.betha.cloud")   # carrega a lista de robôs antes de trocar os módulos

    def _robos(self, **falsos):
        tabela = dict(inga._ROBOS)
        for empresa, robo in falsos.items():
            nome = {"outra:cidade360.cloud": "cidade360"}.get(empresa, empresa)
            tabela[empresa] = (nome, robo)
        return mock.patch.object(inga, "_ROBOS", tabela)

    def test_segue_o_menu_e_passa_ao_robo_da_empresa(self):
        cidade = "https://webapp1-assis.cidade360.cloud/pronimtb/index.asp?acao="
        http = HttpFalso({
            ORGAO["link"]: menu(("Servidores", "yy"), ("Servidores / Salários", "ss")),
            BASE + "ab12cd34efssab": pagina_de_links(),   # sem link: segue para o próximo item
            BASE + "ab12cd34efyyab": pagina_de_links(cidade + "10&item=9", cidade + "4&item=5"),
        })
        falso = RoboFalso([linha("ANA", "PREFEITO", "prefeito", empresa="cidade360")])
        with self._robos(**{"outra:cidade360.cloud": falso}):
            linhas, resumo = inga.coletar(ORGAO, 12, http)
        self.assertEqual(falso.links, [cidade + "10&item=9"])   # o mesmo portal só uma vez
        self.assertEqual([(li.nome, li.empresa) for li in linhas], [("ANA", "inga-digital")])
        self.assertEqual(resumo["consulta"], "cidade360: " + cidade + "10&item=9")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_sem_eleitos_tenta_o_proximo_sistema(self):
        a = "https://transparencia.betha.cloud/#/AAA==/consulta/1"
        b = "https://iguatupr.equiplano.com.br:7340/transparencia/srhRelacaoDeServidoresSalarios"
        http = HttpFalso({ORGAO["link"]: menu(("Servidores", "yy")), BASE + "ab12cd34efyyab": pagina_de_links(a, b)})
        vazio, cheio = RoboFalso([]), RoboFalso([linha("BETO", "VEREADOR", "vereador")])
        with self._robos(betha=vazio, equiplano=cheio):
            linhas, resumo = inga.coletar(ORGAO, 12, http)
        self.assertEqual((vazio.links, cheio.links), ([a], [b]))
        self.assertEqual(len(linhas), 1)
        self.assertTrue(resumo["consulta"].startswith("equiplano: "))

    def test_elotech_no_servidor_do_orgao_mantem_http(self):
        link = "http://45.225.146.100:8090/portaltransparencia/2/servidores"
        http = HttpFalso({ORGAO["link"]: menu(("Servidores / Salários", "43")), BASE + "ab12cd34ef43ab": passagem(link)})

        class EloFalso(RoboFalso):
            class Elotech:
                def __init__(self, base):
                    EloFalso.base = base

        elo = EloFalso([linha("CAIO", "VEREADOR", "vereador", fonte="https://45.225.146.100:8090/portaltransparencia/2/servidores")])
        with self._robos(elotech=elo):
            linhas, _ = inga.coletar({**ORGAO, "orgao": "camara"}, 12, http)
        self.assertEqual(EloFalso.base, "http://45.225.146.100:8090")
        self.assertEqual(linhas[0].fonte, link)

    def test_so_arquivos_e_sem_consulta(self):
        http = HttpFalso({ORGAO["link"]: menu(("Remuneração Agentes Públicos", "ag")),
                          BASE + "ab12cd34efagab": pagina_de_links("https://www.controlemunicipal.com.br/a/b.pdf")})
        with self.assertRaisesRegex(SemConsulta, "só tem arquivos"):
            inga.coletar(ORGAO, 12, http)

    def test_sistema_sem_robo_e_sem_consulta(self):
        http = HttpFalso({ORGAO["link"]: menu(("Servidores", "yy")),
                          BASE + "ab12cd34efyyab": pagina_de_links("http://186.224.65.91:7474/esportal/x.logic")})
        with self.assertRaisesRegex(SemConsulta, "sem robô: 186.224.65.91:7474"):
            inga.coletar(ORGAO, 12, http)

    def test_menu_sem_pessoal(self):
        http = HttpFalso({ORGAO["link"]: menu(("Licitações", "li"))})
        with self.assertRaisesRegex(SemConsulta, "não tem item"):
            inga.coletar(ORGAO, 12, http)

    def test_erro_de_rede_do_destino_vira_erro(self):
        a = "https://transparencia.betha.cloud/#/AAA==/consulta/1"
        http = HttpFalso({ORGAO["link"]: menu(("Servidores", "yy")), BASE + "ab12cd34efyyab": pagina_de_links(a)})
        with self._robos(betha=RoboFalso(erro=ConnectionError("fora do ar"))):
            with self.assertRaisesRegex(ConnectionError, "fora do ar"):
                inga.coletar(ORGAO, 12, http)

    def test_portal_da_inga_fora_do_ar(self):
        with self.assertRaises(ConnectionError):
            inga.coletar(ORGAO, 12, HttpFalso({}))


if __name__ == "__main__":
    unittest.main()
