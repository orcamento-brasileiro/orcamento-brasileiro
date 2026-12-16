"""Testes do robô de despesa da Núcleo Gov, sem rede: respostas falsas dos módulos Megasoft, Centi e sgdespesas.

    uv run -q python -m unittest tests.test_despesa_municipal_nucleogov
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.despesa_municipal import comum
from orcamento_pipeline.despesa_municipal.robos import nucleogov as ng
from orcamento_pipeline.pagamentos_sp import (EMENDA_ESTADO, EMENDA_UNIAO, ESTADO, FONTES, FUNDEB, PROPRIO,
                                              UNIAO)

ORGAO = {"ibge": "5200100", "uf": "GO", "municipio": "Abadiânia", "orgao": "prefeitura",
         "link": "https://acessoainformacao.abadiania.go.gov.br/cidadao/transparencia/mgservidores"}


def _cpf_de_teste() -> str:
    """Um CPF com os dígitos verificadores certos, montado aqui para não ficar escrito no repositório."""
    base = [int(c) for c in "123456789"]
    for n in (10, 11):
        d = sum(x * p for x, p in zip(base, range(n, 1, -1))) * 10 % 11 % 10
        base.append(d)
    s = "".join(map(str, base))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


CPF_TESTE = _cpf_de_teste()
CPF_DIGITOS = CPF_TESTE.replace(".", "").replace("-", "")

MEGASOFT_EMPRESA = {
    "codigo": 148094, "numeroDoTcm": 148094, "data": "28/09/2025",
    "nomeDoFornecedor": "CONSTRUARQ CONSTRUCAO E ARQUITETURA LTDA",
    "cnpjENomeDoFornecedor": "13.369.492/0001-39/CONSTRUARQ CONSTRUCAO E ARQUITETURA LTDA",
    "valorDoEmpenho": 986825.59, "valorDaAnulacaoDoEmpenho": 0, "valorDaLiquidacao": 777000,
    "valorDaAnulacaoDaLiquidacao": 0, "valorDoPagamento": 777000, "valorAnulacaoDoPagamento": 0,
    "tituloDaFonte": "1.81.000 - Emendas Parlamentares Individuais",
    "codigoENomeDoOrgao": "2 - PODER EXECUTIVO ABADIANIA",
    "codigoENomeDaNaturezaDespesa": "449051 - OBRAS E INSTALACOES",
    "codigoENomeDaModalidade": "4 - CONCORRÊNCIA", "historico": "PAVIMENTAÇÃO EM BLOQUETES, CONTRATO 73/2025"}
MEGASOFT_PESSOA = MEGASOFT_EMPRESA | {
    "nomeDoFornecedor": "FULANO DE TAL", "cnpjENomeDoFornecedor": f"{CPF_TESTE}/FULANO DE TAL",
    "tituloDaFonte": "1.00.000 - Recursos Não vinculados de Impostos",
    "historico": f"DIÁRIA DE VIAGEM DO SR. FULANO DE TAL, CPF {CPF_TESTE}"}
CENTI = {
    "Id": 134357, "Numero": "134357", "Data": "30/11/2025", "Fornecedor": "BELTRANO", "ValorEmpenhado": "1.300,00",
    "ValorAnulacao": "300,00", "ValorLiquidado": "1.000,00", "ValorPago": "1.000,00",
    "FonteRecurso": "1.07 - TRANSFERÊNCIA DE RECURSOS DO SISTEMA ÚNICO DE SAÚDE - SUS",
    "DestinacaoRecurso": "008 - PISO DE ATENÇÃO BÁSICA - PAB", "OrgaoGestor": "FUNDO MUNICIPAL DE SAUDE",
    "CpfCnpjCredor": "032.xxx.xxx-52", "LicitacaoModalidade": "Dispensa", "Historico": "DIÁRIA DE BELTRANO",
    "Elemento": "3.3.90.14.00 - DIÁRIAS - PESSOAL CIVIL", "TotalRegistros": 1}


class PortalFalso:
    """Faz o papel de nucleogov.Portal: api(acao, **params) responde por uma função."""

    def __init__(self, responder):
        self.base = "https://acessoainformacao.abadiania.go.gov.br"
        self.responder, self.pedidos = responder, []

    def api(self, acao, **params):
        self.pedidos.append((acao, params))
        return self.responder(acao, params)


class Linhas(unittest.TestCase):
    def test_megasoft_empresa_com_emenda(self):
        d = ng.linha_megasoft(MEGASOFT_EMPRESA, ORGAO, "c")
        self.assertEqual((d.tipo_credor, d.cnpj, d.credor), ("empresa", "13369492000139",
                                                            "CONSTRUARQ CONSTRUCAO E ARQUITETURA LTDA"))
        self.assertEqual((d.fonte_codigo, d.fonte), ("1.81.000", "Emendas Parlamentares Individuais"))
        self.assertEqual(d.origem, FONTES[EMENDA_UNIAO])
        self.assertEqual((d.empenhado, d.liquidado, d.pago, d.data), (986825.59, 777000, 777000, "2025-09-28"))
        self.assertIn("BLOQUETES", d.historico)

    def test_megasoft_pessoa_sai_sem_nome_cpf_e_historico(self):
        d = ng.linha_megasoft(MEGASOFT_PESSOA, ORGAO, "c")
        self.assertEqual((d.tipo_credor, d.credor, d.cnpj, d.historico), ("pessoa", "", "", ""))
        self.assertNotIn(CPF_DIGITOS, json.dumps(d.__dict__).replace(".", "").replace("-", ""))

    def test_centi_junta_fonte_e_destinacao(self):
        d = ng.linha_centi(CENTI, ORGAO, "c")
        self.assertEqual(d.fonte_codigo, "1.07.008")
        self.assertEqual(d.origem, FONTES[UNIAO])
        self.assertEqual((d.tipo_credor, d.credor, d.empenhado, d.pago), ("pessoa", "", 1000.0, 1000.0))


class Origem(unittest.TestCase):
    def test_fontes(self):
        casos = {
            ("1.81.000", "Emendas Parlamentares Individuais"): EMENDA_UNIAO,
            ("182.017", "Emenda Parlamentar de Bancada - MAC"): EMENDA_UNIAO,
            ("137.519", "Emendas Parlamentares Individuais -ESTADO- FMS"): EMENDA_ESTADO,
            ("1.37.000", "Emendas Parl Ind. final definida Estados"): EMENDA_ESTADO,
            ("1.706", "Transferência Especial da União"): EMENDA_UNIAO,
            ("17100000", "Transferência Especial dos Estados"): EMENDA_ESTADO,
            ("181.000", "Fonte 81"): EMENDA_UNIAO,          # só o código diz (tabela do TCM-GO)
            ("1.00.000", "Recursos Não vinculados de Impostos"): PROPRIO,
            ("1.18.000", "FUNDEB 70%"): FUNDEB,
            ("1.31.000", "Transferência de Recursos do SUS-Estados"): ESTADO,
            ("1.15.051", "Transferências PNAE"): UNIAO,
            ("1.07.010", "Programa de Saúde da Família - PSF"): UNIAO,   # só o grupo 07 diz (SUS da União)
            ("1.25.000", "Convênios - Estado/Saúde"): ESTADO,
        }
        for (cod, desc), esperado in casos.items():
            self.assertEqual(comum.origem(cod, desc), esperado, (cod, desc))


class Cpf(unittest.TestCase):
    def test_checagem_de_11_digitos(self):
        with self.assertRaises(SystemExit):
            comum.checar_cpf([{"municipio": "X", "empenho": "1", "credor": f"JOAO {CPF_TESTE}"}])
        comum.checar_cpf([{"municipio": "X", "empenho": "1", "cnpj": "13369492000139"}])

    def test_nome_de_mei_perde_o_cpf(self):
        self.assertEqual(comum.credor("13.369.492/0001-39", "JOAO DA SILVA " + CPF_DIGITOS),
                         ("empresa", "JOAO DA SILVA", "13369492000139"))


class Centi(unittest.TestCase):
    def test_mes_vazio_e_dividido_ate_achar(self):
        """O Centi devolve [] quando o período tem empenhos demais: o robô divide até achar."""
        def responder(acao, p):
            ini, fim = (date(*map(int, reversed(p[k].split("/")))) for k in ("data_inicio", "data_fim"))
            if (fim - ini).days > 10:
                return []
            return [CENTI | {"Id": ini.day, "Numero": str(ini.day)}] if ini <= date(2025, 4, 30) else []
        regs = ng._centi_periodo(PortalFalso(responder), date(2025, 4, 1), date(2025, 4, 30))
        self.assertGreaterEqual(len(regs), 3)
        self.assertEqual(len({r["Numero"] for r in regs}), len(regs))


class Sg(unittest.TestCase):
    def test_so_fontes_de_emenda_somadas_por_empenho(self):
        fontes = [{"id": "100.000", "valor": "Recursos Ordinários"},
                  {"id": "181.000", "valor": "Emendas Parlamentares Individuais UNIAO Finalidade Definida"}]
        base = {"chave_empenho": "387219", "empenho": "E1", "orgao_empenho": "1",
                "cpf_cnpj": "13.369.492/0001-39", "fornecedor": "CONSTRUARQ", "licitacao_label": "Concorrência"}
        movs = [base | {"movimento": "Empenho", "valor": "1.000,00", "data": "02/03/2025"},
                base | {"movimento": "Liquidação", "valor": "600,00", "data": "02/04/2025"},
                base | {"movimento": "Pagamento", "valor": "600,00", "data": "05/04/2025"}]

        def responder(acao, p):
            if acao == "sgdespesas/fontes":
                return fontes
            self.assertEqual(p["fonte"], "181.000")
            return {"total": "3", "dados": movs if p["limit"].startswith("0,") else []}
        portal = PortalFalso(responder)
        linhas = ng._sg(portal, ORGAO, 2025)
        self.assertEqual(len(linhas), 1)
        d = linhas[0]
        self.assertEqual((d.empenhado, d.liquidado, d.pago, d.data), (1000.0, 600.0, 600.0, "2025-03-02"))
        self.assertEqual((d.cnpj, d.origem), ("13369492000139", FONTES[EMENDA_UNIAO]))
        self.assertNotIn("100.000", [p.get("fonte") for _, p in portal.pedidos])


if __name__ == "__main__":
    unittest.main()
