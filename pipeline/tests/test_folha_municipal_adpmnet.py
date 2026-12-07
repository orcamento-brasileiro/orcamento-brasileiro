"""Robô da ADPM sem rede: páginas falsas do adpmnet.com.br."""

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import adpmnet as ad

LINK = ("http://www.adpmnet.com.br/index.php?option=com_contpubl&submenu=1&brasao=P310020.GIF"
        "&dsorg=Prefeitura%20Municipal%20de%20Abaet%C3%A9&cnpj=18296632000100&tpformpdf=51&ano=2026&mes=3&idorg=96"
        "&titulo=Remunera%C3%A7%C3%A3o%20Mensal%20dos%20Servidores%20P%C3%BAblicos&dsufe=Estado%20de%20Minas%20Gerais"
        "&nome_mat=1&nao_proventos=0&nao_descontos=0&xts=0")
LISTA = ("http://www.adpmnet.com.br/index.php?option=com_contpubl&submenu=1&cnpj=2403436000157&idreg="
         "&tpformtab=jos_coputvcb1&tpformpdf=51&tpform=2&idorg=61&dsorg=C%C3%A2mara%20Municipal%20de%20Consola%C3%A7%C3%A3o"
         "&dsufe=Estado%20de%20Minas%20Gerais&brasao=P311850.GIF&titulo=Remunera%C3%A7%C3%A3o%20Mensal&idtpc=0"
         "&nome_mat=1&nao_proventos=0&nao_descontos=0")
PREF = {"ibge": "3100203", "uf": "MG", "municipio": "Abaeté", "orgao": "prefeitura",
        "empresa": "outra:adpmnet.com.br", "link": LINK}
CAM = {"ibge": "3118502", "uf": "MG", "municipio": "Consolação", "orgao": "camara",
       "empresa": "outra:adpmnet.com.br", "link": LISTA}
MESES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro")


def linha(vinculo, nome, cargo, tipo, bruto, idfun):
    return f"""<tr>
<td class="even" style="font-size:9pt;">{vinculo}                    </td>
<td class="even" style="font-size:9pt;">001439.0 - {nome}         </td>
<td class="even" style="font-size:9pt;">{cargo}                       </td>
<td class="even" style="font-size:9pt;">{tipo}                        </td>
<!--<td class="even tdrigth">{bruto}</td>-->
<td class="even tdrigth">{bruto}</td>
<td class="even"><a class="botao modal botao-detalhes" rel="{{closable: true}}" href="/index2.php?option=com_contpubl&amp;idorg=96&amp;dsufe=Estado de Minas Gerais&amp;ano=2026&amp;mes=3&amp;idfun={idfun}&amp;idpcl=1&amp;idgca=1">Detalhe</a></td>
</tr>"""


def pagina(ano, mes, linhas):
    return f"""<html><form method="POST" id="form-filtro-pessoal"><input type="hidden" name="ano" value="{ano}"></form>
<table class="table-fill" width="100%">
<tr><th colspan="6"><strong>{MESES[mes - 1]} de {ano}</strong></th></tr>
<tr><th><strong>Vinculo</strong></th><th><strong>Matr&iacute;cula - Nome</strong></th><th>Cargo</th><th>Tipo</th>
<th>Total de Proventos</th><th>Detalhe</th></tr>
{"".join(linhas)}
{'<tr><td class="odd">Total de Pessoas:</td><td>3</td><td></td><td></td><td class="tdrigth">99.999,99</td><td></td></tr>' if linhas else ''}
</table></html>"""


def detalhe(liq):
    return f"""<html><b>Matrícula/Nome :</b> 001439.0 - Fulano <table><tr><td>Total das Remunerações</td>
<td>Total de Descontos</td></tr><tr><td>18.275,51</td><td>4.833,39</td></tr></table>
<b>Valor Líquido:</b> <span>{liq}</span></html>"""


class PortalFalso:
    """Folha publicada até out/2026; jun/2026 sem folha."""

    def __init__(self, ultimo=(2026, 10), camara=False):
        self.ultimo, self.camara, self.pedidos = ultimo, camara, []

    def pagina(self, url):
        self.pedidos.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if "index2.php" in url:
            return detalhe({"1": "13.442,12", "2": "5.900,10", "3": "2.100,00"}[q["idfun"]])
        assert q["option"] == "com_contpubl" and q["tpformpdf"] == "51" and "tpformtab" not in q, q
        ano, mes = int(q["ano"]), int(q["mes"])
        if (ano, mes) > self.ultimo or (ano, mes) == (2026, 6):
            return pagina(ano, mes, [])
        if self.camara:
            ls = [linha("Agente Político", "Lucimara Rosa", "Presidente Da Câmara", "Pagamentos", "2.500,00", 3),
                  linha("Agente Político", "Sidomar Moraes", "Vice Presidente", "Pagamentos", "2.500,00", 3),
                  linha("Regime Jurídico Único - Estatutário", "Ana Lima", "Contador", "Pagamentos", "4.000,00", 3)]
        else:
            ls = [linha("Agente Político", "Ivanir Deladier Da Costa", "Prefeito", "Pagamentos", "18.275,51", 1),
                  linha("Agente Político", "Ivanir Deladier Da Costa", "Prefeito", "Decimo Terceiro", "18.275,51", 1),
                  linha("Agente Político", "Carlos Amador", "Vice-prefeito", "Pagamentos", "6.580,55", 2),
                  linha("Agente Político", "Arnon Filho", "Secretário Municipal", "Pagamentos", "9.000,00", 2),
                  linha("Contratos Administrativos", "Maria Souza", "Secretário do Prefeito", "Pagamentos", "2.000,00", 2)]
        return pagina(ano, mes, ls)


