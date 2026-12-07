"""A coluna `bloqueio` da lista de pendentes e o estado com uma linha por órgão (sem rede)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline.folha_municipal.comum import CAMPOS_ESTADO, gravar_csv, ler_estado
from orcamento_pipeline.folha_municipal.pendentes import bloqueio


def sc(erro: str, empresa: str = "x") -> dict:
    return {"situacao": "sem-consulta", "empresa": empresa, "erro": erro}


class Bloqueio(unittest.TestCase):
    def test_tipos(self):
        casos = {
            "o portal pede nome, CPF e e-mail de quem consulta para mostrar a folha (LGPD)": "cpf",
            "a página de salários da Câmara de São Paulo pede o CPF de quem consulta": "cpf",
            "a folha de pagamento da Cecam abre com captcha de imagem": "captcha",
            "as consultas pedem reCAPTCHA no formulário": "captcha",
            "a Cloudflare pede verificação de navegador (403 'Just a moment'); não contornado": "anti-robo",
            "toda página responde 403 \"Attention Required\"": "anti-robo",
            "a página da folha pede login (https://x.leg.br/transparencia/recursos-humanos)": "login",
            "a API GraphQL responde AUTH_NOT_AUTHENTICATED sem login": "login",
            "chamadas Livewire que exigem o token de sessão (_token)": "token",
            "o portal responde 406 a robôs e o site só liga para o contracheque (que pede login)": "anti-robo",
            "leva a folha para o JLSoft e para o Portal RH, que pedem login": "login",
        }
        for erro, tipo in casos.items():
            self.assertEqual(bloqueio(sc(erro)), tipo, erro)

    def test_nao_e_bloqueio(self):
        for erro in ("link sem folha ou sem token: https://x.ma.gov.br/",
                     "a folha de pagamento do portal está vazia (nenhum mês publicado)",
                     "RuntimeError: item de folha de outro tipo (Cadastro Funcionários): rever o robô",
                     "o PDF tem CPF: o robô lê só nome, cargo e valores",
                     "o site só publica PDFs de 2022; o contracheque (/contra-cheque/) pede login e senha",
                     "só há a publicação anual de cargos e o holerite da Fiorilli com login",
                     "ConnectionError: 500 SQL Server Login failed for user 'ps'",
                     "link sem folha ou sem token: https://administracaopublica.com.br/x?token=e454"):
            self.assertEqual(bloqueio(sc(erro)), "", erro)

    def test_so_sem_consulta_e_erro(self):
        self.assertEqual(bloqueio({"situacao": "coletado", "empresa": "x", "erro": "captcha"}), "")
        self.assertEqual(bloqueio({"situacao": "fonte-conhecida", "empresa": "ipm", "erro": ""}), "captcha")


class EstadoUmaLinhaPorOrgao(unittest.TestCase):
    def test_vale_o_robo_de_hoje(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "estado").mkdir()
            base = {c: "" for c in CAMPOS_ESTADO} | {"uf": "MG", "municipio": "Arcos", "orgao": "camara"}
            gravar_csv(d / "estado" / "cidade360.csv",
                       [base | {"empresa": "outra:cidade360.cloud", "situacao": "coletado"}], CAMPOS_ESTADO)
            gravar_csv(d / "estado" / "interlegis.csv",
                       [base | {"empresa": "interlegis", "situacao": "sem-consulta", "atualizado_em": "2026-12-07"}],
                       CAMPOS_ESTADO)
            gravar_csv(d / "orgaos.csv", [{"uf": "MG", "municipio": "Arcos", "orgao": "camara",
                                           "empresa": "outra:cidade360.cloud"}], ["uf", "municipio", "orgao", "empresa"])
            est = ler_estado(d / "estado", d / "orgaos.csv")
            self.assertEqual([(r["empresa"], r["situacao"]) for r in est], [("outra:cidade360.cloud", "coletado")])


if __name__ == "__main__":
    unittest.main()
