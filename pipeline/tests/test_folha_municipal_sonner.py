"""Robô da Sonner sem rede: respostas falsas da lista de funcionalidades do Portal Cidadão."""

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sonner

BASE = "https://prata.sonner.com.br"


def item(chave, titulo, componente, pai="PESSOAL", login=False):
    return {"numericKey": chave, "id": f"{pai.lower()}-{chave}", "title": titulo, "level": "item",
            "itemType": "BUILTIN", "parentId": pai, "hasChildren": False, "componentKey": componente,
            "requerAutenticacao": login}


def pasta(chave, ident, titulo, pai="TRANSPARENCIA"):
    return {"numericKey": chave, "id": ident, "title": titulo, "level": "folder", "parentId": pai,
            "hasChildren": True, "componentKey": None, "requerAutenticacao": False}


# Carneirinho: as consultas de folha dentro de uma pasta da Transparência
RAIZ = [item(75, "Demonstrativo de Gastos com Pessoal", "ctp-demonstrativo-gasto-pessoal"),
        pasta(6, "transparencia-folha-de-pagamento-kyzjyb", "Folha de Pagamento"),
        pasta(7, "transparencia-licitacao-xz0eug", "Licitação")]
PASTAS = {
    "transparencia-folha-de-pagamento-kyzjyb": [
        item(21, "Visualização de salários de funcionários públicos", "grh-visualiza-salario-funcionario"),
        item(22, "Listagem de funcionários", "grh-lista-funcionario"),
        item(24, "Folha de pagamento sintético", "grh-folha-pagto-sintetico")],
    "transparencia-licitacao-xz0eug": [item(74, "Rol de licitações", "lic-rol-licitacoes", "LICITACOES")],
}

ORGAO = {"uf": "MG", "municipio": "Prata", "orgao": "prefeitura", "ibge": "3152808",
         "empresa": "outra:sonner.com.br",
         "link": "https://prata.sonner.com.br/portalcidadao/#78c3e513dd43cb27d8a3e2f376196ffc"}


class HttpFalso:
    def __init__(self, raiz=RAIZ, pastas=PASTAS, novo="true", status=200):
        self.raiz, self.pastas, self.novo, self.status, self.pedidos = raiz, pastas, novo, status, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert corpo is None, "o robô só lê, não manda busca"
        assert "/pic/api/visualiza-salario" not in url and "/pic/api/lista-funcionario" not in url, url
        self.pedidos.append(url)
        if self.status != 200:
            return self.status, b"erro"
        if url.endswith(sonner.NOVO_ATIVO):
            return 200, self.novo.encode()
        assert url.startswith(BASE + sonner.FUNCIONALIDADE), url
        if "?node=" in url:
            return 200, json.dumps(self.pastas.get(url.split("?node=")[1], [])).encode()
        return 200, json.dumps(self.raiz).encode()


def coletar(http):
    return sonner.coletar(ORGAO, 12, sonner.Sonner(BASE, http))


