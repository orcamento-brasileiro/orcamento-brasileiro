"""Juros e Banco Central (juros.py): as mudanças da Selic, os recordes, os títulos longos e o estudo das notícias."""

from __future__ import annotations

import copy
import json
import unittest
from datetime import date, timedelta

from orcamento_pipeline import juros as j


def serie_de(trechos: list[tuple[str, str, float]]) -> list[tuple[date, float]]:
    """[(primeiro dia, último dia, taxa)] como uma série diária seguida."""
    saida = []
    for de, ate, valor in trechos:
        d = date.fromisoformat(de)
        while d <= date.fromisoformat(ate):
            saida.append((d, valor))
            d += timedelta(days=1)
    return saida


class Selic(unittest.TestCase):
    def test_a_decisao_e_o_dia_util_anterior_ao_da_serie(self):
        self.assertEqual(j.decisao(date(2025, 6, 19)), date(2025, 6, 18))     # quinta → quarta
        self.assertEqual(j.decisao(date(2024, 2, 1)), date(2024, 1, 31))      # a decisão foi no mês anterior
        self.assertEqual(j.decisao(date(2026, 11, 30)), date(2026, 11, 27))   # segunda → sexta

    def test_mudancas_so_conta_quando_a_taxa_muda(self):
        serie = serie_de([("2025-06-01", "2025-06-18", 14.75), ("2025-06-19", "2026-03-18", 15.0), ("2026-03-19", "2026-03-31", 14.75)])
        self.assertEqual(j.mudancas(serie), [(date(2025, 6, 18), 15.0), (date(2026, 3, 18), 14.75)])

    def test_reunioes_desde_a_ultima_mudanca(self):
        def reuniao(dia, vigora, taxa):
            return {"DataReuniaoCopom": f"{dia}T03:00:00Z", "DataInicioVigencia": f"{vigora}T03:00:00Z" if vigora else None, "MetaSelic": taxa}
        dados = json.dumps({"conteudo": [
            reuniao("2027-01-27", "2027-01-28", 13.5), reuniao("2026-12-09", "2026-12-10", 13.75), reuniao("2026-11-04", "2026-11-05", 13.75),
            reuniao("2026-09-16", "2026-09-17", 13.75), reuniao("2026-08-05", "2026-08-06", 14.0), reuniao("1996-06-26", None, None),
        ]}).encode()
        self.assertEqual(j.ler_reunioes(dados, "2026-09-16", date(2027, 1, 1)),
                         [["2026-09-16", 13.75], ["2026-11-04", 13.75], ["2026-12-09", 13.75]])
        with self.assertRaises(ValueError):
            j.ler_reunioes(dados, "2027-02-01", date(2027, 3, 1))

    def test_recordes_acha_o_minimo_o_pico_e_desde_quando(self):
        serie = serie_de([
            ("2006-01-02", "2006-07-19", 15.25), ("2006-07-20", "2020-08-05", 10.0), ("2020-08-06", "2021-03-17", 2.0),
            ("2021-03-18", "2025-06-18", 12.0), ("2025-06-19", "2026-03-18", 15.0), ("2026-03-19", "2026-11-30", 13.75),
        ])
        r = j.recordes(serie)
        self.assertEqual(r["minimo"], {"valor": 2.0, "de": "2020-08-05", "ate": "2021-03-17"})
        self.assertEqual(r["pico"], {"valor": 15.0, "de": "2025-06-18", "ate": "2026-03-18", "maior_desde": 2006})

    def test_pico_que_nunca_tinha_acontecido_fica_sem_ano(self):
        serie = serie_de([("2024-01-01", "2024-06-30", 10.0), ("2024-07-01", "2024-12-31", 12.0)])
        self.assertIsNone(j.recordes(serie)["pico"]["maior_desde"])

    def test_media_do_ano_pesa_cada_dia(self):
        serie = serie_de([("2025-01-01", "2025-12-31", 10.0), ("2026-01-01", "2026-01-10", 10.0), ("2026-01-11", "2026-01-20", 20.0)])
        self.assertEqual(j.medias_por_ano(serie, 2025), {"2025": 10.0, "2026": 15.0})


TD = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Venda Manha;PU Base Manha\n"
    "Tesouro Prefixado;01/01/2032;27/11/2026;13,96;14,08;1;1;1\n"
    "Tesouro Prefixado com Juros Semestrais;01/01/2037;27/11/2026;14,02;14,14;1;1;1\n"
    "Tesouro IPCA+;15/05/2035;27/11/2026;7,22;7,34;1;1;1\n"
    "Tesouro IPCA+ com Juros Semestrais;15/05/2037;27/11/2026;7,12;7,24;1;1;1\n"
    "Tesouro Selic;01/03/2031;27/11/2026;0,11;0,12;1;1;1\n"
    "Tesouro Prefixado;01/01/2032;26/11/2026;13,90;14,00;1;1;1\n"
    "linha quebrada;;;;\n"
)


