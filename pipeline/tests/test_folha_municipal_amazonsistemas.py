"""Robô da Amazon Sistemas sem rede: tabelas falsas da ficha financeira (nomes inventados)."""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import amazonsistemas


def linha(ent, mes_ano, nome, cargo, base, prov, desc, liq, vinculo):
    t = f'title="{ent}"'
    return f"""<!--//pppp7 7p99p7 pp p44t                -->
<tr>
    <td {t} >{ent}</td>
    <td {t} class="text-right">{mes_ano}&nbsp;</td>
<!--    <td {t} class="text-right">38822-0</td>-->
    <td {t} >&nbsp;{nome}</td>
    <td {t} >&nbsp;{cargo}</td>
    <td {t} class="text-right">&nbsp;{base}&nbsp;</td>
    <td {t} class="text-right">&nbsp;{prov}&nbsp;</td>
    <td {t} class="text-right">&nbsp;{desc}&nbsp;</td>
    <td {t} class="text-right">&nbsp;{liq}&nbsp;</td>
</tr>
<tr>
    <td colspan="1">&nbsp;</td>
    <td colspan="8">Lotação &nbsp; : &nbsp; GAB.PREF.&nbsp; Vínculo = &nbsp; : &nbsp; {vinculo}&nbsp; Nível = &nbsp; : &nbsp; X</td>
</tr>"""


def pagina(corpo):
    return ("<html><table><thead><tr><th>Ent.</th><th>Mês / Ano</th><th>Nome</th><th>Cargo</th><th>Sal.Base</th>"
            "<th>Proventos</th><th>Descontos</th><th>Liquido</th></tr></thead><tbody>" + corpo +
            "</tbody></table></html>").encode("latin-1")


PREF = "PREFEITURA MUNICIPAL CIDADE TESTE"


def folha(ano, mes):
    m = f"{mes}/{ano}"
    return pagina(
        linha(PREF, m, "FULANO DE TAL", "PREFEITO", "25.000,00", "25.000,00", "6.682,62", "18.317,38",
              "Agente Político (M. Eletivo)") +
        linha(PREF, m, "BELTRANA SILVA", "VICE PREFEITO", "12.500,00", "12.500,00", "3.245,12", "9.254,88",
              "Agente Político (M. Eletivo)") +
        linha(PREF, m, "CICLANO SOUZA", "CHEFE DE GABINETE DO PREFEITO", "5.000,00", "5.000,00", "500,00",
              "4.500,00", "Comissionado") +
        linha("INST. APOS. PENSOES CIDADE TESTE", m, "APOSENTADO UM", "", "2.000,00", "2.000,00", "0,00",
              "2.000,00", "") +
        linha("CAMARA MUNICIPAL CIDADE TESTE", m, "VEREADOR UM", "VEREADOR", "8.000,00", "8.000,00", "1.000,00",
              "7.000,00", "Agente Político (M. Eletivo)"))


class SessaoFalsa:
    """Folha publicada até 10/2026; novembro e dezembro vazios."""

    def __init__(self, status=200):
        self.status, self.pedidos = status, []

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if self.status != 200:
            return self.status, "", b"Not Found"
        ano, mes = int(form["exercicio"]), int(form["mes"])
        if (ano, mes) > (2026, 10):
            return 200, "text/html", pagina("")
        return 200, "text/html", folha(ano, mes)


ORGAO = {"uf": "RJ", "municipio": "Cidade Teste", "orgao": "prefeitura", "ibge": "3300000",
         "empresa": "outra:amazonsistemas.com.br",
         "link": "https://app.amazonsistemas.com.br/transparenciaMunicipalCidadeTeste/servidores.jsp"}


class TestAmazonSistemas(unittest.TestCase):
    def test_cliente(self):
        self.assertEqual(amazonsistemas.cliente(ORGAO["link"]), "transparenciaMunicipalCidadeTeste")
        with self.assertRaises(SemConsulta):
            amazonsistemas.cliente("https://cidadeteste.rj.gov.br/transparencia")

    def test_coleta(self):
        s = SessaoFalsa()
        out, resumo = amazonsistemas.coletar(ORGAO, 3, s=s, hoje=date(2026, 12, 7))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        self.assertEqual(len(out), 6)
        self.assertEqual(sorted({l.competencia for l in out}), ["2026-08", "2026-09", "2026-10"])
        pref = next(l for l in out if l.mandato == "prefeito" and l.competencia == "2026-10")
        self.assertEqual((pref.nome, pref.bruto, pref.liquido), ("FULANO DE TAL", 25000.0, 18317.38))
        self.assertEqual(pref.situacao, "Agente Político (M. Eletivo)")
        self.assertIn("transparenciaMunicipalCidadeTeste/FichaFinanceiraController", pref.fonte)
        vice = next(l for l in out if l.mandato == "vice-prefeito")
        self.assertEqual(vice.liquido, 9254.88)
        self.assertFalse(any(l.mandato == "vereador" for l in out))   # a Câmara é outra entidade
        url, form = s.pedidos[0]
        self.assertEqual(form, {"action": "pesquisarPublicarServidor", "nomeServidor": "", "tipo": "MENSAL",
                                "exercicio": "2026", "mes": "12"})

    def test_camara_so_entidade_da_camara(self):
        out, _ = amazonsistemas.coletar(dict(ORGAO, orgao="camara"), 1, s=SessaoFalsa(), hoje=date(2026, 11, 3))
        self.assertEqual([(l.nome, l.mandato, l.competencia) for l in out], [("VEREADOR UM", "vereador", "2026-10")])

    def test_mes_de_outra_competencia_nao_entra(self):
        regs = amazonsistemas.ler_folha(folha(2026, 9).decode("latin-1"), 2026, 10, "prefeitura")
        self.assertEqual(regs, [])

    def test_cliente_inexistente(self):
        with self.assertRaisesRegex(SemConsulta, "404"):
            amazonsistemas.coletar(ORGAO, 12, s=SessaoFalsa(404), hoje=date(2026, 12, 7))

    def test_sem_folha(self):
        class Vazia(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                return 200, "text/html", pagina("")
        with self.assertRaisesRegex(SemConsulta, "nenhuma folha"):
            amazonsistemas.coletar(ORGAO, 12, s=Vazia(), hoje=date(2026, 12, 7))


if __name__ == "__main__":
    unittest.main()
