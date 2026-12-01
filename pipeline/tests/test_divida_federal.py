"""A dívida federal (divida_federal.py): as abas e séries que entraram depois, lidas de planilhas de mentira,
e o que acontece quando uma fonte nova falha."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from datetime import datetime
from unittest import mock

import openpyxl

from orcamento_pipeline import divida_federal as df


def aba(nome: str, linhas: list[list]):
    """Uma aba de mentira, gravada e relida como o pipeline lê o anexo (só leitura, só valores)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = nome
    for linha in linhas:
        ws.append(linha)
    arquivo = io.BytesIO()
    wb.save(arquivo)
    return openpyxl.load_workbook(io.BytesIO(arquivo.getvalue()), read_only=True, data_only=True)[nome]


def dia(ano: int, mes: int, d: int = 1) -> datetime:
    return datetime(ano, mes, d)


# Aba 3.4: R$ milhões, uma linha por mês de vencimento e, no fim, os resumos (que não entram na soma).
CRONOGRAMA = [
    [],
    ["ANEXO 3.4 -  CRONOGRAMA DE VENCIMENTOS DA DPMFi"],
    [None, None, None, None, None, None, None, "(R$ Milhões)"],
    [],
    [None, None, None, None, None, None, None, "Fechamento de 31/10/2026"],
    ["Data de Vencimento", "LTN / NTN-F", "LFT", "NTN-B", "NTN-C", "Demais", "TOTAL", "PART %"],
    [],
    [dia(2026, 11), 0, 0, 28000.0, 0, 2000.0, 30000.0, 0.02],
    [dia(2026, 12), 0, 0, 0, 0, 250.4, 250.4, 0.0],
    [dia(2027, 1), 150000.0, 0, 0, 4000.0, 800.0, 154800.0, 0.1],
    [dia(2027, 3), 0, 587900.0, 0, 0, 88.0, 587988.0, 0.4],
    [dia(2027, 6), 0, 0, 0, 0, 82.0, 82.0, 0.0],
    [dia(2027, 9), 0, 507200.0, 0, 0, 94.0, 507294.0, 0.3],
    [dia(2028, 1), 187900.0, 0, 0, 3900.0, 80.0, 191880.0, 0.1],
    [dia(2028, 3), 0, 348260.0, 0, 0, 84.0, 348344.0, 0.2],
    [],
    ["Em 12 meses", 150000.0, 587900.0, 28000.0, 4000.0, 3220.4, 773120.4, 0.5],
    ["Após 5 anos", 0, 900000.0, 1000000.0, 0, 24000.0, 1924000.0, 0.5],
    ["Total", 337900.0, 2343360.0, 1028000.0, 7900.0, 27478.4, 3744638.4, 1],
    ["Obs.1: Posição dos títulos federais em poder do público."],
]

# Aba 6.1: R$ bilhões e meses; a linha das unidades vem entre o cabeçalho e os dados.
RESERVA = [
    [],
    ["ANEXO 6.1 -  RESERVA DE LIQUIDEZ"],
    [],
    ["Mês", "Reserva de Liquidez", "Valor Prudencial (3 meses)", "Índice de Liquidez"],
    [None, "(R$ Bilhões)", "(R$ Bilhões)", "(Meses)"],
    [dia(2015, 1, 31), 71.99759168799, 205.49595424566, 1.71311707240682],
    [dia(2015, 2, 28), 133.84517283436, 263.15399783501, 1.5382505790349863],
    [dia(2026, 10, 31), 1254.09167816566, 220.52860383956, 8.1],
    [],
    ["Obs.: nota de rodapé"],
]


def anexo_minimo(meses: list[str]) -> dict:
    """O que ler_anexo devolve, só com as abas antigas (como se todas as novas tivessem falhado)."""
    um = {m: 1.0 for m in meses}
    return {"indexador": {m: {"prefixado": 40.0, "total": 100.0} for m in meses},
            "detentores": {m: {"bancos": 30.0, "total": 96.0} for m in meses},
            "vence_12m": um, "prazo_medio": um, "custo_medio": um,
            "fatores": {k: um for k in df.FATORES}}