class Titulos(unittest.TestCase):
    def setUp(self):
        self.titulos = j.ler_td(TD.encode("latin-1"))

    def test_le_o_arquivo_e_pula_linha_quebrada(self):
        self.assertEqual(len(self.titulos), 6)
        self.assertEqual(self.titulos[0], ("Tesouro Prefixado", date(2032, 1, 1), date(2026, 11, 27), 13.96))

    def test_longos_pega_o_prefixado_mais_distante_e_o_ipca_perto_de_dez_anos(self):
        h = j.longos(self.titulos, date(2026, 11, 30))
        self.assertEqual((h["data"], h["mes"]), ("2026-11-27", "2026-11"))
        self.assertEqual((h["prefixado"]["vence"], h["prefixado"]["taxa_no_dia"]), ("2037-01-01", 14.02))
        self.assertEqual((h["ipca"]["vence"], h["ipca"]["taxa_no_dia"]), ("2037-05-15", 7.12))

    def test_a_taxa_do_titulo_longo_e_a_media_dos_pregoes_do_mes(self):
        extra = [("Tesouro Prefixado com Juros Semestrais", date(2037, 1, 1), date(2026, 11, 26), 15.02),
                 ("Tesouro Prefixado com Juros Semestrais", date(2037, 1, 1), date(2026, 10, 30), 20.0)]
        h = j.longos(self.titulos + extra, date(2026, 11, 30))
        self.assertEqual(h["prefixado"]["taxa"], 14.52)      # média de 14,02 e 15,02; outubro não entra
        self.assertEqual(h["ipca"]["taxa"], 7.12)

    def test_dia_sem_os_dois_tipos_nao_serve(self):
        self.assertIsNone(j.longos(self.titulos, date(2026, 11, 26)))

    def test_fred_pula_dia_sem_dado(self):
        eua = j.ler_eua(b"observation_date,DFII10\n2026-11-24,2.79\n2026-11-26,\n2026-11-27,.\n2026-11-25,2.73\n")
        self.assertEqual(eua, {date(2026, 11, 24): 2.79, date(2026, 11, 25): 2.73})


def pregoes(inicio: str, taxas: list[float], vence: date = date(2035, 5, 15)) -> list[j.Titulo]:
    """Um Tesouro IPCA+ em dias seguidos, um por taxa."""
    d0 = date.fromisoformat(inicio)
    return [("Tesouro IPCA+", vence, d0 + timedelta(days=i), taxa) for i, taxa in enumerate(taxas)]


class Noticias(unittest.TestCase):
    def test_noticia_de_dia_parte_do_pregao_anterior_e_a_de_noite_do_proprio_dia(self):
        titulos = pregoes("2025-01-01", [6.0, 6.1, 6.5, 6.5, 6.5, 6.5, 6.5, 6.9])
        por_dia = {t[2]: [t] for t in titulos}
        dias = sorted(por_dia)
        dia = date(2025, 1, 2)
        self.assertEqual(j._mudou_titulo(por_dia, dias, dia, False, 5), 50)   # de 6,0 (dia 1) a 6,5 (dia 6)
        self.assertEqual(j._mudou_titulo(por_dia, dias, dia, True, 5), 40)    # de 6,1 (dia 2) a 6,5 (dia 7)
        self.assertEqual(j._mudou_titulo(por_dia, dias, dia, False, 1), 10)

    def test_sem_pregoes_suficientes_depois_nao_ha_resultado(self):
        titulos = pregoes("2025-01-01", [6.0, 6.1, 6.2])
        por_dia = {t[2]: [t] for t in titulos}
        self.assertIsNone(j._mudou_titulo(por_dia, sorted(por_dia), date(2025, 1, 2), False, 5))

    def test_o_liquido_desconta_o_juro_dos_estados_unidos(self):
        inicio = date(2022, 11, 1)
        taxas = [6.0] * 9 + [6.4] * 11           # sobe 0,40 no dia 10
        titulos = pregoes(inicio.isoformat(), taxas)
        eua = {inicio + timedelta(days=i): (1.5 if i < 9 else 1.3) for i in range(20)}   # cai 0,20 no mesmo dia
        estudo = j.estudo_eventos(titulos, eua)
        evento = next(e for e in estudo["eventos"] if e["dia"] == "2022-11-10")
        self.assertEqual((evento["brasil"], evento["eua"], evento["liquido"]), (40, -20, 60))


class Referencia(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(j.REFERENCIA.read_text(encoding="utf-8"))

    def test_o_arquivo_de_referencia_fecha(self):
        self.assertEqual(j.conferir(self.doc), [])

    def test_a_selic_nao_passa_de_hoje_e_tem_o_minimo_de_2020(self):
        self.assertLessEqual(self.doc["meses"][-1], date.today().isoformat()[:7])
        self.assertEqual(self.doc["recordes"]["minimo"]["valor"], 2.0)
        self.assertEqual(self.doc["recordes"]["minimo"]["de"], "2020-08-05")

    def test_o_estudo_tem_todas_as_noticias_e_a_semana_comum(self):
        estudo = self.doc["longo"]["estudo"]
        self.assertEqual([e["dia"] for e in estudo["eventos"]], [dia for dia, _, _ in j.EVENTOS])
        self.assertTrue(all(e["liquido"] == e["brasil"] - e["eua"] for e in estudo["eventos"]))
        self.assertLess(estudo["semana_comum"]["mediana"], estudo["semana_comum"]["p90"])

    def test_a_conferencia_pega_mes_faltando_e_selic_que_nao_bate(self):
        errado = copy.deepcopy(self.doc)
        del errado["meses"][5]
        self.assertTrue(any("falta um mês" in e for e in j.conferir(errado)))
        errado = copy.deepcopy(self.doc)
        errado["selic"][-1] += 1
        self.assertTrue(any("última mudança" in e for e in j.conferir(errado)))


if __name__ == "__main__":
    unittest.main()
