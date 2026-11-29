"""Testes das obras paradas (obras_paradas.py), sem rede: a cidade pelo nome, o "desde quando", o destino e a
ligação com os convênios do Transferegov.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import openpyxl

from orcamento_pipeline import obras_paradas as op

CAB = ["Data base", "Base de dados", "Empreendimento", "Núm. Instrumento", "Situação", "Local", "Exec. física",
       "Exec. financeira", "Valor Investimento", "Valor Desbloqueado", "Setor", "Repassador", "Causa da paralisação",
       "Obra PAC", "Pacto", "ID", "Situação origem"]
CIDADES = {("CE", "CARNAUBAL"): 2303402, ("RN", "BOA SAUDE"): 2405306, ("PB", "JOAO PESSOA"): 2507507}


def obra(id_, situacao, local, valor=100.0, base="SIMEC", nome="(1004938) PAC 2 - Quadra - Carnaubal - CE",
         origem="PARALISADA", causa=None):
    return [dt.datetime(2026, 4, 1), base, nome, "PAC2 6364/2013", situacao, local, 0.83, 0.64, valor, valor / 2,
            "Educação", "Fundo Nacional de Desenvolvimento da Educação", causa, "Não", "Manifestou interesse em repactuar",
            id_, origem]


def gravar(pasta: Path, data: str, linhas: list[list]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(CAB)
    for r in linhas:
        ws.append(r)
    ws.append(["Filtros aplicados:\nData base é abr/26"])  # a linha que o Power BI põe no fim
    wb.save(pasta / f"obras-{data}.xlsx")


class TestObrasParadas(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        self.cidades = mock.patch.object(op, "_cidades", return_value=CIDADES)
        self.cidades.start()
        # Sem rede: a lista do SISMOB Cidadão (o código da página de cada obra da Saúde) fica vazia.
        self.sismob = mock.patch.object(op, "_sismob", return_value={})
        self.sismob.start()
        # Nem o Portal Cidadão do DNIT (em qual painel cada contrato abre).
        self.dnit = mock.patch.object(op, "_dnit", side_effect=lambda contratos: dict.fromkeys(contratos, ""))
        self.dnit.start()
        # Nem o PNCP (os contratos do DNIT publicados desde 2023).
        self.pncp = mock.patch.object(op, "_pncp_dnit", return_value=[])
        self.pncp.start()
        self.obrasgov = mock.patch.object(op, "_obrasgov_dnit", side_effect=lambda contratos: {c[3:]: [] for c in contratos})
        self.obrasgov.start()
        self.codevasf = mock.patch.object(op, "_pncp_codevasf", return_value=[])
        self.codevasf.start()

    def tearDown(self) -> None:
        self.cidades.stop()
        self.sismob.stop()
        self.dnit.stop()
        self.pncp.stop()
        self.obrasgov.stop()
        self.codevasf.stop()

    def test_casar_pncp(self) -> None:
        # O "15" do TCU é a superintendência do MA (pelas obras do próprio TCU); a nota de empenho com o mesmo número
        # não conta; o contrato de outro estado com o mesmo número também não; o par sem nada em comum cai.
        linhas = [
            {"Núm. Instrumento": "15 00807/2024", "Local": "Carnaubal/CE", "Empreendimento": "Restauração do pavimento da BR-222",
             "Valor Investimento": 600_000_000},
            {"Núm. Instrumento": "15 00999/2023", "Local": "Carnaubal/CE", "Empreendimento": "Manutenção da rodovia BR-135",
             "Valor Investimento": 50_000_000},
        ]
        cidades = {("CE", "CARNAUBAL"): 2303402}
        contrato = lambda num, ano, seq, uf, tipo, objeto, valor: {
            "numeroContratoEmpenho": num, "anoContrato": ano, "sequencialContrato": seq, "unidadeOrgao": {"ufSigla": uf},
            "tipoContrato": {"nome": tipo}, "objetoContrato": objeto, "valorGlobal": valor}
        pncp = [
            contrato("00807", 2024, 733, "CE", "Contrato (termo inicial)", "Obras de restauração do pavimento na BR-222", 622_820_241),
            contrato("00807", 2024, 12, "CE", "Empenho", "Aquisição de caixa acústica", 900),
            contrato("00807", 2024, 99, "SP", "Contrato (termo inicial)", "Restauração do pavimento na BR-116", 300_000_000),
            contrato("00999", 2023, 5, "CE", "Contrato (termo inicial)", "Aquisição de água mineral", 5_000),
        ]
        self.assertEqual(op._casar_pncp(linhas, pncp, cidades), {"15 00807/2024": f"{op.CNPJ_DNIT}/2024/733"})
        self.tmp.cleanup()

    def test_casar_obrasgov(self) -> None:
        # O ObrasGov acha "00922/2020" em várias superintendências: vale a que cita o estado da obra no objeto. O
        # contrato sem candidato que faça sentido (objeto e valor diferentes) fica sem link.
        linhas = [
            {"Núm. Instrumento": "01 00922/2020", "Local": "Belém/PA", "Empreendimento": "Manutenção rodoviária da BR-316",
             "Valor Investimento": 20_000_000},
            {"Núm. Instrumento": "01 00500/2019", "Local": "Belém/PA", "Empreendimento": "Manutenção rodoviária da BR-010",
             "Valor Investimento": 20_000_000},
        ]
        cidades = {("PA", "BELEM"): 1501402}
        cands = {
            "00922/2020": [{"id": 96469, "objeto": "Manutenção rodoviária BR-316/PA", "valor": 19_000_000},
                           {"id": 10, "objeto": "Manutenção rodoviária BR-101/ES", "valor": 21_000_000}],
            "00500/2019": [{"id": 11, "objeto": "Aquisição de mobiliário", "valor": 3_000}],
        }
        self.assertEqual(op._casar_obrasgov(linhas, cands, cidades), {"01 00922/2020": 96469})
        r = {"Base de dados": "DNIT", "Núm. Instrumento": "01 00922/2020"}
        self.assertEqual(op._pagina(r, {}, {"01 00922/2020": ""}, {}, {"01 00922/2020": 96469}), "cgov:96469")
        self.tmp.cleanup()

    def test_casar_codevasf(self) -> None:
        # O número do ID do TCU é o do PNCP; nota de empenho não conta, número repetido também não.
        c = lambda num, ano, seq, tipo="Contrato (termo inicial)": {  # noqa: E731
            "numeroContratoEmpenho": num, "anoContrato": ano, "sequencialContrato": seq, "tipoContrato": {"nome": tipo}}
        pncp = [c("0.0275.00", 2024, 105), c("0.0275.00", 2024, 7, "Empenho"), c("4.0031.00", 2025, 1), c("4.0031.00", 2025, 2)]
        casados = op._casar_codevasf(pncp)
        self.assertEqual(casados, {"0.0275.00/2024": f"{op.CNPJ_CODEVASF}/2024/105"})
        r = {"Base de dados": "CODEVASF", "ID": "CODEVASF-0.0275.00/2024", "Núm. Instrumento": None}
        self.assertEqual(op._pagina(r, {}, codevasf=casados), f"pncp:{op.CNPJ_CODEVASF}/2024/105")
        self.assertIsNone(op._pagina({**r, "ID": "CODEVASF-4.0031.00/2025"}, {}, codevasf=casados))
        for base, id_ in (("SESU", "SESU-14828"), ("SETEC", "SETEC-57531"), ("SIMEC-Outros", "SIMEC-Outros-31573")):
            self.assertEqual(op._pagina({"Base de dados": base, "ID": id_}, {}), f"mec:{id_.rsplit('-', 1)[1]}")
        self.tmp.cleanup()

    def test_local(self) -> None:
        self.assertEqual(op._local("Carnaubal/CE", CIDADES), ("CE", 2303402))
        self.assertEqual(op._local("Januário Cicco/RN", CIDADES), ("RN", 2405306))  # nome antigo
        self.assertEqual(op._local("RS", CIDADES), ("RS", None))                    # obra do DNIT, só a UF
        self.assertEqual(op._local("Lugar Nenhum/CE", CIDADES), ("CE", None))

    def test_nome(self) -> None:
        self.assertEqual(op._nome("(1004938) PAC 2 - Quadra"), "PAC 2 - Quadra")
        self.assertEqual(op._nome("(EP) (29040) Vila Olímpica"), "Vila Olímpica")
        self.assertEqual(op._nome("urbanizacao  do   rio"), "Urbanizacao do rio")

    def test_montar(self) -> None:
        gravar(self.pasta, "2024-04", [obra("A", "Paralisada", "Carnaubal/CE"), obra("B", "Paralisada", "Carnaubal/CE"),
                                       obra("C", "Em execução", "João Pessoa/PB")])
        gravar(self.pasta, "2025-04", [obra("A", "Paralisada", "Carnaubal/CE"), obra("B", "Em execução", "Carnaubal/CE"),
                                       obra("C", "Paralisada", "João Pessoa/PB"), obra("D", "Paralisada", "RS", base="DNIT")])
        gravar(self.pasta, "2026-04", [
            obra("A", "Paralisada", "Carnaubal/CE", valor=300),
            obra("B", "Paralisada", "Carnaubal/CE", valor=200, origem="LICITAÇÃO", causa="Outros"),
            obra("C", "Concluída", "João Pessoa/PB"),
            obra("E", "Em execução", "João Pessoa/PB"),
            obra("F", "Paralisada", "RS", base="DNIT", causa="Abandono da empresa"),
        ])
        doc = op.montar(self.pasta, transferegov=False)

        self.assertEqual(doc["data_base"], "2026-04")
        b = doc["brasil"]
        self.assertEqual(b["total"][:2], [3, 600.0])
        self.assertEqual(b["ativas"], 4)
        self.assertEqual(b["sem_cidade"][0], 1)
        # A: parada nas três datas; B: voltou a andar em 2025 e parou de novo; F: só em 2026.
        desde = {o[5]: o[9] for o in doc["mun"]["2303402"][4]}  # pelo valor: A custa 300, B custa 200
        self.assertEqual(desde, {300.0: "2024-04", 200.0: "2026-04"})
        self.assertEqual(dict((d, n) for d, n, *_ in b["desde"]), {"2024-04": 1, "2026-04": 2})
        # Das 3 paradas de 2025: A continua, C ficou pronta, D saiu da lista.
        self.assertEqual(dict(b["destino"]["situacoes"]), {"Paralisada": 1, "Concluída": 1, "Saiu da lista": 1})
        # Carnaubal: 2 paradas de 2 ativas; João Pessoa: nenhuma parada, então fora de "mun".
        self.assertEqual(doc["mun"]["2303402"][:4], [2, 500.0, 250.0, 2])
        self.assertNotIn("2507507", doc["mun"])
        # "Outros" não é causa; a situação no órgão fica guardada.
        obras = {o[5]: o for o in doc["mun"]["2303402"][4]}
        self.assertIsNone(obras[200.0][7])
        self.assertEqual(obras[200.0][8], "Licitação")
        self.assertEqual(doc["uf"]["RS"]["sem_cidade"][0][7], "Abandono da empresa")
        # Em andamento (em execução + paradas): A, B, E e F. [obras, previsto, liberado, paradas, previsto das paradas]
        em = b["andamento"]
        self.assertEqual(em["total"], [4, 700.0, 350.0, 3, 600.0])
        self.assertEqual(em["setor"], [["Educação", 4, 700.0, 350.0, 3, 600.0]])
        self.assertEqual(em["uf"], {"CE": [2, 500.0, 250.0, 2, 500.0], "PB": [1, 100.0, 50.0, 0, 0], "RS": [1, 100.0, 50.0, 1, 100.0]})
        self.assertEqual([o[4] for o in em["maiores"]], [300.0, 200.0, 100.0, 100.0])
        self.assertEqual(em["maiores"][0][8], 1)

    def test_pagina_da_obra(self) -> None:
        # A página pública da obra no sistema de origem: FNDE pelo código, SISMOB pelo número da proposta casado
        # com o portal, e o convênio de seis dígitos no Portal da Transparência. O resto fica sem link.
        sismob = {"12593563000124001": 182767}
        dnit = {"08 00031/2015": "m", "16 00614/2013": "c", "15 00807/2024": ""}
        casos = [
            ({"Base de dados": "DNIT", "ID": "DNIT-1", "Núm. Instrumento": "08 00031/2015"}, "dnitm:08 00031/2015"),
            ({"Base de dados": "DNIT", "ID": "DNIT-7411", "Núm. Instrumento": "16 00614/2013"}, "dnitc:16 00614/2013"),
            ({"Base de dados": "SIMEC", "ID": "SIMEC-1081892", "Núm. Instrumento": "201802816"}, "fnde:1081892"),
            ({"Base de dados": "SISMOB", "ID": "SISMOB-12593563000124001", "Núm. Instrumento": None}, "sismob:182767"),
            ({"Base de dados": "SISMOB", "ID": "SISMOB-99999999000124001", "Núm. Instrumento": None}, None),
            ({"Base de dados": "CAIXA", "ID": "CAIXA-1098301", "Núm. Instrumento": "968765"}, "tg:968765"),
            ({"Base de dados": "DNIT", "ID": "DNIT-11776", "Núm. Instrumento": "15 00807/2024"}, None),
            ({"Base de dados": "SESU", "ID": "SESU-14828", "Núm. Instrumento": None}, "mec:14828"),
        ]
        for linha, esperado in casos:
            self.assertEqual(op._pagina(linha, sismob, dnit), esperado, linha["ID"])

    def test_todas_as_obras(self) -> None:
        gravar(self.pasta, "2026-04", [
            obra("A", "Paralisada", "Carnaubal/CE", valor=300),
            obra("B", "Cancelada", "Carnaubal/CE", valor=900),
            obra("C", "Concluída", "João Pessoa/PB"),
            obra("E", "Em execução", "Lugar Nenhum/PB", valor=50),
            obra("F", "Em execução", "RS", base="DNIT"),
            obra("G", "Em execução", None),
        ])
        doc, todas = op.montar_tudo(self.pasta, transferegov=False)
        self.assertEqual(doc["brasil"]["total"][0], 1)  # o documento das paradas não muda
        self.assertEqual(list(todas["uf"]), ["CE", "PB", "RS", op.SEM_UF])
        self.assertEqual(todas["situacoes"], ["Em execução", "Paralisada", "Concluída", "Cancelada"])
        # No estado, da mais cara para a mais barata; a cancelada entra.
        # [nome, cidade, ibge, tipo, quem paga, situação, % feito, previsto, liberado, PAC]
        self.assertEqual(todas["uf"]["CE"], [
            ["PAC 2 - Quadra - Carnaubal - CE", "Carnaubal", 2303402, 0, 0, 3, 83, 900.0, 450.0, 0],
            ["PAC 2 - Quadra - Carnaubal - CE", "Carnaubal", 2303402, 0, 0, 1, 83, 300.0, 150.0, 0],
        ])
        self.assertEqual(todas["setores"], ["Educação"])
        self.assertEqual(todas["quem_paga"], ["FNDE (Educação)"])
        # Cidade que não casa fica com o nome e sem código; obra só com a UF fica sem cidade.
        self.assertEqual(todas["uf"]["PB"][1][1:3], ["Lugar Nenhum", None])
        self.assertEqual(todas["uf"]["RS"][0][1:3], [None, None])

        saida = self.pasta / "site"
        indice = op.gravar_todas(todas, saida)
        self.assertEqual(sorted(a.name for a in saida.glob("*.json")),
                         ["CE.json", "PB.json", "RS.json", "indice.json", f"{op.SEM_UF}.json"])
        self.assertEqual(indice["total"], [6, 1550.0, 775.0])
        self.assertEqual(indice["por_situacao"], [3, 1, 1, 1])
        self.assertEqual(indice["uf"]["CE"], [2, 1200.0, 600.0])
        self.assertEqual(json.loads((saida / "CE.json").read_text(encoding="utf-8"))["obras"], todas["uf"]["CE"])
        # Gravar de novo apaga o estado que saiu da lista.
        del todas["uf"]["RS"]
        op.gravar_todas(todas, saida)
        self.assertFalse((saida / "RS.json").exists())

    def test_situacao_nova(self) -> None:
        gravar(self.pasta, "2026-04", [obra("A", "Paralisada", "Carnaubal/CE"), obra("B", "Suspensa", "Carnaubal/CE")])
        with self.assertRaises(SystemExit):
            op.montar_tudo(self.pasta, transferegov=False)

    def test_ultima_so_com_paralisadas(self) -> None:
        gravar(self.pasta, "2026-04", [obra("A", "Paralisada", "Carnaubal/CE")])
        with self.assertRaises(SystemExit):
            op.montar(self.pasta, transferegov=False)

    def test_transferegov(self) -> None:
        numeros = {"A": "900001", "B": "900002", "C": "900003"}
        convenios = [
            {"NR_CONVENIO": "900001", "ID_PROPOSTA": "1", "DIA_ASSIN_CONV": "18/11/2021", "DIA_FIM_VIGENC_CONV": "30/11/2027",
             "SIT_CONVENIO": "Em execução", "VL_GLOBAL_CONV": "265052,83", "VL_DESEMBOLSADO_CONV": "238856",
             "VL_SALDO_CONTA": "122310.72"},
            {"NR_CONVENIO": "900002", "ID_PROPOSTA": "2", "DIA_ASSIN_CONV": "", "DIA_FIM_VIGENC_CONV": "",
             "SIT_CONVENIO": "Em execução", "VL_GLOBAL_CONV": "1000", "VL_DESEMBOLSADO_CONV": "1000", "VL_SALDO_CONTA": "1000"},
            {"NR_CONVENIO": "900003", "ID_PROPOSTA": "3", "DIA_ASSIN_CONV": "01/02/2015", "DIA_FIM_VIGENC_CONV": "01/02/2020",
             "SIT_CONVENIO": "Prestação de Contas Concluída", "VL_GLOBAL_CONV": "100", "VL_DESEMBOLSADO_CONV": "80",
             "VL_SALDO_CONTA": "0"},
        ]
        propostas = [
            {"ID_PROPOSTA": "1", "UF_PROPONENTE": "CE", "COD_MUNIC_IBGE": "2303402", "NATUREZA_JURIDICA": op.MUNICIPAL},
            {"ID_PROPOSTA": "2", "UF_PROPONENTE": "SE", "COD_MUNIC_IBGE": "2800100", "NATUREZA_JURIDICA": op.MUNICIPAL},
            {"ID_PROPOSTA": "3", "UF_PROPONENTE": "CE", "COD_MUNIC_IBGE": "2303402", "NATUREZA_JURIDICA": op.MUNICIPAL},
        ]
        arquivos = {"siconv_convenio": convenios, "siconv_proposta": propostas,
                    "data_carga_siconv": [{"data_carga": "23/11/2026 06:35:40"}]}

        # O número do instrumento vem da coluna "Núm. Instrumento"; aqui, um por obra.
        def com_numero(linhas):
            for r in linhas:
                if len(r) == len(CAB) and r[15] in numeros:
                    r[3] = numeros[r[15]]
            return linhas

        gravar(self.pasta, "2026-04", com_numero([
            obra("A", "Paralisada", "Carnaubal/CE", base="CAIXA", valor=300),
            obra("B", "Paralisada", "João Pessoa/PB", base="CAIXA", valor=200),  # convênio de outro estado
            obra("C", "Paralisada", "CE", base="FUNASA", valor=100),             # sem cidade no TCU
            obra("D", "Em execução", "Carnaubal/CE"),
        ]))
        with mock.patch.object(op, "_linhas_tg", side_effect=lambda nome, forcar=False: iter(arquivos[nome])):
            doc = op.montar(self.pasta)

        tg = doc["brasil"]["transferegov"]
        self.assertEqual(tg["data"], "2026-11-23")
        # A e C ligadas; B descartada (o convênio é de Sergipe, a obra da Paraíba).
        self.assertEqual(tg["total"][0], 2)
        self.assertEqual(tg["total"][2], 238936.0)
        carnaubal = {t[5]: t for t in doc["mun"]["2303402"][4]}
        self.assertEqual(carnaubal[300.0][12], ["900001", 2021, "2027-11-30", "Em execução", 265052.83, 238856.0, 122310.72])
        # C não tinha cidade no TCU e ganhou a da prefeitura que assinou.
        self.assertIn(100.0, carnaubal)
        self.assertIsNone({t[5]: t for t in doc["mun"]["2507507"][4]}[200.0][12])
        self.assertEqual(doc["uf"]["CE"]["transferegov"][0], 2)
        self.assertEqual(tg["maiores_saldo"][0][12][0], "900001")

        # A atualização de cada publicação troca só os valores.
        novo = dict(convenios[0], VL_DESEMBOLSADO_CONV="250000", VL_SALDO_CONTA="0")
        n = op.atualizar_tg(doc, {"900001": novo, "900003": convenios[2]}, "2026-11-24")
        self.assertEqual(n, 2)
        self.assertEqual(tg["data"], "2026-11-24")
        self.assertEqual(tg["total"][2:], [250080.0, 0.0])
        self.assertEqual({t[5]: t for t in doc["mun"]["2303402"][4]}[300.0][12][5], 250000.0)


if __name__ == "__main__":
    unittest.main()
