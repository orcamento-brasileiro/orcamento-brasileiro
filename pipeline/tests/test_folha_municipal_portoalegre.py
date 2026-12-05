"""Robô da folha da Prefeitura de Porto Alegre (Procempa), sem rede."""

from __future__ import annotations

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portoalegre as poa

ORGAO = {"uf": "RS", "municipio": "Porto Alegre", "orgao": "prefeitura", "ibge": "4314902",
         "link": poa.PESQUISA}

PESQUISA = """<form name="fpRemuneracaoPesquisaForm"><select name="competenciaSelecionadaAsString" class="fieldGrid">
<option value="01/10/2026">10/2026</option><option value="01/11/2026">11/2026</option>
<option value="01/09/2026">09/2026</option></select></form>"""

CAB = ('"Competência";"Nome";"Órgão";"Órgão de exercício";"Cargo";"Referência";"Tipo de folha";"Matrícula";'
       '"Remuneração básica bruta";"Gratificação natalina";"Férias";"Outras remunerações eventuais";"Abate teto";'
       '"Imposto de renda retido na fonte";"Previdência oficial";"Seguro obrigatório";'
       '"Remuneração após deduções obrigatórias";"Demais deduções";"Salário família";"Jetons";"Diárias";'
       '"Demais verbas indenizatórias";"Nível do posto de confiança"')


def csv_(*linhas):
    return ("\nFpRemuneracao [1]:\n" + CAB + "\n" + "\n".join(linhas) + "\n").encode("latin-1")


def ln(comp, nome, cargo, basica, ferias, ir, prev, liq, tipo="MENSAL"):
    return (f'"{comp}";"{nome}";"PMPA";"Gabinete do Prefeito";"{cargo}";"";"{tipo}";"1";"{basica}";"0,00";'
            f'"{ferias}";"0,00";"0,00";"{ir}";"{prev}";"0,00";"{liq}";"0,00";"0,00";"0,00";"0,00";"0,00";"SUBSIDIO"')


class SessaoFalsa:
    def __init__(self, gabinete_sem_vice=False):
        self.pedidos, self.gabinete_sem_vice = [], gabinete_sem_vice

    def pedir(self, url):
        self.pedidos.append(url)
        if "fpRemuneracaoPesquisa" in url:
            return PESQUISA.encode("latin-1")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        comp, sec = q["competenciaSelecionadaAsString"], q["secretariaSelecionada"]
        mes = comp[3:5] + "/" + comp[6:]
        pref = ln(mes, "SEBASTIAO DE ARAUJO MELO", "PREFEITO", "34.900,00", "3.102,22" if mes == "10/2026" else "0,00",
                  "8.417,05", "988,09", "25.494,86")
        vice = ln(mes, "BETINA WORM", "VICE-PREFEITO", "23.428,64", "0,00", "5.262,42", "988,09", "17.178,13")
        outro = ln(mes, "FULANO", "CHEFE DE GABINETE DO PREFEITO", "12.000,00", "0,00", "0,00", "0,00", "9.000,00")
        if comp == "01/09/2026":
            return csv_()
        if sec == poa.GABINETE:
            return csv_(pref, outro) if self.gabinete_sem_vice else csv_(pref, vice, outro)
        return csv_(pref, vice, outro)


class TestPortoAlegre(unittest.TestCase):
    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = poa.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "SEBASTIAO DE ARAUJO MELO", 34900.0, 25494.86),
                          ("2026-11", "vice-prefeito", "BETINA WORM", 23428.64, 17178.13),
                          ("2026-10", "prefeito", "SEBASTIAO DE ARAUJO MELO", 34900.0, 25494.86),
                          ("2026-10", "vice-prefeito", "BETINA WORM", 23428.64, 17178.13)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        # nos meses com os dois no gabinete, a PMPA inteira não foi pedida; o mês sem folha não conta
        cheios = [u for u in s.pedidos if "secretariaSelecionada=null" in u]
        self.assertEqual(len(cheios), 1)
        self.assertIn("01%2F09%2F2026", cheios[0])

    def test_bruto_fecha_com_liquido(self):
        linhas, _ = poa.coletar(ORGAO, 1, SessaoFalsa())
        for x in linhas:
            self.assertAlmostEqual(x.bruto - x.liquido, {"prefeito": 8417.05 + 988.09,
                                                         "vice-prefeito": 5262.42 + 988.09}[x.mandato], 2)

    def test_vice_fora_do_gabinete(self):
        s = SessaoFalsa(gabinete_sem_vice=True)
        linhas, _ = poa.coletar(ORGAO, 1, s)
        self.assertEqual({x.mandato for x in linhas}, {"prefeito", "vice-prefeito"})
        self.assertTrue(any("secretariaSelecionada=null" in u for u in s.pedidos))

    def test_competencias(self):
        self.assertEqual(poa.competencias(PESQUISA), ["01/11/2026", "01/10/2026", "01/09/2026"])

    def test_camara(self):
        with self.assertRaises(SemConsulta):
            poa.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
