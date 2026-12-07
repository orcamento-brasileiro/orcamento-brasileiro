"""Testes do robô do Sispublic (sites do RN que mandam a folha para o portal de outra empresa), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_sispublic
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import sispublic, topsolutions, governotransparente

CAMARA = {"ibge": "2401404", "uf": "RN", "municipio": "Baía Formosa", "orgao": "camara", "empresa": "sispublic",
          "link": "https://baiaformosa.rn.leg.br/portal-da-transparencia/?a=16&t=folha"}
SITE = """<iframe id="iframe-page"></iframe><script src="https://sispublic.com/site/site.js"></script>
<script>
    const usu = 'U+1/a';
    const info = 'I=';
    const grupo = 'G+2=';
    initializeIframe(grupo, usu, info);
</script>"""
PORTAL_URL = sispublic.endereco_portal({"grupo": "G+2=", "usu": "U+1/a", "info": "I="})
PORTAL = """
<a href="#" onclick="iframes_novo(this, 'ID1', 'U2', 'G+2=', '5.1', 'SUB', 'I='); activateTab('conteudo');">
  <svg></svg> Folha de Pagamento</a>
<a href="#" onclick="iframes_novo(this, 'ID2', 'U2', 'G+2=', '2.1', 'SUB2', 'I='); activateTab('conteudo');">
  Convênios - Acordos S/ Recursos Financeiros</a>
<a href="#" onclick="iframes_novo(this, 'ID3', 'U2', 'G+2=', '5.2', 'SUB', 'I='); activateTab('conteudo');">
  Servidores Inativos</a>
"""
PAINEL = """<a href="#" onclick="abrirLink(this, 'https://cmbaiaformosarn.transparencia.topsolutionsrn.com.br/padrao-remuneratorio', 0);">Padrão</a>
<a href="#" onclick="abrirLink(this, 'https://cmbaiaformosarn.transparencia.topsolutionsrn.com.br/servidores', 0);">Folha</a>
<a href="#" onclick="abrirLink(this, 'pastass.php?usu=X&amp;raiz=Y', 0);">Arquivos</a>
<a href="#" onclick="abrirLink(this, 'https://folha.governotransparente.com.br/240140402/foff', 0);">GT</a>"""


def painel_url(id_):
    return sispublic.PAINEL + "?" + urllib.parse.urlencode(
        {"grupo": "G+2=", "usu": "U2", "id": id_, "subgrupo": "SUB", "info": "I=", "restrito": "0", "b": ""})


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if url not in self.paginas:
            raise ConnectionError(f"{url}: 404")
        return self.paginas[url]


def linha(mandato="vereador", empresa="x"):
    return Linha(ibge=1, uf="RN", municipio="B", orgao="camara", empresa=empresa, mandato=mandato, nome="N",
                 cargo="VEREADOR", competencia="2026-10", bruto=6800.0, liquido=5365.67, situacao="", fonte="f",
                 coletado_em="d")


class TestSispublic(unittest.TestCase):
    def test_chaves_do_script_e_do_iframe(self):
        self.assertEqual(sispublic.chaves(SITE), {"grupo": "G+2=", "usu": "U+1/a", "info": "I="})
        iframe = ('<iframe src="https://sispublic.com/site/portal/?grupo=Q%2F7N%3D&#038;usu=8nH%2B&#038;'
                  'info=6h3%3D&#038;a=13"></iframe>')
        self.assertEqual(sispublic.chaves(iframe), {"grupo": "Q/7N=", "usu": "8nH+", "info": "6h3="})
        self.assertIsNone(sispublic.chaves("<html>sem portal</html>"))

    def test_itens_da_folha(self):
        itens = sispublic.itens_folha(PORTAL)
        self.assertEqual([t for t, _ in itens], ["Folha de Pagamento"])
        self.assertEqual(itens[0][1]["id"], "ID1")

    def test_destinos_e_alvos(self):
        urls = [u for u in sispublic.destinos(PAINEL) if "pastass" not in u]
        alvos = sispublic.alvos(urls)
        # um endereço só por host da Top Solutions, e ela antes do Governo Transparente
        self.assertEqual([n for _, _, n in alvos], ["Top Solutions", "Governo Transparente"])

    def test_link_do_portal_direto(self):
        s = SessaoFalsa({})
        self.assertEqual(sispublic.portal_do_link(s, PORTAL_URL), PORTAL_URL)
        self.assertEqual(s.pedidos, [])

    def test_repassa_e_pula_destino_sem_eleitos(self):
        s = SessaoFalsa({CAMARA["link"]: SITE, PORTAL_URL: PORTAL, painel_url("ID1"): PAINEL})
        vistos = []

        def ts(orgao, meses):
            vistos.append(orgao["link"])
            return [], {"consulta": "ts"}   # folha sem eleitos

        def gt(orgao, meses):
            vistos.append(orgao["link"])
            return [linha()], {"consulta": "gt"}

        with mock.patch.object(topsolutions, "coletar", ts), mock.patch.object(governotransparente, "coletar", gt):
            linhas, resumo = sispublic.coletar(CAMARA, 12, s)
        self.assertEqual(len(vistos), 2)
        self.assertEqual(linhas[0].empresa, "sispublic")
        self.assertIn("Governo Transparente", resumo["consulta"])

    def test_so_pastas_e_sem_consulta(self):
        painel = """<a onclick="abrirLink(this, 'pastass.php?usu=X&amp;raiz=Y', 0);">x</a>"""
        s = SessaoFalsa({CAMARA["link"]: SITE, PORTAL_URL: PORTAL, painel_url("ID1"): painel})
        with self.assertRaises(SemConsulta) as e:
            sispublic.coletar(CAMARA, 12, s)
        self.assertIn("pasta de arquivos", str(e.exception))

    def test_folha_resumida_do_sispublic(self):
        link = ("https://sispublic.com/transparencia/folha_pagamento/resumido.php?usu=A%2B&info1=B&info2=C&cli=1"
                "&limpo=1&lista=1&efetivos=1")
        base = sispublic.base_resumido(link)
        self.assertNotIn("efetivos", base)
        pagina = 'const mesesPorAno={"2026":{"10":10,"9":9}};'
        csv_ = ("﻿Exercicio;Mes;Nome;Matricula;\"CPF mascarado\";Orgao;Vinculo;Cargo;Lancamentos;"
                "\"Remuneracao bruta\";\"Descontos obrigatorios\";\"Apos descontos obrigatorios\"\r\n"
                "2026;10;\"JOSE DA SILVA\";1;***.111.111-**;GABINETE;Eletivo;PREFEITO;1;20000,00;5000,00;15000,00\r\n"
                "2026;10;\"MARIA\";2;***.222.222-**;SAUDE;Efetivo;MOTORISTA;1;2000,00;100,00;1900,00\r\n")
        s = SessaoFalsa({base: pagina, f"{base}&exportar=csv&exercicio=2026&mes=10": csv_,
                         f"{base}&exportar=csv&exercicio=2026&mes=9": csv_.replace(";10;", ";09;")})
        pref = {**CAMARA, "orgao": "prefeitura", "link": link}
        with mock.patch("orcamento_pipeline.folha_municipal.robos._mensal.date") as d:
            d.today.return_value = date(2026, 12, 6)
            linhas, resumo = sispublic.coletar(pref, 12, s)
        self.assertEqual([(x.competencia, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "PREFEITO", 20000.0, 15000.0), ("2026-09", "PREFEITO", 20000.0, 15000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertNotIn("CPF", repr(linhas))


if __name__ == "__main__":
    unittest.main()