def bc_minimo(meses: list[str]) -> dict:
    return {serie: {m: 1000.0 for m in meses} for serie in (13761, 13762, 4607, 5751, 4382)}


class Cronograma(unittest.TestCase):
    def setUp(self):
        self.v = df.cronograma(aba("3.4", CRONOGRAMA))

    def test_o_fechamento_e_o_mes_da_posicao(self):
        self.assertEqual(self.v["fechamento"], "2026-10")

    def test_soma_por_ano_de_vencimento_em_bilhoes(self):
        self.assertEqual(self.v["anos"], {"2026": 30.3, "2027": 1250.2, "2028": 540.2})

    def test_os_seis_maiores_meses_do_maior_para_o_menor(self):
        self.assertEqual(self.v["meses"], [["2027-03", 588.0], ["2027-09", 507.3], ["2028-03", 348.3],
                                           ["2028-01", 191.9], ["2027-01", 154.8], ["2026-11", 30.0]])

    def test_o_total_e_so_o_que_tem_data(self):
        """As linhas "Em 12 meses", "Após 5 anos" e "Total" não entram."""
        self.assertEqual(self.v["total"], 1820.6)
        self.assertAlmostEqual(sum(self.v["anos"].values()), self.v["total"], places=0)

    def test_sem_a_linha_de_fechamento_falha(self):
        sem = [linha for linha in CRONOGRAMA if "Fechamento de 31/10/2026" not in linha]
        with self.assertRaises(ValueError):
            df.cronograma(aba("3.4", sem))


class ReservaDeLiquidez(unittest.TestCase):
    def setUp(self):
        self.caixa = df.serie_longa(aba("6.1", RESERVA), df.CAIXA)

    def test_le_a_reserva_e_o_indice_e_deixa_o_valor_prudencial(self):
        self.assertEqual(list(self.caixa), ["2015-01", "2015-02", "2026-10"])
        self.assertEqual(set(self.caixa["2015-01"]), {"valor", "meses"})
        self.assertAlmostEqual(self.caixa["2015-01"]["valor"], 71.99759168799)
        self.assertAlmostEqual(self.caixa["2026-10"]["meses"], 8.1)

    def test_no_json_segue_os_meses_com_null_antes_de_2015(self):
        meses = ["2014-12", "2015-01", "2015-02"]
        doc = df.montar(anexo_minimo(meses) | {"caixa": self.caixa}, bc_minimo(meses), "anexo.zip", "http://exemplo")
        ini = doc["meses"].index("2014-12")
        self.assertEqual(doc["caixa"]["valor"][ini:], [None, 72.0, 133.85])
        self.assertEqual(doc["caixa"]["meses"][ini:], [None, 1.71, 1.54])
        self.assertEqual(len(doc["caixa"]["valor"]), len(doc["meses"]))


class CustoDeEmissao(unittest.TestCase):
    def test_junta_o_bloco_antigo_e_a_coluna_cme_do_bloco_novo(self):
        antigos = [f"{m}/{a}" for a in (19, 20) for m in ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago",
                                                           "Set", "Out", "Nov", "Dez")]
        novos = [f"{m}/21" for m in ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov",
                                     "Dez")] + ["Jan/22"]
        de_cima = [None] * (1 + len(antigos))
        de_baixo = [None] + antigos
        dpmfi = ["   DPMFi"] + [5.0 + i / 100 for i in range(len(antigos))]
        ltn = ["       LTN"] + [9.0] * len(antigos)
        for i, mes in enumerate(novos):
            de_cima += [mes, None, None]
            de_baixo += ["Taxa média", "Variação do\nIndexador", "CME"]
            dpmfi += [None, None, 7.0 + i / 10]       # a linha DPMFi só tem a CME
            ltn += [9.1, 0, 9.1]
        linhas = [[], ["ANEXO 4.3 -  CUSTO MÉDIO DAS EMISSÕES"], [], de_cima, de_baixo, dpmfi, ltn]
        custo = df.custo_emissao(aba("4.3", linhas))
        self.assertEqual(len(custo), len(antigos) + len(novos))
        self.assertAlmostEqual(custo["2019-01"], 5.0)
        self.assertAlmostEqual(custo["2020-12"], 5.23)
        self.assertAlmostEqual(custo["2021-01"], 7.0)
        self.assertAlmostEqual(custo["2022-01"], 8.2)


