"""A Defesa e os militares (defesa.py): a leitura de cada fonte e as contas do arquivo de referência."""

from __future__ import annotations

import copy
import json
import unittest

import duckdb

from orcamento_pipeline import defesa as df


def tabela(linhas: list[tuple]) -> duckdb.DuckDBPyConnection:
    """Uma tabela `despesa` mínima: (ano, órgão superior, órgão, ação, grupo de despesa, pago em R$)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE despesa (ano INTEGER, orgao_superior_cod VARCHAR, orgao VARCHAR, acao_cod VARCHAR, acao VARCHAR, "
                "gnd_cod VARCHAR, realizado DECIMAL(18,2), orgao_superior VARCHAR)")
    nomes = {"52000": "Ministério da Defesa", "26000": "Ministério da Educação", "73000": "Ministério da Gestão, da Inovação e dos Serviços"}
    con.executemany("INSERT INTO despesa VALUES (?, ?, ?, ?, 'NOME DA ACAO', ?, ?, ?)", [(*l, nomes[l[1]]) for l in linhas])
    return con


class Orcamento(unittest.TestCase):
    def setUp(self):
        self.con = tabela([
            (2025, "52000", "Comando do Exército", "2867", "1", 30e9),
            (2025, "52000", "Comando do Exército", "214H", "1", 20e9),
            (2025, "52000", "Comando da Marinha", "0179", "1", 10e9),
            (2025, "52000", "Comando da Marinha", "20TP", "1", 2e9),      # servidores civis
            (2025, "52000", "Comando da Aeronáutica", "2000", "3", 5e9),
            (2025, "52000", "Fundo Aeronáutico", "14T0", "4", 3e9),
            (2025, "52000", "Comando da Marinha - Fundo Naval", "00QJ", "5", 1e9),
            (2025, "52000", "Ministério da Defesa - Unidades com vínculo direto", "0284", "6", 1e9),
            (2025, "26000", "Ministério da Educação", "20TP", "1", 28e9),  # outro ministério: só entra no pessoal da União
            (2025, "73000", "Ministério da Gestão", "214H", "1", 1e9),     # inativo militar pago por outro ministério
        ])
        self.lido = df.ler_orcamento(self.con, [2025], {"base": 2025, "fatores": {"2025": 1.0}})

    def test_separa_ativa_reserva_pensoes_e_o_resto(self):
        o = self.lido
        self.assertEqual([o[k][0] for k in ("total", "pessoal", "ativa", "reserva", "pensoes")], [72.0, 62.0, 30.0, 20.0, 10.0])
        self.assertEqual([o[k][0] for k in ("civis_outros", "dia_a_dia", "investimento", "inversoes", "divida_outros")], [2.0, 5.0, 3.0, 1.0, 2.0])

    def test_o_pessoal_da_uniao_conta_todos_os_ministerios(self):
        self.assertEqual(self.lido["pessoal_uniao"], [91.0])

    def test_junta_cada_forca_com_os_seus_fundos(self):
        forcas = {f["id"]: f for f in self.lido["forcas"]}
        self.assertEqual(forcas["exercito"]["gasto"], 50.0)
        self.assertEqual((forcas["marinha"]["gasto"], forcas["marinha"]["pessoal"]), (13.0, 12.0))
        self.assertEqual((forcas["aeronautica"]["gasto"], forcas["aeronautica"]["investimento"]), (8.0, 3.0))

    def test_investimento_sai_com_nome_de_gente(self):
        self.assertEqual(self.lido["investimentos"], [{"acao": "14T0", "nome": "Caças (projeto FX-2)", "valor": 3.0}])

    def test_corrige_pela_inflacao(self):
        lido = df.ler_orcamento(self.con, [2025], {"base": 2025, "fatores": {"2025": 1.5}})
        self.assertEqual(lido["total_corrigido"], [108.0])

    def test_peso_no_orcamento_tira_a_divida_dos_dois_lados(self):
        # Defesa: 72 menos 1 de amortização. União: Defesa (71) + Educação (28) + Gestão (1).
        self.assertEqual((self.lido["sem_divida"], self.lido["uniao_sem_divida"]), ([71.0], [100.0]))

    def test_ministerios_do_maior_para_o_menor_com_a_defesa_dentro(self):
        self.assertEqual(self.lido["ministerios"], [{"cod": "52000", "nome": "Defesa", "valor": 71.0}, {"cod": "26000", "nome": "Educação", "valor": 28.0},
                                                    {"cod": "73000", "nome": "Gestão", "valor": 1.0}])
        self.assertEqual(self.lido["posicao_entre_ministerios"], 1)

    def test_nome_curto_do_ministerio(self):
        self.assertEqual(df.nome_curto("Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome"), "Desenvolvimento e Assistência Social")
        self.assertEqual(df.nome_curto("Ministério das Relações Exteriores"), "Relações Exteriores")
        self.assertEqual(df.nome_curto("Presidência da República"), "Presidência da República")

    def test_ano_sem_gasto_e_erro(self):
        with self.assertRaises(ValueError):
            df.ler_orcamento(self.con, [2024, 2025], {"base": 2025, "fatores": {"2024": 1.0, "2025": 1.0}})


def item(conta: str, coluna: str, valor: float) -> dict:
    return {"cod_conta": conta, "coluna": coluna, "valor": valor}


class RelatorioDoTesouro(unittest.TestCase):
    def test_militares_le_a_contribuicao_as_pensoes_e_os_inativos_liquidados(self):
        itens = [
            item("TotalReceitasRPPSFinanceiro", "PREVISÃO ATUALIZADA", 9.15e9),
            item("TotalReceitasRPPSFinanceiro", "RECEITAS REALIZADAS ATÉ O BIMESTRE / 2025", 9.57e9),
            item("TotalDasDespesasRPPSFinanceiro", "DESPESAS EMPENHADAS ATÉ O BIMESTRE / 2025", 28.3e9),
            item("TotalDasDespesasRPPSFinanceiro", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE / 2025", 28.21e9),
            item("TotalDasDespesasRPPSFinanceiro", "DESPESAS PAGAS ATÉ O BIMESTRE / 2025", 26.04e9),
            item("TotalDespesas", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE / 2025", 34.39e9),
        ]
        self.assertEqual(df.ler_militares(itens, 2025), {"contribuicao": 9.57, "pensoes": 28.21, "inativos": 34.39})

    def test_civis_separa_o_servidor_do_governo_e_nao_confunde_com_o_fundo_do_df(self):
        receita, despesa = "RECEITAS REALIZADAS ATÉ O BIMESTRE / 2025", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE / 2025"
        itens = [
            item("TotalReceitasRPPSPrevidenciario", receita, 42.51e9),
            item("ReceitaDeContribuicoesDosSeguradosPrevidenciario", receita, 18.73e9),
            item("ReceitaDeContribuicoesPatronalPrevidenciario", receita, 23.79e9),
            item("TotalDasDespesasRPPSPrevidenciario", despesa, 104.98e9),
            item("TotalReceitasRPPSPrevidenciarioFCDF", receita, 1.14e9),
            item("ReceitaDeContribuicoesDosSeguradosPrevidenciarioFCDF", receita, 0.26e9),
        ]
        self.assertEqual(df.ler_civis(itens, 2025), {"contribuicao": 42.51, "servidores": 18.73, "governo": 23.79, "beneficios": 104.98})

    def test_inss_vem_do_resumo(self):
        itens = [item("ReceitasPrevidenciariasRealizadasRGPSDemonstrativoSimplificado", "Até o Bimestre", 709.4e9),
                 item("DespesasPrevidenciariasLiquidadasRGPSDemonstrativoSimplificado", "Até o Bimestre", 1030.37e9),
                 item("DespesasPrevidenciariasPagasRGPSDemonstrativoSimplificado", "Até o Bimestre", 968.21e9)]
        self.assertEqual(df.ler_inss(itens), {"contribuicao": 709.4, "beneficios": 1030.37})

    def test_linha_que_sumiu_do_relatorio_e_erro(self):
        with self.assertRaises(ValueError):
            df.ler_militares([item("TotalReceitasRPPSFinanceiro", "RECEITAS REALIZADAS ATÉ O BIMESTRE / 2025", 9.57e9)], 2025)


class Folha(unittest.TestCase):
    def test_tipo_de_pensao_aguenta_o_acento_quebrado_da_fonte(self):
        self.assertEqual(df.tipo_de_pensao("Filha"), "filha")
        self.assertEqual(df.tipo_de_pensao("C\x8fnjuge / Vi\x9cva (o)"), "conjuge")
        self.assertEqual(df.tipo_de_pensao("Cônjuge / Viúva (o)"), "conjuge")
        self.assertEqual(df.tipo_de_pensao("Companheiro (a)"), "companheiro")
        self.assertEqual(df.tipo_de_pensao("Filho"), "outros")
        self.assertEqual(df.tipo_de_pensao("Filho(a) adotivo ou Enteado(a)"), "outros")

    def test_forca_pelo_nome_do_orgao(self):
        self.assertEqual(df.forca_de("Comando do Exército"), "exercito")
        self.assertEqual(df.forca_de("Fundo de Desenvolvimento do Ensino Profissional Marítimo"), "marinha")
        self.assertEqual(df.forca_de("Caixa de Financiamento Imobiliário da Aeronáutica"), "aeronautica")
        self.assertEqual(df.forca_de("Ministério da Defesa - Unidades com vínculo direto"), "outros")

    def test_ativa_junta_os_postos_equivalentes_das_tres_forcas(self):
        cadastro = {
            "1": {"DESCRICAO_CARGO": "Soldado-Recruta", "ORG_LOTACAO": "Comando do Exército"},
            "2": {"DESCRICAO_CARGO": "Marinheiro, Soldado Fuzileiro Naval", "ORG_LOTACAO": "Comando da Marinha"},
            "3": {"DESCRICAO_CARGO": "Capitão-de-Mar-e-Guerra", "ORG_LOTACAO": "Comando da Marinha"},
            "4": {"DESCRICAO_CARGO": "Coronel", "ORG_LOTACAO": "Comando da Aeronáutica"},
            "5": {"DESCRICAO_CARGO": "Cadete da AFA (último ano)", "ORG_LOTACAO": "Comando da Aeronáutica"},
        }
        bruto = {"1": 1621.0, "2": 2505.0, "3": 28000.0, "4": 30000.0, "5": 2456.0}
        # O coronel paga 12% (10,5 + 1,5: manteve a regra antiga); o capitão de mar e guerra, 10,5%.
        soma = df.somar_ativa(cadastro, bruto, {"3": 2940.0, "4": 3600.0})
        self.assertEqual(soma["mantem_regra"], 1)
        postos = {p["nome"]: p for p in soma["postos"]}
        self.assertEqual((soma["n"], soma["soldados"], soma["recrutas"]), (5, 2, 1))
        self.assertEqual(soma["por_forca"], {"exercito": 1, "marinha": 2, "aeronautica": 2})
        self.assertEqual((postos["Coronel"]["n"], postos["Coronel"]["mediana"]), (2, 29000))
        self.assertEqual(soma["outros_cargos"], {"cadete da afa (ultimo ano)": 1})

    def test_pensoes_por_tipo_e_por_ano_de_inicio_sem_guardar_ninguem(self):
        cadastro = {
            "1": {"TIPO_PENSAO": "Filha", "DATA_INICIO_PENSAO": "31/12/1948"},
            "2": {"TIPO_PENSAO": "Filha", "DATA_INICIO_PENSAO": "01/02/1995"},
            "3": {"TIPO_PENSAO": "C njuge / Vi va (o)", "DATA_INICIO_PENSAO": "10/10/2021"},
            "4": {"TIPO_PENSAO": "Pai", "DATA_INICIO_PENSAO": ""},
        }
        soma = df.somar_pensoes(cadastro, {"1": 5000.0, "2": 7000.0, "3": 12000.0}, {})
        self.assertEqual([(t["id"], t["n"]) for t in soma["tipos"]], [("filha", 2), ("conjuge", 1), ("companheiro", 0), ("outros", 1)])
        self.assertEqual(soma["tipos"][0]["mediana"], 6000)
        self.assertEqual(dict(soma["inicio"]), {"ate-1989": 1, "1990": 1, "2000": 0, "2010": 0, "2020": 1})
        self.assertEqual((soma["antes_1950"], soma["n"], soma["bruto"]), (1, 4, 0.0))
        self.assertNotIn("NOME", json.dumps(soma))


class Filhas(unittest.TestCase):
    def setUp(self):
        def filha(inicio, instituidor):
            return {"TIPO_PENSAO": "Filha", "DATA_INICIO_PENSAO": inicio, "CPF_INSTITUIDOR_PENSAO": "***.111.222-**", "NOME_INSTITUIDOR_PENSAO": instituidor}
        self.cadastro = {
            "1": filha("05/03/1988", "FULANO"), "2": filha("05/03/1988", "FULANO"),    # duas irmãs dividem a mesma pensão
            "3": filha("10/10/2024", "BELTRANO"), "4": filha("01/02/2025", "SICRANO"),
            "5": {"TIPO_PENSAO": "Filho", "DATA_INICIO_PENSAO": "01/01/2023"},
            "6": {"TIPO_PENSAO": "Filha", "DATA_INICIO_PENSAO": "01/06/2026", "CPF_INSTITUIDOR_PENSAO": "***.333.444-**", "NOME_INSTITUIDOR_PENSAO": "OUTRO"},
        }
        self.bruto = {"1": 2000.0, "2": 2000.0, "3": 8000.0, "4": 25000.0, "5": 3000.0, "6": 4000.0}
        # 13,5% (10,5 + 3) é a filha com pensão vitalícia; 10,5% é a que recebe até os 21 ou 24 anos.
        self.desconto = {"1": 270.0, "2": 270.0, "3": 1080.0, "4": 2625.0, "5": 315.0, "6": 420.0}
        self.filhas = df.somar_pensoes(self.cadastro, self.bruto, self.desconto)["filhas"]

    def test_vitalicia_e_quem_paga_o_adicional_de_tres_por_cento(self):
        self.assertEqual((self.filhas["n"], self.filhas["vitalicias"]["n"], self.filhas["vitalicias"]["bruto"]), (5, 3, 0.0))
        self.assertTrue(df.paga("3", 13.5, self.bruto, self.desconto))
        self.assertFalse(df.paga("6", 13.5, self.bruto, self.desconto))

    def test_conta_os_filhos_homens_a_parte(self):
        self.assertEqual(self.filhas["filhos"], 1)

    def test_irmas_do_mesmo_militar_contam_um_instituidor(self):
        self.assertEqual(self.filhas["instituidores"], 4)

    def test_inicio_antes_e_depois_de_2001_e_ano_a_ano_com_as_vitalicias_sem_o_ano_pela_metade(self):
        self.assertEqual((self.filhas["antes_2001"], self.filhas["desde_2001"]), (2, 3))
        self.assertEqual(self.filhas["por_ano"], [[2020, 0, 0], [2021, 0, 0], [2022, 0, 0], [2023, 0, 0], [2024, 1, 1], [2025, 1, 0]])

    def test_faixas_de_valor(self):
        self.assertEqual(dict(self.filhas["faixas"]), {"ate-3": 2, "3-6": 1, "6-10": 1, "10-20": 0, "mais-de-20": 1})

    def test_nenhum_nome_de_instituidor_sai(self):
        self.assertNotIn("FULANO", json.dumps(self.filhas))


class Paises(unittest.TestCase):
    def test_posicao_entre_todos_e_lista_do_g20_sem_os_agregados(self):
        def linha(pais, ano, valor):
            return {"countryiso3code": pais, "date": str(ano), "value": valor}
        linhas = [linha("BRA", 2024, 0.96), linha("BRA", 2025, 1.05), linha("USA", 2025, 3.12), linha("ARG", 2025, 0.56),
                  linha("ISL", 2025, 0.1), linha("WLD", 2025, 2.4), linha("PRT", 2025, None), linha("BRA", 2026, None)]
        lido = df.ler_paises(linhas, {"BRA", "USA", "ARG", "ISL", "PRT"})
        self.assertEqual((lido["ano"], lido["brasil"], lido["posicao"], lido["total"], lido["posicao_g20"]), (2025, 1.05, 2, 4, 2))
        self.assertEqual(lido["g20"], [["USA", "Estados Unidos", 3.12], ["BRA", "Brasil", 1.05], ["ARG", "Argentina", 0.56]])
        self.assertEqual(lido["mediana"], 0.81)


class Referencia(unittest.TestCase):
    """O arquivo versionado tem de fechar: é ele que a publicação copia para o site."""

    def setUp(self):
        self.doc = json.loads(df.REFERENCIA.read_text(encoding="utf-8"))

    def test_as_contas_fecham(self):
        self.assertEqual(df.conferir(self.doc), [])

    def test_nenhum_nome_ou_cpf_no_arquivo(self):
        texto = json.dumps(self.doc, ensure_ascii=False)
        self.assertNotIn("CPF", texto)
        self.assertNotIn("Id_SERVIDOR", texto)

    def test_parte_que_some_do_orcamento_e_erro(self):
        doc = copy.deepcopy(self.doc)
        doc["orcamento"]["pensoes"][-1] = 0.0
        self.assertTrue(any("as partes somam" in e or "zerada" in e for e in df.conferir(doc)))

    def test_tipos_de_pensao_tem_de_somar_o_total(self):
        doc = copy.deepcopy(self.doc)
        doc["pessoas"]["pensionistas"]["tipos"][0]["n"] += 1
        self.assertIn("folha: os tipos de pensão não somam o total de pensionistas", df.conferir(doc))

    def test_regras_conferidas_na_lei(self):
        r = json.loads(df.MANUAL.read_text(encoding="utf-8"))["regras"]
        self.assertEqual((r["aliquota_antes"], r["aliquota"], r["aliquota_desde"]), (7.5, 10.5, 2021))   # Lei 3.765, art. 3º-A
        self.assertEqual((r["anos_servico_antes"], r["anos_servico"]), (30, 35))                          # Lei 6.880, art. 97
        self.assertEqual((r["regra_antiga_adicional"], r["filhas_adicional"]), (1.5, 3))                  # MP 2.215-10, art. 31; Lei 3.765, art. 3º-A, § 3º
        # As alíquotas que o módulo usa para ler o desconto na folha são as mesmas.
        self.assertEqual((df.ALIQUOTA, df.ADICIONAL_REGRA_ANTIGA, df.ADICIONAL_FILHA_VITALICIA), (r["aliquota"], r["regra_antiga_adicional"], r["filhas_adicional"]))


if __name__ == "__main__":
    unittest.main()
