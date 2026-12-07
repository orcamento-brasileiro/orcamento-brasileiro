"""Testes do robô da Fator Sistemas (folha_municipal/robos/fator.py), sem rede: respostas falsas do portal.

    uv run -q python -m unittest tests.test_folha_municipal_fator
"""

from __future__ import annotations

import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fator


def tela(nome: str) -> str:
    """A tela folhapag.php: o nome do órgão e a lista de regimes (como o portal escreve)."""
    return (f'<form><input type="hidden" name="nm_entidade" id="nm_entidade" value="{nome}"/>'
            '<select name="regime" class="regime" id="regime"><option value="-1">Todos</option>'
            '<option value="1">1 - 1 - Efetivo</option><option value="3">3 - 3 - Cargo em Comissão</option>'
            '<option value="6">6 - 6 - Agente Político</option></select>'
            "<select name=\"mes\" id=\"mes\"><option value='12'>Dezembro</option></select></form>")


NAO_ACHADA = "<html>Pagina nao encontrada erro! OPS!</html>"


def tabela(linhas: list[tuple]) -> str:
    """A tabela de carregaFolha.php, com o </th sem fechar no fim do cabeçalho, como no portal."""
    cab = ("<table><thead><tr><th data-column-id='matricula'>Matrícula</th><th>Nome</th><th>Cargo / Função</th>"
           "<th>Dt. Admissão</th><th>Dt. Deslig.</th><th>Regime</th><th>Lotação</th><th>C. Horária</th>"
           "<th>Valor Base</th><th>Provento</th><th>Desconto</th><th>IRRF/INSS</th><th>Liquido</th\n </tr>"
           "</thead><tbody>")
    corpo = ""
    for mat, nome, cargo, deslig, regime, prov, liq in linhas:
        corpo += (f"<tr><td>{mat}</td><td>{nome} </td><td>{cargo}&nbsp;</td><td>01/01/2025&nbsp;</td>"
                  f"<td>{deslig}&nbsp;</td><td>{regime}&nbsp;</td><td title='X'>SEDE&nbsp;</td><td>40&nbsp;</td>"
                  f"<td style='x'>0,00&nbsp;</td><td style='x'>{prov}&nbsp;</td><td>1,00&nbsp;</td><td>1,00</td>"
                  f"<td style='x'>{liq}</td></tr>")
    return cab + corpo + "</tbody></table>"


PREFEITO = ("1", "FULANO DE TAL", "PREFEITO  /    ", "", "Agente Político", "22.000,00", "7.342,38")
VICE_SECRETARIO = ("2", "BELTRANA", "SECRETARIO(A) MUN. DE SAUDE  /  VICE-PREFEITO", "", "Agente Político",
                   "11.000,00", "6.637,04")
SECRETARIO = ("3", "CICLANO", "SECRETARIO(A) MUN. DE EDUCACAO  /    ", "", "Agente Político", "6.800,00", "5.317,68")
VIGIA = ("4", "FULANO DE TAL", "VIGIA  /  VIGIA", "", "Efetivo", "2.584,78", "2.376,47")
ASSESSOR = ("5", "ASSESSOR DO PREFEITO", "CHEFE DE GABINETE DO PREFEITO  /", "", "Cargo em Comissão", "4.000,00",
            "3.500,00")


class FatorFalso(fator.Fator):
    """Responde como o portal: um dicionário {código: nome} e a folha de cada (ano, mês) e regime."""

    def __init__(self, orgaos: dict[str, str], folhas: dict[tuple[int, int], list[tuple]], sites=None):
        super().__init__(http=None)
        self.orgaos, self.folhas, self.sites, self.pedidos = orgaos, folhas, sites or {}, []

    def pagina(self, url):
        self.pedidos.append(url)
        if url in self.sites:
            return self.sites[url]
        if m := re.search(r"folhapag\.php\?id=(\w+)", url):
            return tela(self.orgaos[m.group(1)]) if m.group(1) in self.orgaos else NAO_ACHADA
        m = re.search(r"carregaFolha\.php\?id=(\w+)&mes=(\d+)&ano=(\d+)&regime=(-?\d+)", url)
        if m and m.group(1) in self.orgaos:
            linhas = self.folhas.get((int(m.group(3)), int(m.group(2))), [])
            regime = {"6": "Agente Político", "1": "Efetivo", "3": "Cargo em Comissão"}.get(m.group(4))
            return tabela([x for x in linhas if regime is None or x[4] == regime])
        if m:
            return tabela([])
        raise ConnectionError(f"404 {url}")


