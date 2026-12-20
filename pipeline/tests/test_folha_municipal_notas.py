"""Notas por componente do índice: disponibilidade, atualidade, formato e completude; sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_notas
"""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal import comum, notas, robos

ESTADO = dict(uf="SP", municipio="Cidade Inventada", ibge="3500001", orgao="camara", empresa="falsa",
              situacao="coletado")


def linha(mes, bruto="5000", liquido="4000", coletado="2026-12-04"):
    return dict(uf="SP", municipio="Cidade Inventada", orgao="camara", nome="PESSOA INVENTADA", competencia=mes,
                bruto=bruto, liquido=liquido, coletado_em=coletado)


def folha(*linhas):
    return next(iter(notas.resumir_folha(linhas).values()))


class TestNotas(unittest.TestCase):
    def test_disponibilidade_e_atualidade(self):
        meses = [f"2026-{m:02d}" for m in range(1, 12)] + ["2025-12", "2025-11"]   # 2025-11 fica fora da janela
        n = notas.notas_do_orgao(ESTADO, folha(*(linha(m) for m in meses)), None, "")
        self.assertEqual((n["meses_com_valor"], n["disponibilidade"]), (12, 100))
        self.assertEqual((n["atraso_meses"], n["atualidade"], n["mes_coleta"]), (1, 100, "2026-12"))
        n = notas.notas_do_orgao(ESTADO, folha(*(linha(f"2026-{m:02d}") for m in range(1, 9))), None, "")
        self.assertEqual((n["disponibilidade"], n["atraso_meses"], n["atualidade"]), (67, 4, 25))

    def test_degraus_da_atualidade(self):
        self.assertEqual([notas.nota_atualidade(a) for a in (0, 1, 2, 3, 4, 6, 7, 20)],
                         [100, 100, 75, 50, 25, 25, 0, 0])

    def test_mes_sem_valor_nao_conta(self):
        f = folha(linha("2026-10"), linha("2026-11", bruto="", liquido="0"))
        n = notas.notas_do_orgao(ESTADO, f, None, "")
        self.assertEqual((n["meses_com_valor"], n["atraso_meses"]), (1, 2))

    def test_formato(self):
        f = folha(linha("2026-11"))
        for fmt, nota in (("aberto", 100), ("api", 85), ("tabela", 75), ("pdf-texto", 50), ("pdf-imagem", 25)):
            n = notas.notas_do_orgao(ESTADO, f, {"formato": fmt, "fonte": "orgao", "revisado": "sim"}, "x")
            self.assertEqual(n["nota_formato"], nota)
        self.assertNotIn("nota_formato", notas.notas_do_orgao(ESTADO, f, {"formato": "varia"}, "x"))

    def test_folha_do_tce_nao_da_nota_de_formato_ao_orgao(self):
        n = notas.notas_do_orgao(ESTADO, folha(linha("2026-11")), {"formato": "aberto", "fonte": "tce"}, "tcece")
        self.assertEqual((n["fonte"], n["formato"]), ("tce", "aberto"))
        self.assertNotIn("nota_formato", n)
        self.assertEqual(n["disponibilidade"], 8)   # as outras notas continuam

    def test_completude_so_com_itens_conferidos(self):
        f = folha(linha("2026-11", liquido=""), linha("2026-10", liquido=""))
        n = notas.notas_do_orgao(ESTADO, f, {"formato": "tabela"}, "x")
        self.assertEqual((n["completude"], n["itens_conferidos"], n["faltam"]), (50, 2, "liquido"))
        declarado = {"formato": "tabela", "lotacao": "nao", "vinculo": "sim", "verbas_separadas": ""}
        n = notas.notas_do_orgao(ESTADO, f, declarado, "x")
        self.assertEqual((n["completude"], n["itens_conferidos"], n["faltam"]), (50, 4, "liquido; lotacao"))

    def test_sem_folha_sem_nota(self):
        n = notas.notas_do_orgao({**ESTADO, "situacao": "erro"}, None, {"formato": "api"}, "x")
        for c in ("disponibilidade", "atualidade", "nota_formato", "completude"):
            self.assertNotIn(c, n)

    def test_nenhum_nome_sai(self):
        f = folha(linha("2026-11"))
        self.assertNotIn("PESSOA INVENTADA", repr(f))
        self.assertNotIn("PESSOA INVENTADA", repr(notas.notas_do_orgao(ESTADO, f, None, "")))