class Selic(unittest.TestCase):
    def test_de_uma_serie_diaria_fica_o_ultimo_dia_do_mes(self):
        pontos = [{"data": "29/09/2026", "valor": "15.00"}, {"data": "30/09/2026", "valor": "14.50"},
                  {"data": "01/10/2026", "valor": "14.50"}, {"data": "31/10/2026", "valor": "13.75"},
                  {"data": "30/10/2026", "valor": "14.00"},       # fora de ordem: não ganha do dia 31
                  {"data": "01/11/2026", "valor": "13.75"}, {"data": "02/11/2026", "valor": ""}]
        self.assertEqual(df.ultimo_do_mes(pontos), {"2026-09": 14.5, "2026-10": 13.75, "2026-11": 13.75})

    def test_serie_mensal_fica_como_esta(self):
        pontos = [{"data": "01/09/2026", "valor": "70.00"}, {"data": "01/10/2026", "valor": "69.70"}]
        self.assertEqual(df.ultimo_do_mes(pontos), {"2026-09": 70.0, "2026-10": 69.7})

    def test_a_serie_diaria_e_pedida_em_janelas_de_ate_dez_anos(self):
        pedidos = []

        def responde(url, timeout=120):
            pedidos.append(url)
            ano = url.split("dataInicial=01/01/")[1][:4]
            return json.dumps([{"data": f"30/01/{ano}", "valor": "10.00"}, {"data": f"31/01/{ano}", "valor": "10.50"}]).encode()

        with mock.patch.object(df, "_get", responde):
            selic = df.sgs(432, diaria=True)
        self.assertGreaterEqual(len(pedidos), 2)
        for url in pedidos:
            ini, fim = int(url.split("dataInicial=01/01/")[1][:4]), int(url.split("dataFinal=31/12/")[1][:4])
            self.assertLessEqual(fim - ini, 9)
        self.assertEqual(selic[f"{df.PRIMEIRO_ANO}-01"], 10.5)


