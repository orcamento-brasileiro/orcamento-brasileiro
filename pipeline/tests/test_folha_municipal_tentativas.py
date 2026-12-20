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

from orcamento_pipeline.folha_municipal import cli, comum, robos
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
    for tipo in ANOTAR.get(o["orgao"], ()):   # o robô passa por uma barreira durante a coleta
        comum.anotar_barreira(tipo)
    if o["orgao"] == "prefeitura":
        raise SemConsulta("a Cloudflare pede verificação de navegador (403 'Just a moment')")
    linhas = [linha("2026-09", None, None), linha("2026-10", 10000.0, 8000.0), linha("2026-11", 10000.0, None)]
    return linhas, {"consulta": "folha", "ultimo_mes": "2026-11", "meses_publicados": "12", "cargos": "VEREADOR"}


ANOTAR: dict[str, tuple[str, ...]] = {}


class TestTentativas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = self.p = Path(self.tmp.name)
        comum.gravar_csv(p / "orgaos.csv", ORGAOS, list(ORGAOS[0]))
        robo = self.robo = SimpleNamespace(EMPRESAS={"falsa"}, coletar=coletar_falso)
        self.patches = [patch.object(cli, "ORGAOS", p / "orgaos.csv"), patch.object(comum, "PASTA_DADOS", p),
                        patch.object(comum, "PASTA_POLITICOS", p / "politicos"),
                        patch.object(comum, "PASTA_ESTADO", p / "estado"),
                        patch.object(cli.robos, "carregar", return_value={"falso": robo}),
                        patch.object(comum, "versao_do_codigo", return_value="abc1234"),
                        patch.dict(ANOTAR, clear=True)]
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

    def bloqueios(self):
        return {r["orgao"]: (r["situacao"], r["bloqueio"]) for r in self.tentativas()}

    def test_barreira_vencida_fica_marcada(self):
        # o robô passou o pedido de CPF e coletou: a tentativa diz "coletado" e guarda a barreira
        ANOTAR["camara"] = ("cpf",)
        self.coletar()
        self.assertEqual(self.bloqueios()["camara"], ("coletado", "cpf"))
        self.assertNotIn("barreira", comum.ler_csv(comum.estado_do_robo("falso"))[0])

    def test_barreira_declarada_no_robo(self):
        # BARREIRA fixa por órgão vale mesmo quando a coleta falha e passa na frente da regra do texto do erro
        self.robo.BARREIRA = {"prefeitura": "login"}
        self.coletar()
        self.assertEqual(self.bloqueios(), {"camara": ("coletado", ""), "prefeitura": ("sem-consulta", "login")})

    def test_declarada_e_anotada_se_juntam_sem_vazar_para_outro_orgao(self):
        self.robo.BARREIRA = "cpf"
        ANOTAR["camara"] = ("captcha", "cpf")
        self.coletar()
        self.assertEqual(self.bloqueios(), {"camara": ("coletado", "cpf; captcha"), "prefeitura": ("sem-consulta", "cpf")})

    def test_anotar_tipo_desconhecido(self):
        with self.assertRaises(ValueError):
            comum.anotar_barreira("pedagio")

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



class TestRobosDeclaram(unittest.TestCase):
    def test_robos_declaram_barreiras_conhecidas(self):
        declaradas = {}
        for nome, modulo in robos.carregar().items():
            b = getattr(modulo, "BARREIRA", None)
            if b is not None:
                declaradas[nome] = b
                for orgao in ("prefeitura", "camara"):
                    self.assertLessEqual(comum.barreira_declarada(modulo, {"orgao": orgao}), set(comum.BARREIRAS), nome)
        self.assertEqual(declaradas.get("barueri"), "cpf")
        self.assertEqual(comum.barreira_declarada(robos.carregar()["contagem"], {"orgao": "prefeitura"}), set())


if __name__ == "__main__":
    unittest.main()
