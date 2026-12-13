import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orcamento_pipeline.folha_municipal import comum, ipm_exportacao, ipm_folha_aberta, ipm_salario_base as base


PREF = dict(ibge="4101051", municipio="Anahy", uf="PR", orgao="prefeitura", empresa="ipm",
            site="https://www.anahy.pr.gov.br", link="https://anahy.atende.net/transparencia")
CAM = dict(PREF, orgao="camara", link="https://camaraanahy.atende.net/transparencia")
ORGAOS = {"prefeitura": PREF, "camara": CAM}
FONTE = "https://anahy.atende.net/transparencia/item/relacao-funcionario-x-salario"


def registro(n, cargo, valor):
    return {"matricula": str(n), "entidade": "Câmara Municipal" if n == 2 else "Município de Anahy",
            "nome": "Pessoa Pública", "cargo": cargo, "salarioBase": valor, "cpf": "ignorado"}


class Abertos(unittest.TestCase):
    def test_paginas_por_orgao_e_campos_permitidos(self):
        paginas = [{"paginaAtual": str(i), "totalPaginas": 2, "totalRegistros": 3, "registros": regs}
                   for i, regs in enumerate([[registro(1, "PREFEITA", "12.345,67"),
                                             registro(2, "VEREADOR", "0,00")],
                                            [registro(3, "ASSESSOR DE VEREADOR", "1,00")]], 1)]
        with patch.object(base, "ler_pagina", side_effect=paginas), patch.object(base.time, "sleep"):
            achados = base.vinculos(FONTE, ORGAOS, "2026-12-13")
        self.assertEqual(achados["Município de Anahy", "1"]["salario_base"], "12345.67")
        self.assertEqual(achados["Câmara Municipal", "2"]["salario_base"], "0.00")
        self.assertEqual(achados["Município de Anahy", "3"]["mandato"], "")
        self.assertEqual(set(achados["Câmara Municipal", "2"]), set(base.CAMPOS))

    def test_camara_com_servidor_adicional_e_eleitos_ja_encontrados(self):
        a = {"orgao": "prefeitura", "nome": "ALFA", "mandato": "prefeito"}
        b = {"orgao": "camara", "nome": "BETA", "mandato": "vereador"}
        c = {"orgao": "camara", "nome": "GAMA", "mandato": ""}
        primeira = {("Prefeitura", 1): a, ("Câmara", 2): b}
        segunda = {("Câmara", 2): b, ("Câmara", 3): c}
        with patch.object(base, "vinculos", side_effect=[primeira, segunda]):
            estado, linhas = base.consultar(ORGAOS, "2026-12-13", list(ORGAOS))
        self.assertEqual(linhas, [a, b, c])
        self.assertTrue(all(len(e["fontes_conferidas"].split()) == 2 for e in estado))

    def test_municipio_e_fornecedor(self):
        with self.assertRaises(ValueError):
            base.validar_entidades({"MUNICÍPIO DE SANTA MARIANA"}, PREF)
        publicas = base.validar_entidades({"MUNICÍPIO DE ANAHY", "IPM SISTEMAS LTDA"}, PREF)
        self.assertEqual(publicas, {"MUNICÍPIO DE ANAHY"})

    def test_nome_local_do_relatorio_mensal(self):
        alternativo = "https://anahy.atende.net/transparencia/item/folha-do-mes"
        item = {"nome": "Remuneração Nominal de cada Servidor", "url": alternativo}
        tabela = {"nome": "Tabela do padrão remuneratório dos servidores"}
        self.assertFalse(ipm_folha_aberta.item_mensal(tabela))
        with patch.object(ipm_folha_aberta, "componentes", return_value=[{"itens": [item]}]), \
                patch.object(ipm_folha_aberta, "oferece_csv", side_effect=[False, True]):
            self.assertEqual(ipm_folha_aberta.fonte_aberta(FONTE), alternativo)

    def test_entidade_exclui_previdencia_e_exige_municipio(self):
        opcoes = ["CAIXA DE PREV DO MUNICÍPIO DE ANAHY", "CÂMARA DE ANAHY", "MUNICÍPIO DE ANAHY"]
        self.assertEqual(ipm_folha_aberta.entidade_do_orgao(opcoes, PREF), "MUNICÍPIO DE ANAHY")
        self.assertEqual(ipm_folha_aberta.entidade_do_orgao(opcoes, CAM), "CÂMARA DE ANAHY")
        with self.assertRaises(ValueError):
            ipm_folha_aberta.entidade_do_orgao(["MUNICÍPIO DE SANTA MARIANA"], PREF)

    def test_falha_no_meio_nao_produz_retrato_parcial(self):
        primeira = {"paginaAtual": 1, "totalPaginas": 2, "totalRegistros": 2,
                    "registros": [registro(1, "PREFEITO", "1,00")]}
        for segunda in [primeira, dict(primeira, paginaAtual=2), OSError("sem rede")]:
            with self.subTest(segunda=segunda):
                with patch.object(base, "ler_pagina", side_effect=[primeira, segunda]), patch.object(base.time, "sleep"):
                    with self.assertRaises((ValueError, OSError)):
                        base.vinculos(FONTE, ORGAOS, "2026-12-13")

    def test_recorte_mensal_respeita_migracao_de_fornecedor(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            migrado = dict(PREF, ibge="4118204", municipio="Paranaguá", empresa="elotech")
            outro = dict(PREF, ibge="4100000", municipio="Outro", empresa="elotech")
            comum.gravar_csv(p/"orgaos.csv", [PREF, migrado, outro], list(PREF))
            comum.gravar_csv(p/"ipm-servidores-mensal"/"coleta.csv", [migrado], ["ibge", "orgao"])
            def linha(o):
                return {**o, "mandato": "prefeito", "nome": "Pessoa", "competencia": "2026-11", "bruto": "0.00"}
            with patch.object(comum, "PASTA_DADOS", p), patch.object(comum, "ORGAOS", p/"orgaos.csv"), \
                    patch.object(comum, "PASTA_POLITICOS", p/"politicos"):
                comum.gravar_csv(comum.politicos_do_robo("ipm"), [linha(PREF), linha(migrado)], comum.CAMPOS)
                comum.gravar_csv(comum.politicos_do_robo("elotech"), [linha(migrado), linha(outro)], comum.CAMPOS)
                rows = comum.ler_csv(ipm_exportacao.juntar_eleitos())
                self.assertEqual([(r["ibge"], r["empresa"]) for r in rows],
                                 [(PREF["ibge"], "ipm"), (migrado["ibge"], "elotech")])

    def test_csv_mensal_preserva_outras_pessoas_e_meses(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            comum.gravar_csv(p/"orgaos.csv", [PREF, CAM], list(PREF))
            csv_folha = p/"relatorio.csv"
            cab = "Nome Funcionário;Cargo;Salário Bruto;Salário Líquido\n"
            def salvar(s):
                csv_folha.write_bytes((cab + s).encode("cp1252"))

            with patch.object(comum, "PASTA_DADOS", p), patch.object(comum, "ORGAOS", p/"orgaos.csv"), patch.object(comum, "PASTA_POLITICOS", p/"politicos"), \
                    patch.object(comum, "PASTA_ESTADO", p/"estado"):
                def importar(mes):
                    return ipm_exportacao.importar(csv_folha, PREF["ibge"], "prefeitura", mes, FONTE)
                salvar("ALFA;PREFEITA;12.345,67;8.765,00\nBETA;VICE-PREFEITO;7700,00;\n"
                       "GAMA;VEREADORA;123,00;123,00\n")
                self.assertEqual(importar("2026-10"), (2, 0))
                self.assertEqual(importar("2026-11"), (2, 0))
                salvar("ALFA;PREFEITA;12.346,00;8.766,00\n")
                self.assertEqual(importar("2026-11"), (1, 0))
                self.assertEqual(importar("2026-11"), (1, 0))
                linhas = comum.ler_csv(comum.politicos_do_robo("ipm"))
                self.assertEqual(len(linhas), 4)
                self.assertEqual({(r["competencia"], r["bruto"]) for r in linhas if r["nome"] == "ALFA"},
                                 {("2026-10", "12345.67"), ("2026-11", "12346.00")})
                self.assertEqual(comum.ler_csv(comum.estado_do_robo("ipm"))[0]["linhas"], "4")
                salvar("SEM MANDATO;ASSESSOR;1,00;0,00\n")
                self.assertEqual(importar("2026-11"), (0, 1))
                servidores = comum.ler_csv(p/"ipm-servidores-mensal"/PREF["ibge"]/"prefeitura"/"2026-11.csv")
                self.assertEqual(servidores[0]["bruto"], "1.00")
                self.assertEqual(comum.ler_csv(comum.politicos_do_robo("ipm")), linhas)