class FonteNovaQueFalha(unittest.TestCase):
    MESES = ["2014-01", "2014-02", "2014-03"]

    def test_a_falha_vira_aviso_e_none(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.assertIsNone(df._opcional("aba 6.1", lambda: {}["6.1"]))
            self.assertEqual(df._opcional("aba 6.1", lambda: 7), 7)
        self.assertIn("aviso: aba 6.1 falhou", saida.getvalue())

    def test_sem_as_fontes_novas_o_resto_sai_inteiro_e_os_campos_novos_ficam_de_fora(self):
        doc = df.montar(anexo_minimo(self.MESES), bc_minimo(self.MESES), "anexo.zip", "http://exemplo")
        self.assertEqual(doc["dpf"], [100.0, 100.0, 100.0])
        for campo in (*df.MENSAIS_NOVOS, "caixa", "vencimentos"):
            self.assertNotIn(campo, doc)

    def test_o_campo_que_faltou_volta_da_copia_anterior_alinhado_aos_meses_novos(self):
        bc = bc_minimo(self.MESES) | {4513: {m: 60.0 for m in self.MESES}, 432: None, 3546: None, 13522: None}
        doc = df.montar(anexo_minimo(self.MESES), bc, "anexo.zip", "http://exemplo")
        anterior = {"meses": ["2014-01", "2014-02"], "dlsp_pib": [1.0, 2.0], "selic": [10.5, 10.75],
                    "caixa": {"valor": [None, 300.0], "meses": [None, 5.5]},
                    "vencimentos": {"fechamento": "2014-02", "anos": {"2015": 9.9}, "meses": [["2015-01", 9.9]], "total": 9.9}}
        mantidos = df.manter_anteriores(doc, anterior)
        self.assertEqual(mantidos, ["selic", "caixa", "vencimentos"])
        self.assertEqual(doc["dlsp_pib"], [60.0, 60.0, 60.0])           # veio da fonte: não é trocado
        self.assertEqual(doc["selic"], [10.5, 10.75, None])            # o mês novo fica sem dado
        self.assertEqual(doc["caixa"], {"valor": [None, 300.0, None], "meses": [None, 5.5, None]})
        self.assertEqual(doc["vencimentos"], anterior["vencimentos"])
        self.assertNotIn("ipca12", doc)                                 # a cópia anterior também não tinha

    def test_sem_copia_anterior_nada_e_mantido(self):
        doc = df.montar(anexo_minimo(self.MESES), bc_minimo(self.MESES), "anexo.zip", "http://exemplo")
        self.assertEqual(df.manter_anteriores(doc, None), [])


class VersaoAnterior(unittest.TestCase):
    """Quando uma fonte falha, vale a versão anterior mais nova: a publicada (espelho) ou a versionada."""

    VERSIONADA = {"rmd": {"mes": "2026-10"}, "gerado_em": "2026-11-30T20:00:00+00:00", "meses": ["2026-10"],
                  "dpf": [9500.0], "selic": [13.75]}
    PUBLICADA = {"rmd": {"mes": "2026-12"}, "gerado_em": "2027-01-28T09:00:00+00:00", "meses": ["2026-12"],
                 "dpf": [9700.0], "selic": [13.25]}

    def test_a_mais_nova_vem_primeiro_pelo_mes_do_relatorio(self):
        versoes = df.anteriores(self.VERSIONADA, self.PUBLICADA)
        self.assertEqual([origem for origem, _ in versoes], ["do espelho", "da cópia versionada"])
        mais_velha = self.PUBLICADA | {"rmd": {"mes": "2026-09"}}
        self.assertEqual(df.anteriores(self.VERSIONADA, mais_velha)[0][0], "da cópia versionada")

    def test_no_mesmo_mes_vale_a_gerada_por_ultimo(self):
        mesma = self.VERSIONADA | {"gerado_em": "2026-12-01T00:00:00+00:00"}
        self.assertEqual(df.anteriores(self.VERSIONADA, mesma)[0][0], "do espelho")

    def test_sem_o_espelho_fica_a_versionada_e_sem_nenhuma_nao_ha_anterior(self):
        self.assertEqual(df.anteriores(self.VERSIONADA, None), [("da cópia versionada", self.VERSIONADA)])
        self.assertEqual(df.anteriores(None, None), [])

    def test_o_espelho_que_nao_responde_ou_responde_outra_coisa_e_ignorado(self):
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            with mock.patch.object(df, "_get", side_effect=OSError("fora do ar")):
                self.assertIsNone(df.versao_publicada())
            with mock.patch.object(df, "_get", return_value=b'{"erro": "nao encontrado"}'):
                self.assertIsNone(df.versao_publicada())
            with mock.patch.object(df, "_get", return_value=json.dumps(self.PUBLICADA).encode()):
                self.assertEqual(df.versao_publicada(), self.PUBLICADA)
        self.assertIn("aviso: a versão publicada no espelho falhou", saida.getvalue())

    def test_o_campo_que_faltou_vem_da_mais_nova_e_so_o_que_ela_nao_tem_vem_da_outra(self):
        doc = {"meses": ["2026-12", "2027-01"]}
        versionada = self.VERSIONADA | {"ipca12": [4.63]}
        for _, anterior in df.anteriores(versionada, self.PUBLICADA):
            df.manter_anteriores(doc, anterior)
        self.assertEqual(doc["selic"], [13.25, None])     # da publicada, que é a mais nova
        self.assertEqual(doc["ipca12"], [None, None])     # só a versionada tinha, e de um mês que saiu da janela

    def test_se_o_tesouro_falhar_a_pagina_fica_com_a_versao_publicada_e_nao_com_a_de_meses_atras(self):
        import tempfile, urllib.error
        from pathlib import Path
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            versionada, saida = raiz / "referencia.json", raiz / "site" / "divida.json"
            antiga = self.VERSIONADA | {"paises": {"ano": 2025, "lista": []}, "estados": {"ano": 2025}}
            versionada.write_text(json.dumps(antiga), encoding="utf-8")
            with mock.patch.object(df, "REFERENCIA", versionada), mock.patch.object(df, "SAIDA", saida), \
                 mock.patch.object(df.c, "RAIZ", raiz), mock.patch("sys.argv", ["divida-federal"]), \
                 mock.patch.object(df, "baixar_anexo", side_effect=urllib.error.URLError("fora do ar")), \
                 mock.patch.object(df, "_get", return_value=json.dumps(self.PUBLICADA).encode()), \
                 contextlib.redirect_stdout(io.StringIO()) as tela:
                df.main()
            saiu = json.loads(saida.read_text(encoding="utf-8"))
            self.assertEqual(saiu["rmd"]["mes"], "2026-12")
            self.assertEqual(json.loads(versionada.read_text(encoding="utf-8")), antiga)   # não é tocada
            self.assertIn("download falhou no Tesouro", tela.getvalue())
            self.assertIn("usando a versão do espelho, de 2026-12", tela.getvalue())
            # o que a publicada não tem (um campo que entrou depois dela) vem da versionada
            self.assertEqual(saiu["paises"], {"ano": 2025, "lista": []})
            self.assertEqual(saiu["estados"], {"ano": 2025})
            self.assertIn("completada com a versão da cópia versionada: paises, estados", tela.getvalue())


FMI_XML = b"""<?xml version='1.0' encoding='UTF-8'?>
<message:StructureSpecificData xmlns:message="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message">
<message:DataSet>
<Series COUNTRY="BRA" INDICATOR="GGXWDG_NGDP" COUNTRY_UPDATE_DATE="9/24/2026"><Obs TIME_PERIOD="2024" OBS_VALUE="87.0"/><Obs TIME_PERIOD="2025" OBS_VALUE="93.329176"/></Series>
<Series COUNTRY="BRA" INDICATOR="GGXCNL_NGDP" COUNTRY_UPDATE_DATE="9/24/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="-7.428805"/></Series>
<Series COUNTRY="BRA" INDICATOR="GGXONLB_NGDP" COUNTRY_UPDATE_DATE="9/24/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="-0.134374"/></Series>
<Series COUNTRY="JPN" INDICATOR="GGXWDG_NGDP" COUNTRY_UPDATE_DATE="10/2/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="204.775338"/></Series>
<Series COUNTRY="JPN" INDICATOR="GGXCNL_NGDP" COUNTRY_UPDATE_DATE="10/2/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="-0.709152"/></Series>
<Series COUNTRY="JPN" INDICATOR="GGXONLB_NGDP" COUNTRY_UPDATE_DATE="10/2/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="-0.511233"/></Series>
<Series COUNTRY="CHL" INDICATOR="GGXWDG_NGDP" COUNTRY_UPDATE_DATE="9/1/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="42.0"/></Series>
<Series COUNTRY="NOR" INDICATOR="GGXWDG_NGDP" COUNTRY_UPDATE_DATE="9/1/2026"><Obs TIME_PERIOD="2025" OBS_VALUE="40.0"/></Series>
</message:DataSet>
</message:StructureSpecificData>"""


class OutrosPaises(unittest.TestCase):
    def test_divida_e_juros_do_ano_da_maior_divida_para_a_menor(self):
        p = df.ler_fmi(FMI_XML, 2025)
        self.assertEqual(p["lista"], [["JPN", "Japão", 204.8, 0.2], ["BRA", "Brasil", 93.3, 7.3]])
        self.assertEqual((p["ano"], p["atualizado"]), (2025, "2026-10"))

    def test_pais_sem_os_tres_numeros_ou_fora_da_lista_fica_de_fora(self):
        codigos = [linha[0] for linha in df.ler_fmi(FMI_XML, 2025)["lista"]]
        self.assertNotIn("CHL", codigos)
        self.assertNotIn("NOR", codigos)

    def test_a_posicao_do_brasil_e_entre_todos_os_paises_com_os_tres_numeros(self):
        # um país de fora da lista (Egito) que paga mais juros, um grupo do FMI e o México, que não conta
        extra = FMI_XML.replace(b"</message:DataSet>", b"""
<Series COUNTRY="EGY" INDICATOR="GGXWDG_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="85.0"/></Series>
<Series COUNTRY="EGY" INDICATOR="GGXCNL_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="-11.0"/></Series>
<Series COUNTRY="EGY" INDICATOR="GGXONLB_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="-1.2"/></Series>
<Series COUNTRY="G110" INDICATOR="GGXWDG_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="300.0"/></Series>
<Series COUNTRY="G110" INDICATOR="GGXCNL_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="-20.0"/></Series>
<Series COUNTRY="G110" INDICATOR="GGXONLB_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="0.0"/></Series>
<Series COUNTRY="MEX" INDICATOR="GGXWDG_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="250.0"/></Series>
<Series COUNTRY="MEX" INDICATOR="GGXCNL_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="-15.0"/></Series>
<Series COUNTRY="MEX" INDICATOR="GGXONLB_NGDP"><Obs TIME_PERIOD="2025" OBS_VALUE="0.0"/></Series>
</message:DataSet>""")
        p = df.ler_fmi(extra, 2025)
        self.assertEqual({k: p["mundo"][k] for k in ("n", "divida", "juros")}, {"n": 3, "divida": 2, "juros": 2})   # Japão, Brasil e Egito
        self.assertEqual(p["mundo"]["pontos"], [["EGY", 85.0, 9.8], ["BRA", 93.3, 7.3], ["JPN", 204.8, 0.2]])   # um ponto por país
        self.assertEqual([linha[0] for linha in p["lista"]], ["JPN", "BRA"])  # o Egito conta, mas não é do G20
        self.assertEqual(df.ler_fmi(FMI_XML, 2025)["mundo"], {"n": 2, "divida": 2, "juros": 1, "pontos": [["BRA", 93.3, 7.3], ["JPN", 204.8, 0.2]]})

    def test_sem_o_brasil_falha(self):
        with self.assertRaises(ValueError):
            df.ler_fmi(FMI_XML, 2024)

    def test_se_o_fmi_falhar_fica_a_comparacao_da_copia_anterior(self):
        anterior = {"meses": ["2026-09"], "paises": df.ler_fmi(FMI_XML, 2025)}
        doc = {"meses": ["2026-09", "2026-10"]}
        self.assertEqual(df.manter_anteriores(doc, anterior), ["paises"])
        self.assertEqual(doc["paises"], anterior["paises"])


class Referencia(unittest.TestCase):
    """A cópia versionada tem os campos novos, no formato que a página espera."""

    def setUp(self):
        self.doc = json.loads(df.REFERENCIA.read_text(encoding="utf-8"))

    def test_as_listas_mensais_seguem_os_meses(self):
        n = len(self.doc["meses"])
        for campo in df.MENSAIS_NOVOS:
            self.assertEqual(len(self.doc[campo]), n, campo)
            self.assertIsNotNone(self.doc[campo][-1], campo)
        self.assertEqual({k: len(v) for k, v in self.doc["caixa"].items()}, {"valor": n, "meses": n})

    def test_os_vencimentos_fecham(self):
        v = self.doc["vencimentos"]
        self.assertEqual(v["fechamento"], self.doc["rmd"]["mes"])
        self.assertAlmostEqual(sum(v["anos"].values()), v["total"], delta=0.5)
        self.assertEqual(len(v["meses"]), 6)
        self.assertEqual(v["meses"], sorted(v["meses"], key=lambda mv: -mv[1]))


if __name__ == "__main__":
    unittest.main()
