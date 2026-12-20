"""Dados da página /transparencia-verificada: avisos, cobertura por estado e órgãos em conferência; sem rede.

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


def org(municipio, orgao, publica="True", exporta="True", uf="SP"):
    return dict(ibge="3500001", uf=uf, municipio=municipio, orgao=orgao, publica=publica, exporta=exporta)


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


class TestMontar(unittest.TestCase):
    def montar(self, orgaos, notas, marcas):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            with mock.patch.object(indice_site, "ORGAOS", gravar(pasta, "orgaos.csv", orgaos)), \
                 mock.patch.object(indice_site, "NOTAS", gravar(pasta, "notas.csv", notas)), \
                 mock.patch.object(indice_site, "MARCAS", gravar(pasta, "marcas.csv", marcas)):
                return indice_site.montar()

    def test_cobertura_e_todos_os_orgaos_na_lista(self):
        doc = self.montar(
            [org("Alfa", "prefeitura"), org("Alfa", "camara", "False", "False"), org("Beta", "prefeitura"),
             org("Beta", "camara"), org("Gama", "prefeitura", uf="RJ")],
            [nota("Alfa", "prefeitura"), nota("Alfa", "camara"), nota("Gama", "prefeitura", uf="RJ", fonte="tce", formato="")],
            [marca("Beta", "prefeitura", barreira="captcha"), marca("Beta", "camara", marca="nao-achamos", mostrar="nao")],
        )
        self.assertEqual(doc["ufs"], {"RJ": [1, 1], "SP": [4, 2]})
        self.assertEqual(doc["resumo"]["orgaos_no_pais"], 5)
        linhas = {(l[1], l[3]): l for l in doc["orgaos"]}
        self.assertEqual(len(linhas), 5)
        self.assertEqual(linhas[("Beta", "p")][8:10], ["b", "Pede captcha"])
        # sem folha e sem marca mostrada: aparece, sem acusar o portal
        self.assertEqual(linhas[("Beta", "c")][4:10], [None, None, None, None, "m", "Em conferência"])
        self.assertEqual(linhas[("Gama", "p")][10], "tce")
        self.assertEqual(linhas[("Gama", "p")][6], None)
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
