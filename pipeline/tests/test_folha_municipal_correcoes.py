import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline.folha_municipal import mapa


class TestCorrecoes(unittest.TestCase):
    def test_troca_so_o_orgao_listado(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "correcoes.csv"
            c.write_text("ibge,uf,municipio,orgao,empresa,link,motivo,data\n"
                         "123,MA,X,camara,outra:nova,https://nova/,teste,2026-12-05\n", encoding="utf-8")
            orgaos = [{"ibge": 123, "orgao": "camara", "empresa": "velha", "link": "https://velha/", "como": "endereço"},
                      {"ibge": 123, "orgao": "prefeitura", "empresa": "velha", "link": "https://velha/", "como": "endereço"}]
            self.assertEqual(mapa.aplicar_correcoes(orgaos, c), 1)
            self.assertEqual(orgaos[0]["empresa"], "outra:nova")
            self.assertEqual(orgaos[0]["como"], "correção")
            self.assertEqual(orgaos[1]["empresa"], "velha")

    def test_orgao_fora_do_mapa_entra(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "correcoes.csv"
            c.write_text("ibge,uf,municipio,orgao,empresa,link,motivo,data\n"
                         "123,BA,X,camara,fator,https://x.ba.leg.br/,PNTP não avaliou,2026-12-05\n"
                         "456,RS,Y,camara,site-camara,https://y.rs.leg.br/,PNTP não avaliou,2026-12-05\n",
                         encoding="utf-8")
            orgaos = [{"ibge": 123, "orgao": "prefeitura", "empresa": "fator", "link": "https://p/", "uf": "BA"}]
            self.assertEqual(mapa.aplicar_correcoes(orgaos, c, ufs={"BA"}), 1)
            self.assertEqual(len(orgaos), 2)
            novo = orgaos[1]
            self.assertEqual((novo["uf"], novo["municipio"], novo["orgao"], novo["empresa"], novo["como"]),
                             ("BA", "X", "camara", "fator", "correção"))
            self.assertEqual(set(novo), set(mapa.CAMPOS))
            self.assertEqual(mapa.aplicar_correcoes(orgaos, c), 2)  # todas as UFs: entra o de RS; o de BA já está
            self.assertEqual(len(orgaos), 3)

    def test_correcao_sem_ibge_nao_vale(self):
        # a chave ("", órgão) casaria com todos os órgãos sem código do país (foi o que trocou o link de três cidades)
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "correcoes.csv"
            c.write_text("ibge,uf,municipio,orgao,empresa,link,motivo,data\n"
                         ",RR,São Luiz,prefeitura,site-proprio,https://saoluiz.rr.gov.br/,teste,2026-12-05\n",
                         encoding="utf-8")
            orgaos = [{"ibge": "", "uf": "SE", "orgao": "prefeitura", "empresa": "agape", "link": "https://a/"}]
            self.assertEqual(mapa.aplicar_correcoes(orgaos, c), 0)
            self.assertEqual((len(orgaos), orgaos[0]["empresa"]), (1, "agape"))

    def test_nome_antigo_da_cidade_acha_o_codigo(self):
        ibge = {("RN", "AREZ"): (2401206, "Arez"), ("SE", "GRACCHO CARDOSO"): (2802601, "Graccho Cardoso")}
        self.assertEqual(mapa.codigo_ibge(ibge, "RN", "Arês"), (2401206, "Arez"))
        self.assertEqual(mapa.codigo_ibge(ibge, "SE", "Gracho Cardoso"), (2802601, "Graccho Cardoso"))
        self.assertEqual(mapa.codigo_ibge(ibge, "RN", "Arez"), (2401206, "Arez"))
        self.assertEqual(mapa.codigo_ibge(ibge, "RN", "Natal"), (None, "Natal"))

    def test_mesmo_orgao_duas_vezes_fica_um(self):
        a = {"ibge": 2401206, "orgao": "camara", "empresa": "site-proprio", "link": "https://a/"}
        b = {"ibge": 2401206, "orgao": "camara", "empresa": "top-solutions-rn", "link": "https://b/"}
        p = {"ibge": 2401206, "orgao": "prefeitura", "empresa": "sitesg1", "link": "https://p/"}
        s1 = {"ibge": None, "orgao": "camara", "empresa": "sem-link", "link": None}
        s2 = {"ibge": None, "orgao": "camara", "empresa": "sem-link", "link": None}
        self.assertEqual(mapa.juntar_repetidos([a, p, b, s1, s2]), [b, p, s1, s2])
        self.assertEqual(mapa.juntar_repetidos([b, a]), [b])

    def test_sem_arquivo_nao_troca_nada(self):
        self.assertEqual(mapa.aplicar_correcoes([{"ibge": 1, "orgao": "camara"}], Path("/nao/existe.csv")), 0)


if __name__ == "__main__":
    unittest.main()
