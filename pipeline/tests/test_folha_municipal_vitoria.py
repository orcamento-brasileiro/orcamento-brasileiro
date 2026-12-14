"""Robô da Prefeitura de Vitória/ES (TransparenciaWeb atrás do F5 TSPD), sem rede."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import vitoria as vt

LINK = "https://transparencia.vitoria.es.gov.br/Pessoal.Servidor.aspx"
PAGINA = LINK + "?municipioId=1&ctbUnidadeGestoraId=6&exercicio=2026&periodicidade=Mensal&periodo=tpNovembro"
ORGAO = {"uf": "ES", "municipio": "Vitória", "orgao": "prefeitura", "ibge": "3205309", "link": LINK}
ELEITOS = [("PREFEITO", "LORENZO SILVA DE PAZOLINI"), ("VICE-PREFEITO", "CRISTHINE SAMORINI"),
           ("VEREADOR", "FULANO DE TAL")]


def servidor(nome, cargo, bruto, liquido, quadro="Comissionado"):
    return {"ServidorNome": nome, "CargoNome": cargo, "QuadroNome": quadro, "RemuneracaoBruta": bruto,
            "RemuneracaoLiquida": liquido, "Matricula": "1", "CPF": "000.000.000-00"}


class PortalFalso:
    def __init__(self, folhas):
        self.folhas = folhas
        self.api = "https://wstransparencia.vitoria.es.gov.br/api"
        self.pagina_url = PAGINA
        self.pedidos = []

    def da_mes(self, ano, mes):
        self.pedidos.append((ano, mes))
        return self.folhas.get((ano, mes))


class TestVitoria(unittest.TestCase):
    def test_pega_prefeito_e_vice_e_pula_mes_vazio(self):
        folhas = {
            (2026, 12): [],
            (2026, 11): [servidor("LORENZO SILVA DE PAZOLINI", "PREFEITO", 19217.12, 12264.09),
                         servidor("CRISTHINE SAMORINI", "VICE PREFEITO", 16676.6, 12361.46),
                         servidor("FULANO DE TAL", "VEREADOR", 15000.0, 11000.0),
                         servidor("BELTRANO", "AGENTE ADMINISTRATIVO", 2315.25, 1991.11)],
            (2026, 10): [servidor("LORENZO SILVA DE PAZOLINI", "PREFEITO", 19217.12, 12264.09)],
        }
        p = PortalFalso(folhas)
        with mock.patch.object(vt, "eleitos_2024", return_value=ELEITOS):
            linhas, resumo = vt.coletar(ORGAO, 2, portal=p, hoje=date(2026, 12, 14))
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.cargo, x.bruto, x.liquido, x.situacao)
                          for x in linhas],
                         [("2026-11", "prefeito", "LORENZO SILVA DE PAZOLINI", "PREFEITO", 19217.12, 12264.09,
                           "Comissionado"),
                          ("2026-11", "vice-prefeito", "CRISTHINE SAMORINI", "VICE PREFEITO", 16676.6, 12361.46,
                           "Comissionado"),
                          ("2026-10", "prefeito", "LORENZO SILVA DE PAZOLINI", "PREFEITO", 19217.12, 12264.09,
                           "Comissionado")])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(resumo["consulta"], "https://wstransparencia.vitoria.es.gov.br/api")
        self.assertEqual(p.pedidos[:3], [(2026, 12), (2026, 11), (2026, 10)])
        self.assertIn("periodo=tpNovembro", linhas[0].fonte)
        self.assertTrue(all(x.empresa == "vitoria" for x in linhas))

    def test_vice_que_assume_vira_prefeito_pelo_cargo_do_mes(self):
        """Cristhine Samorini, vice eleita: 03/2026 vice, 04/2026 secretária (vale o TSE), 05/2026 em diante prefeita."""
        folhas = {(2026, 11): [servidor("CRISTHINE SAMORINI", "PREFEITO", 19217.12, 14176.91, "CARGO ELETIVO")],
                  (2026, 4): [servidor("CRISTHINE SAMORINI",
                                       "Secretário Municipal de Desenvolvimento da Cidade e Habitação",
                                       20824.98, 13949.36, "CARGO ELETIVO")],
                  (2026, 3): [servidor("CRISTHINE SAMORINI", "VICE PREFEITO", 16676.6, 12335.04, "CARGO ELETIVO")]}
        folhas |= {(2026, m): [servidor("BELTRANO", "AGENTE ADMINISTRATIVO", 2315.25, 1991.11)] for m in range(5, 11)}
        with mock.patch.object(vt, "eleitos_2024", return_value=ELEITOS):
            linhas, _ = vt.coletar(ORGAO, 9, portal=PortalFalso(folhas), hoje=date(2026, 12, 14))
        self.assertEqual([(x.competencia, x.mandato, x.cargo, x.bruto) for x in linhas],
                         [("2026-11", "prefeito", "PREFEITO", 19217.12),
                          ("2026-04", "vice-prefeito",
                           "Secretário Municipal de Desenvolvimento da Cidade e Habitação", 20824.98),
                          ("2026-03", "vice-prefeito", "VICE PREFEITO", 16676.6)])

    def test_escolhe_a_linha_do_mandato_quando_o_nome_se_repete(self):
        folhas = {(2026, 11): [
            servidor("CRISTHINE SAMORINI", "SECRETÁRIO MUNICIPAL", 20824.98, 13949.36),
            servidor("CRISTHINE SAMORINI", "VICE PREFEITO", 16676.6, 12361.46)]}
        with mock.patch.object(vt, "eleitos_2024", return_value=ELEITOS):
            linhas, _ = vt.coletar(ORGAO, 1, portal=PortalFalso(folhas), hoje=date(2026, 12, 14))
        self.assertEqual([(x.cargo, x.bruto) for x in linhas], [("VICE PREFEITO", 16676.6)])

    def test_sem_folha_publicada_e_sem_consulta(self):
        with mock.patch.object(vt, "eleitos_2024", return_value=ELEITOS):
            with self.assertRaises(SemConsulta):
                vt.coletar(ORGAO, 1, portal=PortalFalso({}), hoje=date(2026, 12, 14))

    def test_so_prefeitura(self):
        with self.assertRaises(SemConsulta):
            vt.coletar({**ORGAO, "orgao": "camara"}, 1, portal=PortalFalso({}))

    def test_ler_api(self):
        pagina = ('<input type="hidden" name="ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$hfUrlAPI" '
                  'id="ctl00_ctl00_ContentPlaceHolder1_ContentPlaceHolder1_hfUrlAPI" '
                  'value="https://wstransparencia.vitoria.es.gov.br/api" />')
        self.assertEqual(vt.ler_api(pagina), "https://wstransparencia.vitoria.es.gov.br/api")
        self.assertIsNone(vt.ler_api("<html></html>"))

    def test_url_do_mes(self):
        u = vt.url_do_mes(PAGINA, 2025, 12)
        self.assertIn("exercicio=2025", u)
        self.assertIn("periodo=tpDezembro", u)
        self.assertIn("ctbUnidadeGestoraId=6", u)


if __name__ == "__main__":
    unittest.main()
