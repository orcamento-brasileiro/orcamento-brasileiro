"""Testes do robô da AirDoc (Bahia: a folha está no Transparência 131 do IM Publicações), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_airdoc
"""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import airdoc, impublicacoes

CAMARA = {"ibge": "2916708", "uf": "BA", "municipio": "Itarantim", "orgao": "camara",
          "empresa": "outra:airdoc.com.br", "link": "https://airdoc.com.br/PortalMunicipio/ba/cmitarantim"}
PREFEITURA = {"ibge": "2929057", "uf": "BA", "municipio": "São José do Jacuípe", "orgao": "prefeitura",
              "empresa": "outra:airdoc.com.br", "link": "https://airdoc.com.br/PortalMunicipio/ba/pmsjj"}


class SessaoFalsa:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def chamar(self, url, cabecalhos=None):
        self.pedidos.append(url)
        if url not in self.paginas:
            return 404, b""
        return 200, self.paginas[url]


def url(oid):
    return f"{impublicacoes.RAIZ}/folhapag_rh.php?id={oid}"


class TestAirdoc(unittest.TestCase):
    def test_candidatos(self):
        c = airdoc.candidatos(PREFEITURA)
        self.assertEqual(c[:3], ["ba_pm_sao_jose_jacuipe", "ba_pm_sao_jose_do_jacuipe", "ba_pm_saojosedojacuipe"])
        self.assertIn("pm_sao_jose_jacuipe", c)
        self.assertEqual(airdoc.candidatos(CAMARA)[0], "ba_cm_itarantim")

    def test_confere_pelo_nome_do_orgao(self):
        self.assertTrue(airdoc.confere("<td>C&Acirc;MARA</td><b>CÂMARA MUNICIPAL DE ITARANTIM</b>", CAMARA))
        self.assertFalse(airdoc.confere("<b>PREFEITURA MUNICIPAL DE ITARANTIM</b>", CAMARA))
        self.assertFalse(airdoc.confere("<b>CÂMARA MUNICIPAL DE ITARANTIMIRIM</b>", CAMARA))

    def test_acha_e_passa_ao_impublicacoes(self):
        s = SessaoFalsa({url("ba_cm_itarantim"): "<h1>CÂMARA MUNICIPAL DE ITARANTIM</h1>".encode("latin-1")})
        visto = {}

        def robo(orgao, meses):
            visto["link"] = orgao["link"]
            return [Linha(ibge=1, uf="BA", municipio="I", orgao="camara", empresa="impublicacoes", mandato="vereador",
                          nome="N", cargo="VEREADOR", competencia="2026-10", bruto=9901.91, liquido=1.0, situacao="",
                          fonte="f", coletado_em="d")], {"consulta": "t131"}

        with mock.patch.object(impublicacoes, "coletar", robo):
            linhas, resumo = airdoc.coletar(CAMARA, 12, s)
        self.assertEqual(visto["link"], url("ba_cm_itarantim"))
        self.assertEqual(linhas[0].empresa, "airdoc")
        self.assertIn("Transparência 131", resumo["consulta"])

    def test_pane_do_servidor_e_erro(self):
        pagina = '<h1>CÂMARA MUNICIPAL DE ITARANTIM</h1><script>alert("o Retorno da Busca deu : Access violation at address")'
        with self.assertRaises(ConnectionError):
            airdoc.coletar(CAMARA, 12, SessaoFalsa({url("ba_cm_itarantim"): pagina.encode()}))

    def test_nao_achado(self):
        with self.assertRaisesRegex(SemConsulta, "não foi achado"):
            airdoc.coletar(CAMARA, 12, SessaoFalsa({url("ba_cm_itarantim"): b"<h1>OUTRO ORGAO</h1>"}))


if __name__ == "__main__":
    unittest.main()