HOJE = date(2026, 12, 5)


class TestLeitura(unittest.TestCase):
    def test_orgao_da_url(self):
        o = ad.orgao_da_url(LISTA)
        self.assertEqual(o["idorg"], "61")
        self.assertEqual(o["cnpj"], "2403436000157")
        self.assertEqual(o["dsorg"], "Câmara Municipal de Consolação")
        with self.assertRaises(SemConsulta):
            ad.orgao_da_url("https://www.formoso.mg.gov.br/")

    def test_link_com_amp_do_html(self):
        o = ad.orgao_da_url(LISTA.replace("&", "&amp;"))
        self.assertEqual((o["idorg"], o["cnpj"]), ("61", "2403436000157"))

    def test_url_do_mes(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(ad.url_mes(ad.orgao_da_url(LISTA), 2025, 12)).query))
        self.assertEqual((q["ano"], q["mes"], q["idorg"], q["tpformpdf"]), ("2025", "12", "61", "51"))
        self.assertNotIn("tpformtab", q)

    def test_tabela(self):
        p = PortalFalso().pagina(ad.url_mes(ad.orgao_da_url(LINK), 2026, 3))
        self.assertEqual(ad.competencia(p), (2026, 3))
        ls = ad.linhas_da_tabela(p)
        self.assertEqual(len(ls), 5)   # sem a linha do total
        self.assertEqual(ls[0]["nome"], "Ivanir Deladier Da Costa")
        self.assertEqual(ls[0]["cargo"], "Prefeito")
        self.assertEqual(ls[0]["bruto"], 18275.51)
        self.assertIn("idfun=1", ls[0]["detalhe"])
        self.assertTrue(ls[0]["detalhe"].startswith("https://www.adpmnet.com.br/index2.php?"))

    def test_liquido(self):
        self.assertEqual(ad.liquido(detalhe("13.442,12")), 13442.12)
        self.assertIsNone(ad.liquido("<html>nada</html>"))

    def test_mandato_mesa_da_camara(self):
        self.assertEqual(ad.mandato_adpm("Vice Presidente Da Câmara", "Agente Político", "camara"), "vereador")
        self.assertIsNone(ad.mandato_adpm("Secretário Municipal", "Agente Político", "prefeitura"))
        self.assertIsNone(ad.mandato_adpm("Contador", "Regime Jurídico Único - Estatutário", "camara"))
        self.assertEqual(ad.mandato_adpm("Prefeito(a)", "Agente Político", "prefeitura"), "prefeito")
        self.assertEqual(ad.mandato_adpm("Vice - Prefeito", "Agente Político", "prefeitura"), "vice-prefeito")


class TestColeta(unittest.TestCase):
    def test_prefeitura(self):
        p = PortalFalso()
        linhas, resumo = ad.coletar(PREF, 12, p, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 11)   # nov/2025 a out/2026, menos jun
        self.assertEqual(len(linhas), 22)   # prefeito e vice; o 13º e o secretário ficam de fora
        pref = [x for x in linhas if x.mandato == "prefeito"]
        self.assertEqual(len(pref), 11)
        self.assertEqual((pref[0].bruto, pref[0].liquido), (18275.51, 13442.12))
        self.assertEqual(pref[0].situacao, "Agente Político")
        self.assertEqual(pref[0].empresa, "adpmnet")
        self.assertNotIn("2026-06", {x.competencia for x in linhas})
        self.assertEqual(min(x.competencia for x in linhas), "2025-11")
        self.assertEqual(resumo["cargos"], "Prefeito; Vice-prefeito")

    def test_camara_pela_lista_de_meses(self):
        linhas, resumo = ad.coletar(CAM, 2, PortalFalso(camara=True), HOJE)
        self.assertEqual(len(linhas), 4)
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertEqual({x.cargo for x in linhas}, {"Presidente Da Câmara", "Vice Presidente"})

    def test_sem_folha(self):
        with self.assertRaises(SemConsulta):
            ad.coletar(PREF, 12, PortalFalso(ultimo=(2020, 1)), HOJE)

    def test_mes_errado(self):
        class Errado(PortalFalso):
            def pagina(self, url):
                return pagina(2020, 1, []) if "index.php" in url else super().pagina(url)
        with self.assertRaises(ConnectionError):
            ad.coletar(PREF, 12, Errado(), HOJE)


if __name__ == "__main__":
    unittest.main()
