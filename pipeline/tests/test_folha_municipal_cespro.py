"""Testes do robô dos órgãos da Cespro, sem rede: o sistema achado no site e os motivos de quem fica de fora.

    uv run -q python -m unittest tests.test_folha_municipal_cespro
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import cespro

CAMARA = {"ibge": "4309902", "uf": "RS", "municipio": "Ibiraiaras", "orgao": "camara",
          "empresa": "outra:cespro.com.br",
          "link": "https://www.ibiraiaras.rs.leg.br/lei-de-acesso-a-informacao/portal-transparencia/",
          "site": "https://www.ibiraiaras.rs.leg.br/"}
PRONIM = "https://webapp1-ibiraiaras.cidade360.cloud/pronimtb_cm"


class Sessao:
    def __init__(self, paginas: dict, status: dict | None = None):
        self.paginas, self.status = paginas, status or {}

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(f"{url}: 404")
        return self.paginas[url]

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        return self.status.get(url, 200), "", b"{}"


def linha(nome, mandato):
    return Linha(ibge=4309902, uf="RS", municipio="Ibiraiaras", orgao="camara", empresa="cidade360", mandato=mandato,
                 nome=nome, cargo=mandato.upper(), competencia="2026-11", bruto=4008.96, liquido=2296.7, situacao="",
                 fonte=PRONIM, coletado_em="2026-12-06")


class TestSistema(unittest.TestCase):
    def test_sistema(self):
        self.assertEqual(cespro.sistema(PRONIM), "cidade360")
        self.assertEqual(cespro.sistema("http://multi24h.lindolfocollor.rs.gov.br/multi24/sistemas/transparencia/"
                                        "?entidade=1"), "multi24h")
        self.assertEqual(cespro.sistema("https://grp.candelaria.rs.gov.br/transparencia/camara/#/"), "thema")
        self.assertEqual(cespro.sistema("https://portal.chapada.rs.gov.br/TransparenciaJavaEnvironmentCM/"
                                        "com.tche.transparencia.wfolha"), "tche")
        self.assertIsNone(cespro.sistema("https://charqueadas.rs.leg.br/servidores"))


class TestColetar(unittest.TestCase):
    def test_endereco_escrito_como_texto_vai_ao_cidade360(self):
        s = Sessao({CAMARA["link"]: f"<p>Acesse: {PRONIM}</p>", CAMARA["site"]: "<a href='/'>Início</a>"})
        chamado = {}

        def c360(orgao, meses):
            chamado.update(orgao)
            return [linha("LECIR", "vereador"), linha("ZE", "prefeito")], {"consulta": "CÂMARA", "ultimo_mes": "2026-11"}

        out, resumo = cespro.coletar(CAMARA, 12, s, {"cidade360": (c360, "Pronim TB (cidade360)")})
        self.assertEqual(chamado["link"], PRONIM)
        self.assertEqual([(x.nome, x.empresa) for x in out], [("LECIR", "cespro")])
        self.assertIn("Pronim TB (cidade360)", resumo["consulta"])

    def test_thema_com_500_e_erro(self):
        org = {**CAMARA, "link": "https://grp.candelaria.rs.gov.br/transparencia/camara/#/",
               "site": "https://candelaria.rs.leg.br/"}
        api = "https://grp.candelaria.rs.gov.br" + cespro.THEMA_API
        s = Sessao({"https://candelaria.rs.leg.br/": "<html></html>"}, {api: 500})
        with self.assertRaisesRegex(ConnectionError, "responde 500"):
            cespro.coletar(org, 12, s, {})
        s = Sessao({"https://candelaria.rs.leg.br/": "<html></html>"})
        with self.assertRaisesRegex(SemConsulta, "GRP da Thema"):
            cespro.coletar(org, 12, s, {})

    def test_tche_sem_robo(self):
        org = {**CAMARA, "link": "https://camarachapada.rs.gov.br/pt-br", "site": "https://camarachapada.rs.gov.br/"}
        s = Sessao({org["link"]: '<a href="https://portal.chapada.rs.gov.br/TransparenciaJavaEnvironmentCM/'
                                 'com.tche.transparencia.wtransparencia">Portal da Transparência</a>',
                    org["site"]: ""})
        with self.assertRaisesRegex(SemConsulta, "Tche"):
            cespro.coletar(org, 12, s, {})

    def test_sem_link(self):
        s = Sessao({CAMARA["link"]: '<a href="/servidores">Servidores</a>', CAMARA["site"]: ""})
        with self.assertRaisesRegex(SemConsulta, "não tem link"):
            cespro.coletar(CAMARA, 12, s, {})

    def test_site_fora_do_ar_e_erro(self):
        with self.assertRaises(ConnectionError):
            cespro.coletar(CAMARA, 12, Sessao({}), {})

    def test_multi24h_tenta_o_outro_esquema(self):
        vistos = []

        def m24(orgao, meses):
            vistos.append(orgao["link"])
            if orgao["link"].startswith("https://"):
                raise ConnectionError("CERTIFICATE_VERIFY_FAILED")
            return [], {"consulta": "ok"}

        org = {**CAMARA, "link": "https://multi24.pousonovo.rs.gov.br/multi24/sistemas/transparencia/?entidade=1"}
        self.assertEqual(cespro._multi24h(org, 12, m24), ([], {"consulta": "ok"}))
        self.assertEqual(vistos[1], "http://multi24.pousonovo.rs.gov.br/multi24/sistemas/transparencia/?entidade=1")


if __name__ == "__main__":
    unittest.main()
