"""Dados da página /transparencia-verificada: índice, avisos, cobertura por estado, portal e órgãos em conferência.

    uv run -q python -m unittest tests.test_folha_municipal_indice_site
"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orcamento_pipeline.folha_municipal import indice_site


def gravar(pasta: Path, nome: str, linhas: list[dict]) -> Path:
    p = pasta / nome
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    return p


def org(municipio, orgao, publica="True", exporta="True", uf="SP", link="https://portal.invalido/folha", site=""):
    return dict(ibge="3500001", uf=uf, municipio=municipio, orgao=orgao, publica=publica, exporta=exporta, link=link,
                site=site)


def nota(municipio, orgao, uf="SP", fonte="orgao", formato="85"):
    return dict(uf=uf, municipio=municipio, ibge="3500001", orgao=orgao, mes_coleta="2026-12", disponibilidade="100",
                atualidade="100", nota_formato=formato, completude="50", fonte=fonte)


def marca(municipio, orgao, marca="", barreira="", mostrar="sim", uf="SP", datas=""):
    return dict(uf=uf, municipio=municipio, ibge="3500001", orgao=orgao, marca=marca, barreira=barreira,
                mostrar=mostrar, datas=datas)


class TestAviso(unittest.TestCase):
    def test_barreira_tem_nome_curto(self):
        self.assertEqual(indice_site.aviso(marca("A", "camara", barreira="cpf")), ("b", "Pede CPF"))
        self.assertEqual(indice_site.aviso(marca("A", "camara", barreira="captcha; login")),
                         ("b", "Pede captcha e Pede login"))

    def test_marca_que_nao_vai_ao_site_nao_vira_aviso(self):
        self.assertEqual(indice_site.aviso(marca("A", "camara", marca="nao-achamos", mostrar="nao")), ("", ""))
        self.assertEqual(indice_site.aviso(None), ("", ""))

    def test_fora_do_ar_leva_as_datas(self):
        m = marca("A", "camara", marca="fora-do-ar", datas="10/12 e 21/12")
        self.assertEqual(indice_site.aviso(m), ("m", "Fora do ar em 10/12 e 21/12"))


class TestIndice(unittest.TestCase):
    def test_media_das_notas_que_existem(self):
        self.assertEqual(indice_site.indice([100, 100, 85, 50]), 84)
        # folha do Tribunal de Contas: sem a nota de formato, a média das outras três
        self.assertEqual(indice_site.indice([100, 75, None, 50]), 75)
        self.assertIsNone(indice_site.indice([None, None, None, None]))

    def test_portal_sem_parametros(self):
        self.assertEqual(indice_site.portal({"link": "https://a.invalido/folha", "site": "https://a.invalido"}),
                         "https://a.invalido/folha")
        # link com matrícula ou token não serve para outra pessoa: vai o site do órgão
        self.assertEqual(indice_site.portal({"link": "https://a.invalido/f?matricula=1&token=x",
                                             "site": "https://a.invalido/"}), "https://a.invalido/")
        self.assertEqual(indice_site.portal({"link": "https://a.invalido/f?token=x", "site": ""}), "https://a.invalido/f")
        self.assertEqual(indice_site.portal(None), "")


class TestFatos(unittest.TestCase):
    def test_ultimo_mes_e_colunas(self):
        n = dict(meses_com_valor="10", mes_coleta="2026-12", atraso_meses="1", formato="api", faltam="lotacao; vinculo",
                 itens_conferidos="5")
        self.assertEqual(indice_site.fatos(n), [10, "2026-11", "api", "lotacao;vinculo", 5])
        # atraso que volta o ano
        self.assertEqual(indice_site._mes_antes("2026-02", 3), "2025-11")
        self.assertEqual(indice_site._mes_antes("2026-12", None), "")


class TestLetra(unittest.TestCase):
    def test_faixas(self):
        self.assertEqual([indice_site.letra(v, []) for v in (100, 90, 89, 75, 74, 50, 49, 0)],
                         ["A", "A", "B", "B", "C", "C", "D", "D"])
        self.assertEqual(indice_site.letra(None, ["cpf"]), "")

    def test_barreira_poe_menos_e_cpf_desce_uma_letra(self):
        self.assertEqual(indice_site.letra(95, ["captcha"]), "A−")
        self.assertEqual(indice_site.letra(95, ["anti-robo", "login"]), "A−")
        self.assertEqual(indice_site.letra(95, ["cpf"]), "B−")
        self.assertEqual(indice_site.letra(60, ["captcha", "cpf"]), "D−")
        # D já é a última: com CPF continua D, com o sinal
        self.assertEqual(indice_site.letra(30, ["cpf"]), "D−")


class TestMontar(unittest.TestCase):
    def montar(self, orgaos, notas, marcas):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            with mock.patch.object(indice_site, "ORGAOS", gravar(pasta, "orgaos.csv", orgaos)), \
                 mock.patch.object(indice_site, "NOTAS", gravar(pasta, "notas.csv", notas)), \
                 mock.patch.object(indice_site, "MARCAS", gravar(pasta, "marcas.csv", marcas)), \
                 mock.patch.object(indice_site, "estados", lambda: []):
                return indice_site.montar()

    def test_cobertura_e_todos_os_orgaos_na_lista(self):
        doc = self.montar(
            [org("Alfa", "prefeitura"), org("Alfa", "camara", "False", "False"), org("Beta", "prefeitura"),
             org("Beta", "camara"), org("Gama", "prefeitura", uf="RJ")],
            [nota("Alfa", "prefeitura"), nota("Alfa", "camara"), nota("Gama", "prefeitura", uf="RJ", fonte="tce", formato="")],
            [marca("Beta", "prefeitura", barreira="captcha"), marca("Beta", "camara", marca="nao-achamos", mostrar="nao")],
        )
        # [órgãos, entregaram, índice médio]: as notas de teste (100, 100, 85, 50) dão 84; sem formato, 83
        self.assertEqual(doc["ufs"], {"RJ": [1, 1, 83], "SP": [4, 2, 84]})
        self.assertEqual(doc["resumo"]["orgaos_no_pais"], 5)
        linhas = {(l[1], l[3]): l for l in doc["orgaos"]}
        self.assertEqual(len(linhas), 5)
        self.assertEqual(linhas[("Beta", "p")][6:8], ["b", "Pede captcha"])
        self.assertEqual(linhas[("Beta", "p")][10], "captcha")
        self.assertEqual(linhas[("Alfa", "p")][9:11], ["B", ""])
        # sem folha e sem marca mostrada: aparece, sem nota e sem acusar o portal
        self.assertEqual(linhas[("Beta", "c")][5:9], [None, "m", "Em conferência", [None]])
        self.assertEqual(linhas[("Alfa", "p")][4], "https://portal.invalido/folha")
        self.assertEqual(linhas[("Alfa", "p")][5], 84)
        self.assertEqual(linhas[("Alfa", "p")][8], [[100, 100, 85, 50, 84, "", [None, "", "", "", None]]])
        gama = linhas[("Gama", "p")][8][0]
        self.assertEqual((gama[2], gama[5]), (None, "tce"))
        self.assertEqual(doc["temas"][0]["id"], "folha-politicos")
        self.assertEqual(doc["resumo"]["em_conferencia"], 1)
        # o que disse ao PNTP × o que entregou
        p = doc["resumo"]["pntp"]
        self.assertEqual((p["publica_exporta"], p["publica_exporta_entregou"], p["publica_exporta_aviso"]), (4, 2, 1))
        self.assertEqual((p["nao_publica"], p["nao_publica_entregou"]), (1, 1))

    def test_nenhum_nome_de_pessoa(self):
        doc = self.montar([org("Alfa", "prefeitura")], [nota("Alfa", "prefeitura")], [marca("Zeta", "camara")])
        self.assertEqual(len(doc["colunas"]), len(doc["orgaos"][0]))
        self.assertNotIn("nome", doc["colunas"])


if __name__ == "__main__":
    unittest.main()