class TestSonner(unittest.TestCase):
    def test_raiz(self):
        self.assertEqual(sonner.raiz(ORGAO["link"]), BASE)
        self.assertEqual(sonner.raiz("prata.sonner.com.br/portalcidadao/"), BASE)
        with self.assertRaises(SemConsulta):
            sonner.raiz("")

    def test_consultas_com_recaptcha_viram_sem_consulta(self):
        h = HttpFalso()
        with self.assertRaisesRegex(SemConsulta, "reCAPTCHA") as c:
            coletar(h)
        self.assertIn("Visualização de salários", str(c.exception))
        # só a lista de funcionalidades: nenhuma chamada às consultas de folha
        self.assertTrue(all(sonner.FUNCIONALIDADE in u or sonner.NOVO_ATIVO in u for u in h.pedidos))
        self.assertIn(BASE + sonner.FUNCIONALIDADE + "?node=transparencia-folha-de-pagamento-kyzjyb", h.pedidos)

    def test_sem_consulta_de_folha(self):
        h = HttpFalso(pastas={"transparencia-licitacao-xz0eug": PASTAS["transparencia-licitacao-xz0eug"]})
        with self.assertRaisesRegex(SemConsulta, "não tem consulta de remuneração"):
            coletar(h)

    def test_folha_so_com_login(self):
        raiz = [item(21, "Visualização de salários", "grh-visualiza-salario-funcionario", login=True)]
        with self.assertRaisesRegex(SemConsulta, "login"):
            coletar(HttpFalso(raiz=raiz, pastas={}))

    def test_outros_itens_de_pessoal_vao_na_mensagem(self):
        # Prefeitura de Uberaba e Suzano: links, páginas e telas de outro tipo junto das telas com reCAPTCHA
        raiz = RAIZ + [dict(item(81, "Comparativo Quantidade de Servidores", None), itemType="LINK"),
                       dict(item(108, "Lei e Tabela Remuneratória Cargos e Funções", None), itemType="HTML"),
                       item(59, "Cadastro Funcionários do Acordo do Terceiro Setor", "gts-cadastro-funcionarios",
                            login=True)]
        with self.assertRaisesRegex(SemConsulta, "reCAPTCHA") as c:
            coletar(HttpFalso(raiz=raiz))
        msg = str(c.exception)
        self.assertIn("que o robô não lê: Cadastro Funcionários do Acordo do Terceiro Setor (tela, com login); "
                      "Comparativo Quantidade de Servidores (link)", msg)
        self.assertNotIn("Tabela Remuneratória", msg)

    def test_so_arquivos_de_pessoal_viram_sem_consulta(self):
        # Câmara de Uberaba: nenhuma tela de folha, só arquivos (relação de servidores, vereadores, cargos)
        pasta_rh = pasta(9, "transparencia-relacao-nominal-de-servidores-p7ox32", "Relação Nominal de Servidores")
        arquivos = [dict(item(150 + i, t, None, "TRANSPARENCIA"), itemType="ARQUIVO")
                    for i, t in enumerate(["Servidores Efetivos 2026", "Vereadores - Legislatura 2025/2028",
                                           "Relatório dos funcionários terceirizados 2026.", "Cargos e salários",
                                           "Servidores Efetivos 2025", "Servidores Cedidos 2025",
                                           "Servidores Cedidos 2026", "Servidores Efetivos 2024"])]
        h = HttpFalso(raiz=[pasta_rh], pastas={pasta_rh["id"]: arquivos})
        with self.assertRaisesRegex(SemConsulta, "não tem consulta de remuneração por servidor") as c:
            coletar(h)
        self.assertIn("(arquivo)", str(c.exception))
        self.assertIn("e mais 2", str(c.exception))   # 8 itens, a mensagem mostra 6
        self.assertNotIn("get-midia", " ".join(h.pedidos))   # não baixa os arquivos

    def test_tabela_de_salarios_nao_e_folha(self):
        # Câmara de Osasco: documentos sobre salários (estatuto, tabela de cargos) não são a folha nominal
        raiz = RAIZ + [dict(item(91, "Tabela de Cargos e Salários 2026", None), itemType="LINK"),
                       dict(item(92, "Estatuto do Servidor (Funcionário) Público.", None), itemType="LINK")]
        with self.assertRaisesRegex(SemConsulta, "reCAPTCHA"):
            coletar(HttpFalso(raiz=raiz))

    def test_portal_antigo_pede_revisao(self):
        with self.assertRaisesRegex(RuntimeError, "antigo"):
            coletar(HttpFalso(novo="false"))

    def test_fora_do_ar_vira_erro(self):
        with self.assertRaises(ConnectionError):
            coletar(HttpFalso(status=502))

    def test_empresas(self):
        self.assertEqual(sonner.EMPRESAS, ("outra:sonner.com.br",))


if __name__ == "__main__":
    unittest.main()
