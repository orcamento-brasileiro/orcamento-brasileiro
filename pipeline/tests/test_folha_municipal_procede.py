"""Testes do robô da Procede, sem rede: o item de folha da página de transparência e a passagem a outros robôs.

    uv run -q python -m unittest tests.test_folha_municipal_procede
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import procede

CAMARA = {"ibge": "2903003", "uf": "BA", "municipio": "Barra do Mendes", "orgao": "camara",
          "empresa": "outra:procede.org", "link": "https://cmbarradomendes.ba.gov.br/transparencia/servidores/",
          "site": "https://cmbarradomendes.ba.gov.br/"}
FATOR = "https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cm_barradomendes"


class Pagina:
    def __init__(self, paginas: dict):
        self.paginas, self.pedidos = paginas, []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if url not in self.paginas:
            raise ConnectionError(f"{url}: 404")
        return self.paginas[url]


def linha(nome, cargo, mandato, empresa="fator"):
    return Linha(ibge=2903003, uf="BA", municipio="Barra do Mendes", orgao="camara", empresa=empresa,
                 mandato=mandato, nome=nome, cargo=cargo, competencia="2026-10", bruto=9389.15, liquido=4000.0,
                 situacao="", fonte=FATOR, coletado_em="2026-12-06")


TRANSP = f"""<nav><a href="/transparencia/servidores/">Servidores</a></nav>
<a href="https://transparencia.fatorsistemas.com.br/dados/estagiarios.php?id=x">Folha de Pagamento - Estagiários</a>
<a href="{FATOR}"><span>Folha de</span> Pagamento</a>
<a href="https://radarpublico.com.br/saae">Folha de Pagamento SAAE</a>"""


class TestItens(unittest.TestCase):
    def test_itens_de_folha_pula_estagiarios_e_saae(self):
        itens = procede.itens_de_folha(TRANSP, "https://cmbarradomendes.ba.gov.br")
        self.assertEqual([u for _, u in itens],
                         ["https://cmbarradomendes.ba.gov.br/transparencia/servidores/", FATOR])

    def test_sistema(self):
        self.assertEqual(procede.sistema(FATOR), "fator")
        self.assertEqual(procede.sistema("https://impublicacoes.org/transparencia131/folhapag.php?id=a"),
                         "impublicacoes")
        self.assertEqual(procede.sistema("https://portaldatransparencia.solarinfo.com.br/webrun5/form.jsp?sys=PTP"),
                         "webrun")
        self.assertEqual(procede.sistema("http://keepinformatica.com.br/portal/web/site/gasto-pessoal"), "keep")
        self.assertEqual(procede.sistema("https://outra.com.br/"), "")


class TestColetar(unittest.TestCase):
    def test_passa_ao_fator_e_fica_com_os_vereadores(self):
        s = Pagina({"https://cmbarradomendes.ba.gov.br/transparencia/": TRANSP,
                    "https://cmbarradomendes.ba.gov.br/transparencia/servidores/": "Nenhum servidor cadastrado."})
        chamado = {}

        def fator(orgao, meses):
            chamado.update(orgao)
            return ([linha("ANA", "VEREADOR (A)", "vereador"), linha("JOAO", "PREFEITO", "prefeito")],
                    {"consulta": "cm_barradomendes", "ultimo_mes": "2026-10", "meses_publicados": 1})

        linhas, resumo = procede.coletar(CAMARA, 12, s, {"fator": (fator, "Fator Sistemas")})
        self.assertEqual(chamado["link"], FATOR)
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("ANA", "procede")])
        self.assertIn("Fator Sistemas", resumo["consulta"])
        self.assertIn("1 linhas de mandato do outro órgão", resumo["consulta"])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_keep_pede_login(self):
        s = Pagina({"https://cmbarradomendes.ba.gov.br/transparencia/":
                    '<a href="http://keepinformatica.com.br/portal/web/site/gasto-pessoal">Folha de Pagamento</a>'})
        with self.assertRaisesRegex(SemConsulta, "Keep Informática.*login"):
            procede.coletar(CAMARA, 12, s, {})

    def test_pagina_propria_vazia(self):
        s = Pagina({"https://cmbarradomendes.ba.gov.br/transparencia/":
                    '<a href="/servidores/">Servidores (Folha de Pagamento)</a>',
                    "https://cmbarradomendes.ba.gov.br/servidores/": "<p>Nenhum servidor cadastrado.</p>"})
        with self.assertRaisesRegex(SemConsulta, "não tem servidor cadastrado"):
            procede.coletar(CAMARA, 12, s, {})

    def test_sem_item_de_folha(self):
        s = Pagina({"https://cmbarradomendes.ba.gov.br/transparencia/": '<a href="/licitacoes/">Licitações</a>'})
        with self.assertRaisesRegex(SemConsulta, "não tem item de folha"):
            procede.coletar(CAMARA, 12, s, {})

    def test_destino_sem_folha_vira_sem_consulta_com_o_nome(self):
        s = Pagina({"https://cmbarradomendes.ba.gov.br/transparencia/": TRANSP,
                    "https://cmbarradomendes.ba.gov.br/transparencia/servidores/": "Nenhum servidor cadastrado."})

        def fator(orgao, meses):
            raise SemConsulta("nenhuma folha")

        with self.assertRaisesRegex(SemConsulta, r"Fator Sistemas \(https://transparencia.fatorsistemas"):
            procede.coletar(CAMARA, 12, s, {"fator": (fator, "Fator Sistemas")})


if __name__ == "__main__":
    unittest.main()