class TestColunas(unittest.TestCase):
    def setUp(self):
        comum.limpar_colunas()

    def test_cabecalho_da_tabela(self):
        comum.ver_colunas(["Matrícula", "Tipo da Folha", "Nome", "Cargo", "Vínculo", "Líquido"], completo=True)
        self.assertEqual(comum.colunas_vistas(), "lotacao=nao; vinculo=sim; verbas_separadas=sim")

    def test_registro_da_api(self):
        comum.ver_colunas({"nome": "X", "lotacao": "GABINETE", "regime": "", "matricula": "123"}, completo=True)
        # regime vazio não conta; número puro não conta
        self.assertEqual(comum.colunas_vistas(), "lotacao=sim; vinculo=nao; verbas_separadas=nao")

    def test_sem_completo_so_anota_o_que_viu(self):
        comum.ver_colunas({"nome": "X", "descricaoTipoFolha": "13º SALÁRIO"})
        self.assertEqual(comum.colunas_vistas(), "verbas_separadas=sim")

    def test_basta_uma_vez(self):
        comum.ver_colunas(["NOME", "CARGO"], completo=True)
        comum.ver_colunas(["NOME", "CARGO", "SECRETARIA"], completo=True)
        self.assertIn("lotacao=sim", comum.colunas_vistas())

    def test_unidade_gestora_nao_e_lotacao(self):
        comum.ver_colunas(["UNIDADE GESTORA", "NOME"], completo=True)
        self.assertIn("lotacao=nao", comum.colunas_vistas())

    def test_tentativas_de_versao_antiga_ganham_a_coluna(self):
        import csv
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d, mock.patch.object(comum, "PASTA_DADOS", Path(d)):
            arq = comum.tentativas_do_robo("falso")
            arq.parent.mkdir(parents=True)
            antigo = [c for c in comum.CAMPOS_TENTATIVA if c != "colunas"]
            with arq.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=antigo)
                w.writeheader()
                w.writerow({"robo": "falso", "erro": "linha com\nquebra", "situacao": "erro"})
            comum.registrar_tentativa("falso", {"robo": "falso", "situacao": "coletado", "colunas": "vinculo=sim"})
            comum.registrar_tentativa("falso", {"robo": "falso", "situacao": "coletado", "colunas": "lotacao=nao"})
            linhas = list(csv.DictReader(arq.open(encoding="utf-8")))
            self.assertEqual([x["situacao"] for x in linhas], ["erro", "coletado", "coletado"])
            self.assertEqual(linhas[0]["erro"], "linha com\nquebra")
            self.assertEqual([x["colunas"] for x in linhas], ["", "vinculo=sim", "lotacao=nao"])
            self.assertEqual(arq.read_text(encoding="utf-8").count("momento,"), 1)

    def test_item_desconhecido(self):
        with self.assertRaises(ValueError):
            comum.anotar_colunas(cpf=True)

    def test_coleta_vale_mais_que_a_declaracao(self):
        t = [{"situacao": "coletado", "colunas": "lotacao=sim; vinculo=nao"}, {"situacao": "erro", "colunas": ""}]
        vistas = notas.colunas_da_coleta(t)
        self.assertEqual(vistas, {"lotacao": "sim", "vinculo": "nao"})
        declarado = {"formato": "tabela", "lotacao": "nao", "vinculo": "sim", "verbas_separadas": "sim"}
        n = notas.notas_do_orgao(ESTADO, folha(linha("2026-11")), declarado, "x", vistas)
        self.assertEqual((n["completude"], n["faltam"], n["colunas_de"]), (80, "vinculo", "coleta; declarado"))


class TestFormatos(unittest.TestCase):
    def test_um_formato_por_robo_e_valores_validos(self):
        formatos = notas.ler_formatos()
        self.assertEqual(set(formatos), set(robos.carregar()))
        validos = set(notas.NOTA_FORMATO) | {"varia", ""}
        for r in formatos.values():
            self.assertIn(r["formato"], validos, r["robo"])
            self.assertIn(r["fonte"], {"orgao", "tce"}, r["robo"])
            for i in ("lotacao", "vinculo", "verbas_separadas"):
                self.assertIn(r[i], {"sim", "nao", ""}, r["robo"])

    def test_revisados(self):
        f = notas.ler_formatos()
        self.assertEqual((f["portaltp"]["formato"], f["portaltp"]["revisado"]), ("aberto", "sim"))
        self.assertEqual(f["fiorilli"]["formato"], "tabela")
        self.assertEqual(f["tcece"]["fonte"], "tce")


if __name__ == "__main__":
    unittest.main()
