"""A carga trimestral das emendas estaduais (emendas_estaduais_carga.py): o que é limpo, o que entra e o que fica.

Os CPFs daqui são inventados: só a conta dos dois últimos dígitos fecha."""

import copy
import datetime as dt
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import openpyxl

from orcamento_pipeline import emendas_estaduais as ee
from orcamento_pipeline import emendas_estaduais_carga as carga
from orcamento_pipeline.emendas_uf import go

CPF, CPF_PONTOS = "12345678909", "123.456.789-09"
OUTRO = "35123456789"            # 11 dígitos que não fecham a conta
EMENDA_RJ = "16202600187"        # fecha a conta por acaso


class SemCpf(unittest.TestCase):
    def test_troca_so_o_numero(self):
        for sujo, limpo in ((f"1;FULANO {CPF};10,00", "1;FULANO [CPF];10,00"), (f'"{CPF_PONTOS}"', '"[CPF]"'), (f"{CPF[:9]}-{CPF[9:]}", "[CPF]"),
                            (f"CPF: {OUTRO}", "CPF: [CPF]"), ("123 456 789 09", "[CPF]")):
            with self.subTest(sujo):
                self.assertEqual(carga.sem_cpf(sujo, "ES"), (limpo, 1))

    def test_dinheiro_cnpj_e_codigo_ficam(self):
        for t in ("123456789.09", "123.456.789,09", "0.12345678909", "12.345.678/0001-95", f"processo {OUTRO}", "123456.78909", "112345678909"):
            with self.subTest(t):
                self.assertEqual(carga.sem_cpf(t, "ES"), (t, 0))

    def test_codigo_de_emenda_que_parece_cpf(self):
        self.assertTrue(carga.cpf_valido(EMENDA_RJ))
        self.assertEqual(carga.sem_cpf(EMENDA_RJ, "RJ"), (EMENDA_RJ, 0))
        self.assertEqual(carga.sem_cpf(EMENDA_RJ, "ES")[1], 1)
        self.assertEqual(carga.sem_cpf(f"Proposta nº {CPF} ao Fundo", "RO")[1], 0)
        self.assertEqual(carga.sem_cpf(f"Fulano {CPF}", "RO")[1], 1)

    def test_arquivos(self):
        csv = f"nome;valor\r\nJOSÉ {CPF};1\r\n".encode("latin-1")
        self.assertEqual(carga.limpar(csv, "PI"), ("nome;valor\r\nJOSÉ [CPF];1\r\n".encode("latin-1"), 1))
        intacto = json.dumps({"a": ["é", 1.5, None]}).encode()
        self.assertEqual(carga.limpar(intacto, "PI"), (intacto, 0))
        limpo, n = carga.limpar(json.dumps({"numero": CPF, "x": [f"José {CPF}", int(CPF)]}).encode(), "PA")
        self.assertEqual((json.loads(limpo), n), ({"numero": CPF, "x": ["José [CPF]", "[CPF]"]}, 2))

    def test_conta_bancaria_do_acre(self):
        csv = 'Autor,Banco,Agência,Conta Corrente,Valor\r\nAna,1,2-3,"4,5",10\r\n'.encode()
        limpo, n = carga.limpar(csv, "AC")
        self.assertEqual((limpo.decode(), n), ("Autor,Banco,Agência,Conta Corrente,Valor\r\nAna,,,,10\r\n", 0))
        self.assertEqual(carga.limpar(limpo, "AC"), (limpo, 0))
        with self.assertRaises(ValueError):
            carga.limpar(b"Autor,Conta\r\nAna,1\r\n", "AC")

    def test_conta_bancaria_dos_outros(self):
        mg = 'municipio;agencia;agencia_dv;conta;conta_dv;valor\nMURIAE;286,0;0;87321,0;7;"1;0"\n'.encode()
        self.assertEqual(carga.limpar(mg, "MG")[0].decode(), 'municipio;agencia;agencia_dv;conta;conta_dv;valor\nMURIAE;;;;;"1;0"\n')
        self.assertEqual(carga.limpar("Ano,Domicilio_bancario\r\n2026,1 2 3\r\n".encode(), "RO")[0], b"Ano,Domicilio_bancario\r\n2026,\r\n")
        limpo, n = carga.limpar(json.dumps({"data": [{"valor": 1, "dados_bancarios": "047 0041"}]}).encode(), "SE")
        self.assertEqual((json.loads(limpo), n), ({"data": [{"valor": 1, "dados_bancarios": ""}]}, 0))
        self.assertEqual(carga.limpar(limpo, "SE"), (limpo, 0))

    def test_planilha_com_cpf_fica_de_fora(self):
        def xlsx(t):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("xl/sharedStrings.xml", f"<sst><si><t>{t}</t></si></sst>")
            return b.getvalue()
        self.assertEqual(carga.limpar(xlsx(CPF_PONTOS), "GO"), (None, 1))
        self.assertEqual(carga.limpar(xlsx("nada"), "GO")[1], 0)

    def test_conta_bancaria_na_planilha_com_lista_de_textos(self):
        """O formato do arquivo de Roraima: a célula guarda a posição do texto em sharedStrings.xml."""
        def xlsx(*textos):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{t}</t></si>" for t in textos) + "</sst>")
                z.writestr("xl/worksheets/sheet1.xml", '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" s="4" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
                           '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" s="4" t="s"><v>4</v></c><c r="C2" s="5"/></row>'
                           '<row r="3"><c r="A3" s="7"><v>5678</v></c><c r="B3" s="4" t="s"><v>5</v></c><c r="C3"><v>10</v></c></row>')
            return b.getvalue()
        limpo, n = carga.limpar(xlsx("AGÊNCIA", "CONTA CORRENTE", "VALOR", "1234-5", "98765-X", "-"), "RR")
        with zipfile.ZipFile(io.BytesIO(limpo)) as z:
            textos, aba = z.read("xl/sharedStrings.xml").decode(), z.read("xl/worksheets/sheet1.xml").decode()
        self.assertEqual(textos, "<sst><si><t>AGÊNCIA</t></si><si><t>CONTA CORRENTE</t></si><si><t>VALOR</t></si><si><t></t></si><si><t></t></si><si><t>-</t></si></sst>")
        self.assertIn('<row r="2"><c r="A2"/><c r="B2" s="4"/><c r="C2" s="5"/></row><row r="3"><c r="A3" s="7"/><c r="B3" s="4"/><c r="C3"><v>10</v></c></row>', aba)
        self.assertEqual((carga.limpar(limpo, "RR"), n), ((limpo, 0), 0))

    def test_conta_bancaria_na_planilha_de_roraima(self):
        b = io.BytesIO()
        wb = openpyxl.Workbook()
        outra = wb.active
        outra.append(["EMENDA", "OBJETO"])
        outra.append(["2025.001", "Convênio 7, Conta Corrente: 4321-0, Agência: : 1234-5 para a obra; Agência de Defesa"])
        aba = wb.create_sheet()
        aba.append([None, None, None, None])
        aba.append(["EMENDA", "AGÊNCIA", "CONTA CORRENTE", "VALOR"])
        aba.append(["2025.001", "1234-5", "98765-X", 10])
        aba.append(["2025.002", 1234, None, 20])
        wb.save(b)
        limpo, n = carga.limpar(b.getvalue(), "RR")
        self.assertEqual(n, 0)
        with zipfile.ZipFile(io.BytesIO(limpo)) as z:
            dentro = "".join(z.read(i).decode() for i in z.namelist())
        for numero in ("1234", "98765", "4321"):
            self.assertNotIn(numero, dentro)
        lido = openpyxl.load_workbook(io.BytesIO(limpo))
        self.assertEqual([[c or None for c in ln] for ln in lido.worksheets[1].iter_rows(min_row=2, values_only=True)],
                         [["EMENDA", "AGÊNCIA", "CONTA CORRENTE", "VALOR"], ["2025.001", None, None, 10], ["2025.002", None, None, 20]])
        self.assertEqual(lido.worksheets[0]["B2"].value, "Convênio 7, Conta Corrente: [conta], Agência: : [conta] para a obra; Agência de Defesa")
        self.assertEqual(carga.limpar(limpo, "RR"), (limpo, 0))
        aba["B2"] = "AG."      # a coluna mudou de nome: para, e o arquivo fica de fora
        b = io.BytesIO()
        wb.save(b)
        with self.assertRaises(ValueError):
            carga.limpar(b.getvalue(), "RR")

    def test_contato_no_meio_do_texto(self):
        csv = "obra;contato fulano.x@gmail.com ou (67) 99999-1234;(67) 3333 4444;R$ 10\n".encode()
        self.assertEqual(carga.limpar(csv, "PI"), ("obra;contato [e-mail] ou [telefone];[telefone];R$ 10\n".encode(), 0))
        limpo, n = carga.limpar(json.dumps({"obs": "linha\nana@uol.com.br", "v": 1.5}).encode(), "PB")
        self.assertEqual((json.loads(limpo), n), ({"obs": "linha\n[e-mail]", "v": 1.5}, 0))