ABARE = {"uf": "BA", "municipio": "Abaré", "orgao": "prefeitura", "ibge": "2900207",
         "link": "https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_abare"}


class LerTabela(unittest.TestCase):
    def test_cabecalho_e_linhas(self):
        t = fator.ler_tabela(tabela([PREFEITO, VIGIA]))
        self.assertEqual(len(t), 2)
        self.assertEqual(t[0]["NOME"], "FULANO DE TAL")
        self.assertEqual(t[0]["LIQUIDO"], "7.342,38")
        self.assertEqual(t[1]["REGIME"], "Efetivo")

    def test_tabela_vazia(self):
        self.assertEqual(fator.ler_tabela(tabela([])), [])
        self.assertEqual(fator.ler_tabela(NAO_ACHADA), [])


class CargoEMandato(unittest.TestCase):
    def test_casos(self):
        casos = {
            ("PREFEITO  /    ", "Agente Político"): ("PREFEITO", "prefeito"),
            ("VEREADOR  /  VEREADOR", "Agente Político"): ("VEREADOR", "vereador"),
            ("PRESIDENTE DA CAMARA  /  PRESIDENTE DA CAMARA", "Agente Político"): ("PRESIDENTE DA CAMARA", "vereador"),
            ("SECRETARIO(A) MUN. DE SAUDE  /  VICE-PREFEITO", "Agente Político"):
                ("SECRETARIO(A) MUN. DE SAUDE / VICE-PREFEITO", "vice-prefeito"),
            ("ATENDENTE DE CLASSE 40H - LEI 486/10  /  PREFEITO - LEI 663/2024", "Agente Político"):
                ("ATENDENTE DE CLASSE 40H - LEI 486/10 / PREFEITO - LEI 663/2024", "prefeito"),
            ("VICE-PREFEITO - LEI 663/2024  /  ", "Agente Político"): ("VICE-PREFEITO - LEI 663/2024", "vice-prefeito"),
            # a função só conta para agente político
            ("ZELADOR  /  VEREADOR", "Efetivo"): ("ZELADOR / VEREADOR", None),
            ("SECRETARIO(A) MUN. DE EDUCACAO  /    ", "Agente Político"): ("SECRETARIO(A) MUN. DE EDUCACAO", None),
            ("CHEFE DE GABINETE DO PREFEITO  /", "Cargo em Comissão"): ("CHEFE DE GABINETE DO PREFEITO", None),
        }
        for (cargo, regime), esperado in casos.items():
            self.assertEqual(fator.cargo_e_mandato(cargo, regime), esperado, cargo)


class Codigos(unittest.TestCase):
    def test_do_link(self):
        self.assertEqual(fator.codigos_do_link(ABARE["link"]), ["pm_abare"])
        self.assertEqual(fator.codigos_do_link("ttps://transparencia.fatorsistemas.com.br/dados/despesa.php?"
                                               "id=cm_itubera&pagamento#"), ["cm_itubera"])
        self.assertEqual(fator.codigos_do_link("https://transparencia.fatorsistemas.com.br/?id=pm_canapolis#"),
                         ["pm_canapolis"])
        self.assertEqual(fator.codigos_do_link("https://www.banzae.ba.gov.br/pagina/43/folha-de-pagamento"), [])

    def test_da_pagina(self):
        h = ('<a href="https://transparencia.fatorsistemas.com.br/dados/despesa.php?id=cm_ibicoara&#038;empenho#">'
             '<a href="https://www.fatorsistemas.com.br/fatorrh/index.php?pm=pmeuclidesdacunha">')
        self.assertEqual(fator.codigos_da_pagina(h), ["cm_ibicoara", "pm_euclidesdacunha", "pmeuclidesdacunha"])
        self.assertEqual(fator.codigos_da_pagina('<a href="https://fatorrh.fatorsistemas.com.br?pm=pmvereda">'),
                         ["pm_vereda", "pmvereda"])

    def test_confere(self):
        self.assertTrue(fator.confere("PREFEITURA MUNICIPAL DE ABARÉ", ABARE))
        self.assertFalse(fator.confere("CÂMARA MUNICIPAL DE ABARÉ", ABARE))
        self.assertFalse(fator.confere("PREFEITURA MUNICIPAL DE ARACI", ABARE))
        self.assertTrue(fator.confere("CÂMARA MUNICIPAL DE VARZEA DO ROÇA",
                                      {"municipio": "Várzea da Roça", "orgao": "camara"}))
        self.assertTrue(fator.confere("PREFEITURA MUNICIPAL DE VARZEA DA ROÇA",
                                      {"municipio": "Várzea da Roça", "orgao": "prefeitura"}))


