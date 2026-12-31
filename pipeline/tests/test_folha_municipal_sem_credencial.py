"""O texto de um erro vai para arquivos públicos: nenhum pode levar a senha de um serviço que o robô usa.

    uv run -q python -m unittest tests.test_folha_municipal_sem_credencial
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from orcamento_pipeline.folha_municipal import cli, comum, publicar

ORGAO = dict(ibge="3500001", uf="SP", municipio="Cidade Inventada", orgao="camara", empresa="falsa",
             link="https://exemplo.invalido/camara")
SEGREDO = "senhainventada"
URL = f"wss://cliente-zone-teste:{SEGREDO}@navegador.invalido:9222"
# o texto que o Playwright escreve quando a conexão não abre
ERRO = f"BrowserType.connect_over_cdp: Timeout 30000ms exceeded.\nCall log:\n  - <ws connecting> {URL}/\n"


class TestSemCredencial(unittest.TestCase):
    def test_formas_da_credencial(self):
        for texto, esperado in (
                (ERRO, ERRO.replace(f"cliente-zone-teste:{SEGREDO}", "[oculto]")),
                (f"proxy cliente:{SEGREDO}@10.0.0.1:8080 recusou", "proxy [oculto]@10.0.0.1:8080 recusou"),
                (f"https://a.invalido/v1?apiKey={SEGREDO}&x=1", "https://a.invalido/v1?apiKey=[oculto]&x=1"),
                (f"wss://a.invalido/s?token={SEGREDO}", "wss://a.invalido/s?token=[oculto]")):
            with self.subTest(texto=texto):
                self.assertEqual(comum.sem_credencial(texto), esperado)

    def test_valor_de_variavel_secreta(self):
        with patch.dict(os.environ, {"CAPSOLVER_API_KEY": SEGREDO}):
            self.assertEqual(comum.sem_credencial(f"chave {SEGREDO} recusada"), "chave [oculto] recusada")

    def test_texto_comum_fica_igual(self):
        for texto in ("", "ConnectionError: https://a.invalido:8443/folha?ano=2026&mes=11: timed out",
                      "o portal respondeu 403 às 10:30 (contato@cidade.invalido)",
                      "a página só responde com um token de sessão"):
            with self.subTest(texto=texto):
                self.assertEqual(comum.sem_credencial(texto), texto)

    def test_esconde_antes_de_cortar(self):
        corte = ERRO.index(SEGREDO) + 5   # no meio da senha: o que sobra não tem mais o @
        self.assertNotIn(SEGREDO[:5], comum.texto_do_erro(TimeoutError(ERRO), corte + len("TimeoutError: ")))

    def test_coleta_que_falha_nao_grava_a_senha(self):
        def falhar(o, meses):
            raise TimeoutError(ERRO)

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            comum.gravar_csv(p / "orgaos.csv", [ORGAO], list(ORGAO))
            robo = SimpleNamespace(EMPRESAS={"falsa"}, coletar=falhar)
            with patch.object(cli, "ORGAOS", p / "orgaos.csv"), patch.object(comum, "PASTA_DADOS", p), \
                    patch.object(comum, "PASTA_POLITICOS", p / "politicos"), \
                    patch.object(comum, "PASTA_ESTADO", p / "estado"), \
                    patch.object(cli.robos, "carregar", return_value={"falso": robo}), \
                    patch.object(comum, "versao_do_codigo", return_value="abc1234"), \
                    patch.object(comum.Http, "chamar", side_effect=ConnectionError(ERRO)):
                cli.coletar("falso", None, 1, 1, None)
                estado = comum.ler_csv(comum.estado_do_robo("falso"))
                tentativas = comum.ler_csv(comum.tentativas_do_robo("falso"))
            self.assertEqual(estado[0]["situacao"], "erro")
            self.assertIn("connect_over_cdp", estado[0]["erro"])   # o motivo continua legível
            self.assertEqual(len(tentativas), 1)
            for arq in p.rglob("*.csv"):
                self.assertNotIn(SEGREDO, arq.read_text(encoding="utf-8"), arq.name)

    def test_a_gravacao_e_a_publicacao_tambem_escondem(self):
        """O texto cru que já está num arquivo antigo não segue adiante."""
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "x.csv"
            comum.gravar_csv(arq, [{"uf": "SP", "erro": ERRO}], ["uf", "erro"])
            self.assertNotIn(SEGREDO, arq.read_text(encoding="utf-8"))
        self.assertNotIn(SEGREDO, repr(publicar.tentativa_publica({"erro": ERRO})))

    def test_arquivos_do_repositorio(self):
        for arq in comum.PASTA_REF.rglob("*"):
            if arq.suffix in (".csv", ".json"):
                achado = re.search(r"://[^\s/@:\"']+:[^\s/@\"']+@", arq.read_text(encoding="utf-8"))
                self.assertIsNone(achado, f"{arq.name} tem uma URL com usuário e senha")


if __name__ == "__main__":
    unittest.main()