def doc(gerado="2026-10-10", **ufs) -> dict:
    """doc(ES={2025: (indicado, pago, cidades)})"""
    codigo = {"ES": 32, "PE": 26, "GO": 52}
    d = {"gerado": gerado, "anos": [], "estados": {}, "uf": {}, "mun": {}, "deputados": {}}
    for uf, anos in ufs.items():
        d["estados"][uf] = {"nome": uf, "anos": sorted(anos), "nota": None}
        for ano, (i, p, n) in anos.items():
            d["uf"].setdefault(uf, {})[str(ano)] = {"v": p or i, "i": i, "p": p, "n": n}
            for k in range(n):
                d["mun"].setdefault(f"{codigo[uf]}{k:05d}", {})[str(ano)] = {"v": 1}
            d["deputados"].setdefault(f"tse-{uf}", {})[str(ano)] = {"v": 1}
    d["anos"] = sorted({a for e in d["estados"].values() for a in e["anos"]})
    return d


ELEITOS = [{"chave": f"tse-{uf}", "uf": uf} for uf in ("ES", "PE", "GO")]


class ComEleitos(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(ee, "eleitos", return_value=ELEITOS)
        p.start()
        self.addCleanup(p.stop)


class Juntar(ComEleitos):
    def test_o_ano_que_saiu_da_fonte_fica(self):
        velho = doc(PE={2026: (100, 50, 3)}, ES={2025: (10, 5, 1)})
        novo = ee.juntar(doc("2027-04-10", PE={2027: (80, 0, 2)}), velho, {"PE"})
        self.assertEqual(sorted(novo["uf"]["PE"]), ["2026", "2027"])
        self.assertEqual(novo["estados"]["PE"]["anos"], [2026, 2027])
        self.assertEqual(sorted(novo["mun"]["2600000"]), ["2026", "2027"])
        self.assertEqual(sorted(novo["mun"]["2600002"]), ["2026"])
        self.assertEqual(sorted(novo["deputados"]["tse-PE"]), ["2026", "2027"])
        self.assertEqual((novo["estados"]["ES"]["anos"], novo["anos"]), ([2025], [2025, 2026, 2027]))

    def test_o_ano_lido_de_novo_e_trocado_inteiro(self):
        novo = ee.juntar(doc(ES={2025: (11, 6, 1)}), doc(ES={2025: (10, 5, 2)}), {"ES"})
        self.assertEqual(novo["uf"]["ES"]["2025"]["i"], 11)
        self.assertNotIn("3200001", novo["mun"])         # a cidade que saiu da emenda no ano não volta


class Segurar(ComEleitos):
    def motivo(self, antes, depois, ano=2025):
        return carga.motivo_para_segurar("ES", doc(ES={ano: antes}), doc("2027-01-10", ES={ano: depois}))

    def test_ano_fechado(self):
        self.assertIsNone(self.motivo((100, 50, 10), (99, 55, 10)))
        self.assertIn("indicado de 2025 caiu", self.motivo((100, 50, 10), (80, 50, 10)))
        self.assertIn("pago de 2025 caiu", self.motivo((100, 50, 10), (100, None, 10)))
        self.assertIn("subiu", self.motivo((100, 50, 10), (200, 50, 10)))
        self.assertIn("cidades", self.motivo((100, 50, 10), (100, 50, 8)))

    def test_ano_que_estava_aberto_cresce_a_vontade(self):
        self.assertIsNone(self.motivo((100, 50, 10), (400, 300, 40), 2026))
        self.assertIsNone(self.motivo((100, 50, 10), (90, 35, 9), 2026))
        self.assertIn("pago de 2026 caiu", self.motivo((100, 50, 10), (100, 10, 10), 2026))


class Conferir(ComEleitos):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.ref, self.linhas = self.pasta / "referencia.json", self.pasta / "linhas"
        for nome, valor in (("REFERENCIA", self.ref), ("LINHAS", self.linhas)):
            p = mock.patch.object(ee, nome, valor)
            p.start()
            self.addCleanup(p.stop)

    def rodar(self, velho, lido, lidos, falhou=(), agora=dt.datetime(2027, 1, 11), original="ok", que="reforma"):
        coleta = self.pasta / "coleta"
        (coleta / "linhas").mkdir(parents=True, exist_ok=True)
        for uf in lidos:      # o número da emenda parece um CPF, e não é
            (coleta / "linhas" / f"{uf}.json").write_text(json.dumps({"uf": uf, "campos": ee.CAMPOS_DA_LINHA, "linhas": [
                [2026, "Ana", None, 0, 3200102, 1, "Saúde", 0, 1, 1, CPF, "Apae", que]]}))
        (coleta / "originais").mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(coleta / "originais" / "ES.zip", "w") as z:
            z.writestr("2025.csv", original)
        self.ref.write_text(json.dumps(velho))
        (coleta / "emendas-estaduais.json").write_text(json.dumps(lido))
        (coleta / "carga.json").write_text(json.dumps({"inicio": "2027-01-10T00:15:00", "fim": "2027-01-10T00:20:00", "lidos": list(lidos),
                                                       "falhou": {u: "HTTPError: 503" for u in falhou},
                                                       "originais": {"ES": {"arquivos": 1, "cpf": 2, "fora": []}}}))
        carga.conferir(coleta, self.pasta / "corpo.md", agora)
        return json.loads(self.ref.read_text()), (self.pasta / "corpo.md").read_text()

    def test_entra_o_que_passou_e_fica_o_resto(self):
        velho = doc(ES={2025: (100e6, 50e6, 10)}, PE={2026: (100e6, 50e6, 3)}, GO={2025: (9e6, 9e6, 2)})
        lido = doc("2027-01-10", ES={2025: (100e6, 60e6, 10), 2026: (5e6, 1e6, 1)}, PE={2026: (10e6, 5e6, 1)}, GO={2025: (9e6, 9e6, 2)})
        novo, corpo = self.rodar(velho, copy.deepcopy(lido), {"ES", "PE"}, ["GO"])
        self.assertEqual((novo["uf"]["ES"]["2025"]["p"], novo["uf"]["PE"]["2026"]["i"]), (60e6, 100e6))
        self.assertEqual(len([k for k in novo["mun"] if k.startswith("26")]), 3)
        self.assertEqual(novo["gerado"], "2027-01-10")
        self.assertIn("- GO: `HTTPError: 503`", corpo)
        self.assertIn("- PE: o indicado de 2026 caiu de R$ 100,0 mi para R$ 10,0 mi.", corpo)
        self.assertIn("| ES | 2025 | 100,0 → 100,0 | 50,0 → 60,0 | 10 → 10 |", corpo)
        self.assertIn("| ES | 2026 | novo: 5,0 | novo: 1,0 | 0 → 1 |", corpo)
        self.assertIn("Ainda sem 2027: ES (até 2026)", corpo)
        self.assertIn("ES (2)", corpo)
        self.assertEqual([a.name for a in self.linhas.iterdir()], ["ES.json"])      # o detalhe, só do estado que passou

    def test_quem_foi_para_o_congresso_nao_se_perde(self):
        """O deputado estadual que hoje é deputado federal tem outra chave, e a conferência não pode descartá-lo."""
        def com(d, valor):
            d["deputados"]["camara-1"] = {"2023": {"v": valor}}
            return d
        with mock.patch.object(ee, "FOI_ESTADUAL", {"camara-1": ("ES", "Fulano")}):
            velho, lido = (com(doc(g, ES={2023: (100, 50, 5)}), v) for g, v in (("2026-12-24", 7), ("2027-01-10", 8)))
            self.rodar(velho, lido, ["ES"])
            self.assertEqual(json.loads(self.ref.read_text())["deputados"]["camara-1"], {"2023": {"v": 8}})
            self.rodar(velho, com(doc("2027-01-10", ES={2023: (100, 5, 5)}), 8), ["ES"])      # o estado foi segurado: fica o de antes
            self.assertEqual(json.loads(self.ref.read_text())["deputados"]["camara-1"], {"2023": {"v": 7}})

    def test_para_sem_gravar(self):
        velho, lido = doc(ES={2025: (100, 50, 1)}), doc("2027-01-10", ES={2025: (100, 60, 1)})
        for nome, args, erro in (("velha", {"agora": dt.datetime(2027, 1, 20)}, "não rodou"), ("cpf", {"original": f"x;{CPF}"}, "1 CPF"),
                                 ("cpf no detalhe", {"que": f"reforma {CPF}"}, "1 CPF")):
            with self.subTest(nome), self.assertRaisesRegex(SystemExit, erro):
                self.rodar(velho, lido, {"ES"}, **args)
            self.assertEqual(json.loads(self.ref.read_text()), velho)
        with self.assertRaisesRegex(SystemExit, "mais nova"):
            self.rodar({**velho, "gerado": "2027-01-11"}, lido, {"ES"})


class Empacotar(unittest.TestCase):
    def test_zip_igual_para_o_mesmo_conteudo(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ee, "PASTA", Path(d) / "raw"):
            (ee.PASTA / "PI").mkdir(parents=True)
            (ee.PASTA / "PI" / "2023.csv").write_text(f"Credor;Valor\nFULANO {CPF};1\n")
            (ee.PASTA / "PI" / "_pagina.json").write_text("{}")
            info = carga.empacotar_uf("PI", Path(d) / "a" / "PI.zip")
            carga.empacotar_uf("PI", Path(d) / "b" / "PI.zip")
            self.assertEqual(info, {"arquivos": 1, "cpf": 1, "fora": []})
            self.assertEqual((Path(d) / "a" / "PI.zip").read_bytes(), (Path(d) / "b" / "PI.zip").read_bytes())
            with zipfile.ZipFile(Path(d) / "a" / "PI.zip") as z:
                self.assertEqual((z.namelist(), z.read("2023.csv")), (["2023.csv"], b"Credor;Valor\nFULANO [CPF];1\n"))


    def test_a_limpeza_que_falha_segura_so_o_arquivo(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ee, "PASTA", Path(d) / "raw"):
            (ee.PASTA / "AC").mkdir(parents=True)
            (ee.PASTA / "AC" / "emendas.csv").write_text("Autor,Conta\nAna,1\n")
            self.assertEqual(carga.empacotar_uf("AC", Path(d) / "AC.zip"), {"arquivos": 0, "cpf": 0, "fora": ["emendas.csv"]})
            self.assertFalse((Path(d) / "AC.zip").exists())


class NotaDeGoias(unittest.TestCase):
    def test_ate_que_mes(self):
        self.assertEqual(go.nota({}), go.NOTA_FIXA)
        self.assertTrue(go.nota({2026: {1, 2, 4, 5}}).endswith(" Em 2026, há pagamentos publicados até maio, e falta o mês de março."))
        self.assertTrue(go.nota({2026: {1, 4, 6}}).endswith(" até junho, e faltam os meses de fevereiro, março e maio."))
        self.assertTrue(go.nota({2026: set(range(1, 13)), 2027: {1}}).endswith(" Em 2027, há pagamentos publicados até janeiro."))
        self.assertEqual(go.nota({2026: set(range(1, 13))}), go.NOTA_FIXA)


if __name__ == "__main__":
    unittest.main()