class Coletar(unittest.TestCase):
    HOJE = date(2026, 12, 4)

    def test_prefeitura(self):
        folhas = {(2026, 10): [PREFEITO, VICE_SECRETARIO, SECRETARIO, VIGIA, ASSESSOR],
                  (2026, 9): [PREFEITO, VICE_SECRETARIO, VIGIA],
                  # agosto sem folha publicada; julho sim
                  (2026, 7): [PREFEITO, VIGIA]}
        f = FatorFalso({"pm_abare": "PREFEITURA MUNICIPAL DE ABARÉ"}, folhas)
        linhas, resumo = fator.coletar(ABARE, 4, f, hoje=self.HOJE)
        self.assertEqual(resumo["consulta"], "pm_abare")
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PREFEITO; SECRETARIO(A) MUN. DE SAUDE / VICE-PREFEITO")
        self.assertEqual([(x.competencia, x.mandato, x.nome) for x in linhas], [
            ("2026-10", "prefeito", "FULANO DE TAL"), ("2026-10", "vice-prefeito", "BELTRANA"),
            ("2026-09", "prefeito", "FULANO DE TAL"), ("2026-09", "vice-prefeito", "BELTRANA"),
            ("2026-07", "prefeito", "FULANO DE TAL")])
        self.assertEqual((linhas[0].bruto, linhas[0].liquido), (22000.0, 7342.38))
        self.assertEqual(linhas[0].situacao, "Agente Político")
        self.assertEqual(linhas[0].fonte, ABARE["link"])
        # a folha inteira (regime -1) só no último mês e no mês sem eleitos (agosto); nos outros, só agente político
        inteiras = [u for u in f.pedidos if "regime=-1" in u]
        self.assertEqual(len(inteiras), 2)
        self.assertTrue(any("mes=10&ano=2026&regime=-1" in u for u in inteiras))
        self.assertTrue(any("mes=8&ano=2026&regime=-1" in u for u in inteiras))
        # dezembro e novembro vazios: o último mês é achado perguntando só por agente político
        self.assertTrue(any("mes=12&ano=2026&regime=6" in u for u in f.pedidos))

    def test_camara_13o_e_desligado(self):
        ver = ("10", "ANCELMO", "VEREADOR  /  VEREADOR", "", "Agente Político", "9.350,00", "3.702,00")
        ver13 = ("10", "ANCELMO", "VEREADOR  /  VEREADOR", "", "Agente Político", "5.454,17", "1.990,25")
        pres = ("11", "CLERISTON", "PRESIDENTE DA CAMARA  /  PRESIDENTE DA CAMARA", "08/11/2026", "Agente Político",
                "9.350,00", "6.971,13")
        camara = {"uf": "BA", "municipio": "Andorinha", "orgao": "camara", "ibge": "2901353",
                  "link": "https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cmandorinha"}
        f = FatorFalso({"cmandorinha": "CÂMARA MUNICIPAL DE ANDORINHA"}, {(2026, 11): [ver, ver13, pres]})
        linhas, resumo = fator.coletar(camara, 2, f, hoje=self.HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")
        self.assertEqual([x.situacao for x in linhas], [
            "Agente Político", "Agente Político; outra folha no mês (13º ou complementar)",
            "Agente Político; desligado em 08/11/2026"])

    def test_ultimo_mes_parcial(self):
        # dezembro só com secretários (folha parcial): os regimes dos eleitos vêm de novembro
        f = FatorFalso({"pm_abare": "PREFEITURA MUNICIPAL DE ABARÉ"},
                       {(2026, 12): [SECRETARIO], (2026, 11): [PREFEITO, SECRETARIO, VIGIA]})
        linhas, resumo = fator.coletar(ABARE, 2, f, hoje=self.HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-12")
        self.assertEqual([(x.competencia, x.nome) for x in linhas], [("2026-11", "FULANO DE TAL")])

    def test_camara_com_folha_da_prefeitura(self):
        # o código da Câmara devolve a folha da prefeitura: prefeito e vice não contam como eleitos da Câmara
        camara = dict(ABARE, orgao="camara", link=ABARE["link"].replace("pm_abare", "cm_abare"))
        f = FatorFalso({"cm_abare": "CÂMARA MUNICIPAL DE ABARÉ"}, {(2026, 11): [PREFEITO, VICE_SECRETARIO]})
        self.assertEqual(fator.coletar(camara, 2, f, hoje=self.HOJE)[0], [])

    def test_site_proprio(self):
        site = "https://www.banzae.ba.gov.br/pagina/43/folha-de-pagamento"
        banzae = {"uf": "BA", "municipio": "Banzaê", "orgao": "prefeitura", "ibge": "2902658", "link": site}
        pagina = ('<a href="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cm_banzae">Câmara</a>'
                  '<iframe src="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_banzae">')
        f = FatorFalso({"pm_banzae": "PREFEITURA MUNICIPAL DE BANZAÊ", "cm_banzae": "CÂMARA MUNICIPAL DE BANZAÊ"},
                       {(2026, 11): [PREFEITO]}, sites={site: pagina})
        linhas, resumo = fator.coletar(banzae, 1, f, hoje=self.HOJE)
        self.assertEqual(resumo["consulta"], "pm_banzae")
        self.assertEqual(len(linhas), 1)

    def test_codigo_conhecido(self):
        gm = {"uf": "BA", "municipio": "Governador Mangabeira", "orgao": "camara", "ibge": "2911600",
              "link": "https://transparencia.governadormangabeira.ba.leg.br/recursos-humanos/servidores/"}
        f = FatorFalso({"cm_govmangabeira": "CÂMARA MUNICIPAL DE GOVERNADOR MANGABEIRA"}, {(2026, 11): [PREFEITO]})
        _, resumo = fator.coletar(gm, 1, f, hoje=self.HOJE)
        self.assertEqual(resumo["consulta"], "cm_govmangabeira")
        self.assertFalse(any("governadormangabeira.ba.leg.br" in u for u in f.pedidos))

    def test_codigo_conhecido_sem_a_cidade_no_nome(self):
        # Pedro Alexandre: o portal chama a Câmara só de "CÂMARA MUNICIPAL DE VEREADORES"
        pa = {"uf": "BA", "municipio": "Pedro Alexandre", "orgao": "camara", "ibge": "2924207",
              "link": "https://transparencia.camarapedroalexandre.ba.gov.br/"}
        f = FatorFalso({"cm_pedroalexandre": "CÂMARA MUNICIPAL DE VEREADORES"}, {(2026, 11): [PREFEITO]})
        _, resumo = fator.coletar(pa, 1, f, hoje=self.HOJE)
        self.assertEqual(resumo["consulta"], "cm_pedroalexandre")
        # o mesmo nome genérico não vale para outra Câmara
        outra = dict(pa, municipio="Abaré", ibge="2900108",
                     link="https://transparencia.fatorsistemas.com.br/?id=cm_pedroalexandre")
        with self.assertRaises(SemConsulta):
            fator.coletar(outra, 1, f, hoje=self.HOJE)

    def test_erro_do_servidor_nao_e_mes_vazio(self):
        class FatorComErro(FatorFalso):
            def pagina(self, url):
                if "carregaFolha" in url:
                    return ("<table id='grid'><thead><tr><th>Nome</th></tr></thead></table>"
                            '<script>alert("o Retorno da Busca deu : Access violation at address")</script>')
                return super().pagina(url)

        with self.assertRaises(ConnectionError):
            fator.coletar(ABARE, 12, FatorComErro({"pm_abare": "PREFEITURA MUNICIPAL DE ABARÉ"}, {}), hoje=self.HOJE)

    def test_pagina_de_espera_nao_e_codigo_inexistente(self):
        espera = ("<script>function iniciarContagemRegressiva() { var tempo = 30; "
                  "document.getElementById('temporizado_tempo').innerText = 'Tempo restante'; location.reload(); }"
                  "</script>")

        class HttpEspera:
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, espera.encode()

        with self.assertRaises(ConnectionError):
            fator.Fator(HttpEspera()).tela("cm_coribe")

    def test_sem_eleitos(self):
        f = FatorFalso({"pm_abare": "PREFEITURA MUNICIPAL DE ABARÉ"}, {(2026, 11): [VIGIA, ASSESSOR]})
        linhas, resumo = fator.coletar(ABARE, 12, f, hoje=self.HOJE)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_sem_consulta(self):
        # código que não existe no portal
        with self.assertRaises(SemConsulta):
            fator.coletar(ABARE, 12, FatorFalso({}, {}), hoje=self.HOJE)
        # código de outro órgão
        with self.assertRaises(SemConsulta):
            fator.coletar(ABARE, 12, FatorFalso({"pm_abare": "CÂMARA MUNICIPAL DE ABARÉ"}, {}), hoje=self.HOJE)
        # nenhuma folha nos últimos meses
        with self.assertRaises(SemConsulta):
            fator.coletar(ABARE, 12, FatorFalso({"pm_abare": "PREFEITURA MUNICIPAL DE ABARÉ"}, {}), hoje=self.HOJE)


if __name__ == "__main__":
    unittest.main()
