"""A análise da folha por ministério (analise_folha_ministerios.py): a leitura de cada fonte e as contas."""

from __future__ import annotations

import io
import json
import unittest
import zipfile

import duckdb

from orcamento_pipeline import analise_folha_ministerios as af

NOMES = {"52000": "Ministério da Defesa", "26000": "Ministério da Educação", "25000": "Ministério da Fazenda",
         "46000": "Ministério da Gestão e da Inovação em Serviços Públicos", "65000": "Ministério das Mulheres",
         "25201": "Banco Central do Brasil - Orçamento Fiscal e Seguridade Social"}


def tabela(linhas: list[tuple]) -> duckdb.DuckDBPyConnection:
    """Uma tabela `despesa` mínima: (ano, órgão superior, unidade orçamentária, ação, grupo, elemento, pago em R$)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE despesa (ano INTEGER, orgao_superior_cod VARCHAR, uo_cod VARCHAR, acao_cod VARCHAR, gnd_cod VARCHAR, "
                "elemento_cod VARCHAR, realizado DECIMAL(18,2), orgao_superior VARCHAR, uo VARCHAR)")
    con.executemany("INSERT INTO despesa VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'NOME DA UNIDADE')", [(*l, NOMES[l[1]]) for l in linhas])
    return con


class Orcamento(unittest.TestCase):
    def setUp(self):
        self.con = tabela([
            # 2024: a Fazenda ainda paga os próprios aposentados
            (2024, "25000", "25103", "20TP", "1", "11", 6e9),
            (2024, "25000", "25103", "0181", "1", "01", 3e9),
            (2024, "25000", "25103", "0181", "1", "03", 1e9),
            (2024, "52000", "52121", "2867", "1", "12", 4e9),
            (2024, "52000", "52121", "214H", "1", "01", 6e9),
            # 2025: os aposentados da Fazenda foram para a conta única, dentro da Gestão
            (2025, "25000", "25103", "20TP", "1", "11", 6e9),
            (2025, "25000", "25103", "09HB", "1", "13", 2e9),      # contribuição patronal: fora da conta
            (2025, "25000", "73901", "00WX", "1", "11", 1e9),      # fundo do Distrito Federal, dentro da Fazenda
            (2025, "25000", "73901", "00WX", "1", "01", 3e9),      # ação de "pessoal ativo" pagando aposentadoria
            (2025, "46000", "72146", "0181", "1", "01", 3e9),
            (2025, "46000", "72146", "0181", "1", "03", 1e9),
            (2025, "46000", "73113", "20TP", "1", "11", 1e9),
            (2025, "46000", "73113", "0181", "1", "03", 1e9),
            (2025, "46000", "46101", "20TP", "1", "11", 2e9),
            (2025, "52000", "52121", "2867", "1", "12", 4e9),
            (2025, "52000", "52121", "214H", "1", "01", 4e9),
            (2025, "52000", "52121", "0179", "1", "03", 2e9),
            (2025, "52000", "52121", "2000", "3", "39", 5e9),      # custeio: não é pessoal
            (2025, "26000", "26443", "20TP", "1", "11", 2e9),      # empresa dos hospitais universitários
            (2025, "26000", "26245", "20TP", "1", "11", 4e9),
            (2025, "26000", "26245", "0181", "1", "01", 2e9),
            (2025, "65000", "65101", "20TP", "1", "11", 0.02e9),
            (2025, "25000", "25101", "0284", "6", "71", 50e9),     # amortização da dívida: fora do peso
        ])
        self.lido = af.ler_orcamento(self.con, [2024, 2025])

    def test_o_total_tira_a_contribuicao_patronal(self):
        p = self.lido["painel"]
        self.assertEqual((p["pessoal_bi"], p["fora_bi"], p["ativa_bi"], p["patronal_bi"]), (36.02, 16.0, 20.02, 2.0))
        self.assertEqual(p["fora"], round(16 / 36.02, 4))
        self.assertEqual(p["fora_com_patronal"], round(16 / 38.02, 4))

    def test_o_peso_e_sobre_o_orcamento_sem_a_divida(self):
        self.assertEqual(self.lido["painel"]["uniao_sem_divida_bi"], 43.02)   # pessoal + patronal + custeio

    def test_as_tres_contas_saem_dos_ministerios(self):
        contas = {x["id"]: x for x in self.lido["contas"]}
        self.assertEqual(set(contas), {"fcdf", "ex_territorios", "central"})
        self.assertEqual((contas["central"]["total_bi"], contas["central"]["fora"]), (4.0, 1.0))
        # No fundo do DF vale o elemento, não o nome da ação.
        self.assertEqual((contas["fcdf"]["total_bi"], contas["fcdf"]["apos"]), (4.0, 0.75))
        self.assertEqual(contas["ex_territorios"]["pens"], 0.5)
        fazenda = next(o for o in self.lido["orgaos"] if o["cod"] == "25000")
        self.assertEqual((fazenda["total_bi"], fazenda["fora"]), (6.0, 0.0))

    def test_quem_perdeu_os_aposentados_fica_com_o_ano_anterior(self):
        grupos = {o["cod"]: o for o in self.lido["orgaos"]}
        self.assertEqual({cod: o["grupo"] for cod, o in grupos.items()},
                         {"25000": "mudou", "46000": "pequeno", "52000": "comparavel", "26000": "comparavel", "65000": "pequeno"})
        self.assertEqual(grupos["25000"]["antes"], {"ano": 2024, "total_bi": 10.0, "apos": 0.3, "pens": 0.1, "fora": 0.4})
        self.assertEqual(self.lido["origem_da_conta_unica"],
                         [{"uo": "25103", "nome": "NOME DA UNIDADE", "orgao": "25000", "fora_antes_bi": 4.0, "fora_bi": 0.0}])

    def test_a_serie_e_o_crescimento(self):
        self.assertEqual([(s["ano"], s["fora"]) for s in self.lido["serie"]], [(2024, 0.5), (2025, round(16 / 36.02, 4))])
        self.assertEqual(self.lido["estaveis"][0], {"cod": "52000", "nome": "Defesa", "primeiro": 0.6, "ultimo": 0.6})
        self.assertEqual(self.lido["cresceu"]["fora"], 0.6)   # de 10 para 16

    def test_a_educacao_sem_a_empresa(self):
        self.assertEqual(self.lido["empresas"], [{"orgao": "26000", "uo": "26443", "nome": "empresa dos hospitais universitários",
                                                  "total_bi": 2.0, "fora_sem_ela": round(2 / 6, 4)}])

    def test_o_nome_do_orgao(self):
        self.assertEqual(af.nome_orgao("Banco Central do Brasil - Orçamento Fiscal e Seguridade Social"), "Banco Central do Brasil")
        self.assertEqual(af.nome_orgao("Ministério dos Transportes"), "Transportes")

    def test_sem_o_ano_nao_inventa(self):
        with self.assertRaises(ValueError):
            af.ler_orcamento(self.con, [2023, 2024, 2025])


class Grupo(unittest.TestCase):
    def test_os_tres_grupos(self):
        self.assertEqual(af.grupo_do_orgao(6.7, 0.09, 8.5), "mudou")          # Fazenda
        self.assertEqual(af.grupo_do_orgao(94.5, 59.9, 57.5), "comparavel")   # Defesa
        self.assertEqual(af.grupo_do_orgao(0.05, 0.02, 0.02), "pequeno")      # Turismo: pouca folha
        self.assertEqual(af.grupo_do_orgao(1.24, 0.0, 0.0), "pequeno")        # Cidades: nenhum aposentado próprio
        self.assertEqual(af.grupo_do_orgao(2.7, 1.6, 1.74), "comparavel")     # caiu um pouco: não mudou de lugar


def item(instituicao: str, conta: str, valor: float, rotulo: str = "Padrão") -> dict:
    return {"instituicao": instituicao, "rotulo": rotulo, "conta": conta, "coluna": "TOTAL (ÚLTIMOS 12 MESES) (a)", "valor": valor}


class Tesouro(unittest.TestCase):
    def setUp(self):
        orgao = lambda nome, ativo, patronal, apos, pens, rotulo="Padrão": [  # noqa: E731
            item(nome, "Pessoal Ativo", ativo, rotulo), item(nome, "Obrigações Patronais", patronal, rotulo),
            item(nome, "Aposentadorias, Reserva e Reformas", apos, rotulo), item(nome, "Pensões", pens, rotulo),
            item(nome, "DESPESA BRUTA COM PESSOAL (I)", ativo + apos + pens, rotulo)]
        self.lido = af.ler_rgf({
            "E": orgao("Governo Federal", 60e9, 10e9, 40e9, 10e9, "União") + orgao("Governo Federal", 9e9, 1e9, 9e9, 1e9, "Distrito Federal"),
            "L": orgao("Senado Federal", 2.2e9, 0.2e9, 2e9, 1e9),
            "J": orgao("Tribunal Regional do Trabalho - 7ª Região", 1.1e9, 0.1e9, 0.5e9, 0.5e9)
                 + orgao("Tribunal Superior do Trabalho", 1.1e9, 0.1e9, 1e9, 0e9) + orgao("Supremo Tribunal Federal", 0.9e9, 0.1e9, 0.2e9, 0.0),
        })

    def test_tira_a_contribuicao_patronal_da_base(self):
        senado = next(o for o in self.lido["orgaos"] if o["nome"] == "Senado Federal")
        self.assertEqual(senado, {"poder": "Legislativo", "nome": "Senado Federal", "total_bi": 5.0, "apos": 0.4, "pens": 0.2, "fora": 0.6})

    def test_junta_os_tribunais_de_cada_ramo(self):
        nomes = [o["nome"] for o in self.lido["orgaos"]]
        self.assertEqual(nomes, ["Senado Federal", "Justiça do Trabalho", "Supremo Tribunal Federal"])
        trabalho = self.lido["orgaos"][1]
        self.assertEqual((trabalho["total_bi"], trabalho["fora"]), (4.0, 0.5))

    def test_o_executivo_e_so_a_linha_da_uniao(self):
        executivo = next(x for x in self.lido["poderes"] if x["poder"] == "Executivo")
        self.assertEqual((executivo["total_bi"], executivo["fora"]), (100.0, 0.5))
        self.assertNotIn("Poder Executivo", [o["nome"] for o in self.lido["orgaos"]])

    def test_o_ramo(self):
        self.assertEqual(af.ramo("Tribunal Regional Eleitoral - AC"), "Justiça Eleitoral")
        self.assertEqual(af.ramo("Conselho da Justiça Federal"), "Justiça Federal")
        self.assertEqual(af.ramo("Superior Tribunal Militar"), "Superior Tribunal Militar")


def zip_da_folha(cadastro: list[dict], remuneracao: list[tuple[str, str]]) -> zipfile.ZipFile:
    """Um zip como o do Portal: Cadastro.csv e Remuneracao.csv, separados por ponto e vírgula, em cp1252."""
    def csv(linhas: list[dict]) -> bytes:
        campos = list(linhas[0])
        return "\n".join([";".join(campos)] + [";".join(str(l[k]) for k in campos) for l in linhas]).encode("cp1252")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("202512_Cadastro.csv", csv(cadastro))
        zf.writestr("202512_Remuneracao.csv", csv([{"Id_SERVIDOR_PORTAL": i, "REMUNERAÇÃO BÁSICA BRUTA (R$)": v} for i, v in remuneracao]))
    return zipfile.ZipFile(io.BytesIO(buf.getvalue()))


class Folha(unittest.TestCase):
    def test_soma_sem_guardar_nome(self):
        ativos = zip_da_folha([
            {"Id_SERVIDOR_PORTAL": "1", "NOME": "FULANA", "DESCRICAO_CARGO": "PROFESSOR", "COD_ORG_LOTACAO": "26245", "SITUACAO_VINCULO": "ATIVO PERMANENTE"},
            {"Id_SERVIDOR_PORTAL": "1", "NOME": "FULANA", "DESCRICAO_CARGO": "FUNCAO", "COD_ORG_LOTACAO": "26245", "SITUACAO_VINCULO": "ATIVO PERMANENTE"},
            {"Id_SERVIDOR_PORTAL": "2", "NOME": "BELTRANO", "DESCRICAO_CARGO": "MEDICO", "COD_ORG_LOTACAO": "25000", "SITUACAO_VINCULO": "RESIDENCIA E PMM"},
            {"Id_SERVIDOR_PORTAL": "3", "NOME": "SICRANO", "DESCRICAO_CARGO": "TECNICO", "COD_ORG_LOTACAO": "26443", "SITUACAO_VINCULO": "CELETISTA/EMPREGADO"},
            {"Id_SERVIDOR_PORTAL": "4", "NOME": "OUTRO", "DESCRICAO_CARGO": "AGENTE", "COD_ORG_LOTACAO": "40801", "SITUACAO_VINCULO": "ATIVO PERMANENTE"},
        ], [("1", "10.000,00"), ("2", "4.000,00"), ("4", "5.000,00")])
        soma = af.somar_zip(ativos)
        self.assertEqual((soma["cadastro"], soma["pagos"], soma["residentes"], soma["bruto"]), (3, 2, 1, 15000.0))
        self.assertEqual(dict(soma["orgaos"]), {"26245": [1, 10000.0], "40801": [1, 5000.0]})
        self.assertNotIn("FULANA", json.dumps({k: (dict(v) if hasattr(v, "items") else v) for k, v in soma.items()}))

    def test_o_resumo_da_pagina(self):
        ativos = af.somar_zip(zip_da_folha([
            {"Id_SERVIDOR_PORTAL": "1", "DESCRICAO_CARGO": "PROFESSOR", "COD_ORG_LOTACAO": "26245", "SITUACAO_VINCULO": "ATIVO PERMANENTE"},
            {"Id_SERVIDOR_PORTAL": "2", "DESCRICAO_CARGO": "AGENTE", "COD_ORG_LOTACAO": "40801", "SITUACAO_VINCULO": "ATIVO PERMANENTE"},
            {"Id_SERVIDOR_PORTAL": "3", "DESCRICAO_CARGO": "TECNICO", "COD_ORG_LOTACAO": "26443", "SITUACAO_VINCULO": "CELETISTA/EMPREGADO"},
        ], [("1", "10.000,00"), ("2", "5.000,00")]))
        militares = af.somar_zip(zip_da_folha([{"Id_SERVIDOR_PORTAL": "9", "DESCRICAO_CARGO": "CABO", "COD_ORG_LOTACAO": "16000"}], [("9", "3.000,00")]))
        aposentados = af.somar_zip(zip_da_folha([
            {"Id_SERVIDOR_PORTAL": "5", "DESCRICAO_CARGO": "AUDITOR-FISCAL DA RECEITA FEDERAL BRASIL", "COD_ORG_LOTACAO": "40806"},
            {"Id_SERVIDOR_PORTAL": "6", "DESCRICAO_CARGO": "MOTORISTA OFICIAL", "COD_ORG_LOTACAO": "40806"},
            {"Id_SERVIDOR_PORTAL": "7", "DESCRICAO_CARGO": "PROFESSOR", "COD_ORG_LOTACAO": "26245"},
        ], [("5", "30.000,00"), ("6", "10.000,00"), ("7", "9.000,00")]))
        pensionistas = af.somar_zip(zip_da_folha([
            {"Id_SERVIDOR_PORTAL": "8", "DESCRICAO_CARGO_INSTITUIDOR_PENSAO": "MOTORISTA OFICIAL", "COD_ORG_LOTACAO_INSTITUIDOR_PENSAO": "40806"},
        ], [("8", "2.000,00")]))
        doc = af.resumir_folha("2025-12", {"ativa": [("civis", ativos), ("militares", militares)],
                                           "aposentados": [("civis", aposentados)], "pensionistas": [("civis", pensionistas)]})
        self.assertEqual(doc["ativa"], {"civis": 2, "militares": 1, "sem_pagamento": 1})
        self.assertEqual((doc["aposentados"], doc["pensionistas"]), ({"civis": 3, "militares": 0}, {"civis": 1, "militares": 0}))
        self.assertEqual(doc["central"], {"aposentados": 2, "pensionistas": 1, "cargos": [
            {"cargo": "AUDITOR-FISCAL DA RECEITA FEDERAL BRASIL", "n": 1, "parte": 0.75}, {"cargo": "MOTORISTA OFICIAL", "n": 1, "parte": 0.25}]})
        self.assertEqual(doc["ex_territorios"], {"ativa": 1})
        self.assertEqual(doc["exemplos"]["antigo"], {"orgao": "26245", "ativa": 1, "aposentados": 1})


class Conferencia(unittest.TestCase):
    def test_o_arquivo_publicado_fecha(self):
        if not af.COPIA.exists():
            self.skipTest("analises/folha-ministerios/resultados.json ainda não foi gerado")
        doc = json.loads(af.COPIA.read_text(encoding="utf-8"))
        self.assertEqual(af.conferir(doc), [])
        self.assertEqual({o["grupo"] for o in doc["orgaos"]} - {"comparavel", "mudou", "pequeno"}, set())
        self.assertEqual(doc["serie"][-1]["ano"], doc["ano"])

    def test_pega_o_que_nao_fecha(self):
        base = {"painel": {"pessoal_bi": 10.0, "fora_bi": 5.0, "ativa_bi": 5.0, "fora": 0.5},
                "orgaos": [{"nome": "Defesa", "total_bi": 6.0, "apos": 0.3, "pens": 0.2, "fora": 0.5}],
                "contas": [{"id": i, "total_bi": t, "apos": 0.5, "pens": 0.0, "fora": 0.5} for i, t in (("fcdf", 2.0), ("central", 1.0), ("ex_territorios", 1.0))]}
        self.assertEqual(af.conferir(base), [])
        ruim = json.loads(json.dumps(base))
        ruim["orgaos"][0]["total_bi"] = 3.0
        ruim["contas"].pop()
        self.assertEqual(len(af.conferir(ruim)), 2)


if __name__ == "__main__":
    unittest.main()
