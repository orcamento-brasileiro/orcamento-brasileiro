"""Registro por tentativa: cada `coletar` acrescenta uma linha por órgão em tentativas/<robô>.csv, sem rede e sem
mudar o estado nem os políticos.

    uv run -q python -m unittest tests.test_folha_municipal_tentativas
"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from orcamento_pipeline.folha_municipal import cli, comum
from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta

ORGAOS = [
    dict(ibge="3500001", uf="SP", municipio="Cidade Inventada", orgao="camara", empresa="falsa",
         link="https://exemplo.invalido/camara"),
    dict(ibge="3500002", uf="SP", municipio="Outra Inventada", orgao="prefeitura", empresa="falsa",
         link="https://exemplo.invalido/prefeitura"),
]


def linha(comp, bruto, liquido):
    return Linha(ibge=3500001, uf="SP", municipio="Cidade Inventada", orgao="camara", empresa="falsa",
                 mandato="vereador", nome="FULANO", cargo="VEREADOR", competencia=comp, bruto=bruto, liquido=liquido,
                 situacao="", fonte="https://exemplo.invalido/camara", coletado_em="2026-12-20")


def coletar_falso(o, meses):
    if o["orgao"] == "prefeitura":
        raise SemConsulta("a Cloudflare pede verificação de navegador (403 'Just a moment')")
    linhas = [linha("2026-09", None, None), linha("2026-10", 10000.0, 8000.0), linha("2026-11", 10000.0, None)]
    return linhas, {"consulta": "folha", "ultimo_mes": "2026-11", "meses_publicados": "12", "cargos": "VEREADOR",
                    "barreira": BARREIRA.get("camara", "")}


BARREIRA: dict[str, str] = {}


class TestTentativas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = self.p = Path(self.tmp.name)
        comum.gravar_csv(p / "orgaos.csv", ORGAOS, list(ORGAOS[0]))
        robo = SimpleNamespace(EMPRESAS={"falsa"}, coletar=coletar_falso)
        self.patches = [patch.object(cli, "ORGAOS", p / "orgaos.csv"), patch.object(comum, "PASTA_DADOS", p),
                        patch.object(comum, "PASTA_POLITICOS", p / "politicos"),
                        patch.object(comum, "PASTA_ESTADO", p / "estado"),
                        patch.object(cli.robos, "carregar", return_value={"falso": robo}),
                        patch.object(comum, "versao_do_codigo", return_value="abc1234")]
        for x in self.patches:
            x.start()

    def tearDown(self):
        for x in reversed(self.patches):
            x.stop()
        self.tmp.cleanup()

    def coletar(self):
        cli.coletar("falso", None, 3, 1, None)

    def tentativas(self):
        return comum.ler_csv(comum.tentativas_do_robo("falso"))

    def test_uma_linha_por_orgao_com_o_que_veio(self):
        self.coletar()
        t = {r["orgao"]: r for r in self.tentativas()}
        self.assertEqual(set(t), {"camara", "prefeitura"})
        cam, pref = t["camara"], t["prefeitura"]
        self.assertEqual((cam["situacao"], cam["robo"], cam["versao"], cam["meses_pedidos"]),
                         ("coletado", "falso", "abc1234", "3"))
        # meses e contagens saem das linhas: o mês sem valor não conta
        self.assertEqual((cam["meses_com_valor"], cam["primeiro_mes_dados"], cam["ultimo_mes_dados"]),
                         ("2", "2026-10", "2026-11"))
        self.assertEqual((cam["linhas"], cam["com_bruto"], cam["com_liquido"]), ("3", "2", "1"))
        self.assertEqual((cam["ultimo_mes"], cam["consulta"], cam["erro"], cam["bloqueio"]),
                         ("2026-11", "folha", "", ""))
        self.assertTrue(cam["momento"].endswith("+00:00"))
        float(cam["duracao_s"])
        self.assertEqual((pref["situacao"], pref["bloqueio"], pref["meses_com_valor"], pref["linhas"]),
                         ("sem-consulta", "anti-robo", "0", "0"))
        self.assertIn("Cloudflare", pref["erro"])

    def test_barreira_vencida_fica_marcada(self):
        # o robô passou o pedido de CPF e coletou: a tentativa diz "coletado" e guarda a barreira
        with patch.dict(BARREIRA, {"camara": "cpf"}):
            self.coletar()
        cam = next(r for r in self.tentativas() if r["orgao"] == "camara")
        self.assertEqual((cam["situacao"], cam["bloqueio"]), ("coletado", "cpf"))
        self.assertNotIn("barreira", comum.ler_csv(comum.estado_do_robo("falso"))[0])

    def test_acrescenta_sem_sobrescrever(self):
        self.coletar()
        self.coletar()
        arq = comum.tentativas_do_robo("falso")
        with arq.open(encoding="utf-8") as f:
            cab = next(csv.reader(f))
        self.assertEqual(cab, comum.CAMPOS_TENTATIVA)
        self.assertEqual(len(self.tentativas()), 4)
        self.assertEqual(arq.read_text(encoding="utf-8").count("momento,"), 1)   # um cabeçalho só
        self.assertEqual(len(comum.ler_csv(comum.estado_do_robo("falso"))), 2)  # o estado segue com a última

    def test_estado_e_politicos_nao_mudam(self):
        self.coletar()
        arquivos = [comum.estado_do_robo("falso"), comum.politicos_do_robo("falso")]
        com_registro = [a.read_bytes() for a in arquivos]
        for a in arquivos:
            a.unlink()
        with patch.object(comum, "registrar_tentativa"):
            self.coletar()
        self.assertEqual([a.read_bytes() for a in arquivos], com_registro)
        with arquivos[0].open(encoding="utf-8") as f:
            self.assertEqual(next(csv.reader(f)), comum.CAMPOS_ESTADO)


if __name__ == "__main__":
    unittest.main()
