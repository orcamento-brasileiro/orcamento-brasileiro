"""Robô da Top Solutions, sem rede: um Http falso responde como a API do portal."""

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import topsolutions as ts

LINK = "https://cmaresrn.transparencia.topsolutionsrn.com.br/servidores?data=04/2026"
ORGAO = {"uf": "RN", "municipio": "Arês", "orgao": "camara", "ibge": "2401206", "empresa": "top-solutions-rn",
         "link": LINK}
SEM_MES = (400, {"data": {}, "ok": False, "metadata": {"message": "SVD001", "statusCode": 400}})


def _linha(nome, cargo, funcao, bruto, obrig, outros=None, tipo=0, vinculo="Eletivo"):
    return {"nome": nome, "cpf": "###.123.456-##", "vinculo": vinculo, "cargo": cargo, "funcao": funcao,
            "cargoFuncao": "/".join(x for x in (cargo, funcao) if x), "vlrRemuneracaoBruta": bruto,
            "vlrDescontosObrigatorios": obrig, "vlrDescontoOutros": outros, "idTipoFolha": tipo,
            "orgao": "VEREADORES", "numMatricula": "0000001", "dtMesAno": "2026-10-01T00:00:00"}


FOLHA = [_linha("KLEIBER", "", "VEREADOR", 10432.0, 2572.15),
         _linha("ANA", "", "PRESIDENTE DA CAMARA ", 15000.0, 3000.0, 500.0),
         _linha("BETO", "", "ASSESSOR DE VEREADOR", 3000.0, 300.0, vinculo="Comissionado"),
         _linha("CARLA", "VICE-DIRETOR ESCOLAR", "", 2560.0, 200.0, vinculo="Comissionado"),
         _linha("KLEIBER", "", "VEREADOR", 5216.0, 0.0, tipo=1)]   # 13º: fica de fora


class HttpFalso:
    def __init__(self, respostas: dict):
        self.respostas, self.pedidos = respostas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for trecho, (st, dados) in self.respostas.items():
            if trecho in url:
                return st, json.dumps(dados).encode()
        return SEM_MES[0], json.dumps(SEM_MES[1]).encode()


def _robo(respostas):
    h = HttpFalso(respostas)
    return ts.TopSolutions("cmaresrn.transparencia.topsolutionsrn.com.br", http=h, http_rapido=h), h


EXISTE = {"existedados": (200, {"ok": True, "data": {"dtMesAno": "2019-01-01T00:00:00"}})}


def _mes(m, a):
    return f"numMes={m}&numAno={a}"


class TestTopSolutions(unittest.TestCase):
    def test_endereco_da_api(self):
        self.assertEqual(ts.api_host("pmassurn.transparencia.topsolutionsrn.com.br"),
                         "pmassurn.apitransparencia.topsolutionsrn.com.br")

    def test_coleta_so_eleitos_da_folha_mensal(self):
        robo, h = _robo(EXISTE | {_mes(11, 2026): (200, {"ok": True, "data": FOLHA}),
                                  _mes(10, 2026): (200, {"ok": True, "data": FOLHA[:1]})})
        linhas, resumo = ts.coletar(ORGAO, 2, robo, hoje=date(2026, 12, 4))
        self.assertTrue(h.pedidos[0].startswith("https://cmaresrn.apitransparencia.topsolutionsrn.com.br/existedados"))
        self.assertEqual([(x.nome, x.mandato, x.competencia) for x in linhas],
                         [("KLEIBER", "vereador", "2026-11"), ("ANA", "vereador", "2026-11"),
                          ("KLEIBER", "vereador", "2026-10")])
        ana = linhas[1]
        self.assertEqual(ana.cargo, "PRESIDENTE DA CAMARA")
        self.assertEqual((ana.bruto, ana.liquido), (15000.0, 11500.0))
        self.assertEqual(linhas[0].liquido, 7859.85)
        self.assertEqual(linhas[0].fonte,
                         "https://cmaresrn.transparencia.topsolutionsrn.com.br/servidores?data=11/2026")
        self.assertEqual(linhas[0].situacao, "Eletivo")
        self.assertNotIn("cpf", vars(linhas[0]))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")
        self.assertEqual(resumo["linhas_13"], 1)
        self.assertEqual(len(h.pedidos), 4)   # existe + dez (vazio) + nov + out: pára ao achar 2 meses

    def test_pula_meses_sem_folha_e_para_no_buraco(self):
        robo, h = _robo(EXISTE | {_mes(9, 2026): (200, {"ok": True, "data": FOLHA[:1]}),
                                  _mes(4, 2026): (200, {"ok": True, "data": FOLHA[:1]})})
        linhas, resumo = ts.coletar(ORGAO, 12, robo, hoje=date(2026, 12, 4))
        # dez, nov, out vazios; set tem; ago, jul, jun vazios: pára sem chegar a abril
        self.assertEqual([x.competencia for x in linhas], ["2026-09"])
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertFalse(any(_mes(5, 2026) in p for p in h.pedidos))

    def test_mes_so_com_13_nao_conta(self):
        so_13 = [_linha("KLEIBER", "", "VEREADOR", 5216.0, 0.0, tipo=1)]
        robo, h = _robo(EXISTE | {_mes(1, 2026): (200, {"ok": True, "data": FOLHA[:1]}),
                                  _mes(12, 2025): (200, {"ok": True, "data": so_13}),
                                  _mes(11, 2025): (200, {"ok": True, "data": FOLHA[:1]})})
        linhas, resumo = ts.coletar(ORGAO, 2, robo, hoje=date(2026, 2, 10))
        self.assertEqual([x.competencia for x in linhas], ["2026-01", "2025-11"])
        self.assertEqual((resumo["meses_publicados"], resumo["linhas_13"]), (2, 1))

    def test_nenhuma_folha_recente(self):
        robo, h = _robo(EXISTE)
        with self.assertRaises(SemConsulta):
            ts.coletar(ORGAO, 12, robo, hoje=date(2026, 12, 4))
        self.assertEqual(len(h.pedidos), 1 + ts.MAX_ATRAS + 1)

    def test_orgao_desconhecido(self):
        robo, _ = _robo({"existedados": (400, {"type": "TENANT_NOT_FOUND", "message": "x"})})
        with self.assertRaises(SemConsulta):
            ts.coletar(ORGAO, 12, robo)

    def test_sem_consulta_de_servidores(self):
        robo, _ = _robo({"existedados": (200, {"ok": True, "data": None})})
        with self.assertRaises(SemConsulta):
            ts.coletar(ORGAO, 12, robo)

    def test_portal_recusa(self):
        robo, _ = _robo({"existedados": (403, {})})
        with self.assertRaises(ConnectionError):
            ts.coletar(ORGAO, 12, robo)

    def test_consulta_vazia(self):
        robo, _ = _robo({"existedados": SEM_MES})
        with self.assertRaises(SemConsulta):
            ts.coletar(ORGAO, 12, robo)

    def test_portal_com_erro_nao_e_sem_consulta(self):
        robo, _ = _robo({"existedados": (400, {})})
        with self.assertRaises(ConnectionError):
            ts.coletar(ORGAO, 12, robo)

    def test_identificacao_sem_acento(self):
        self.assertTrue(ts.UA_ASCII.isascii())
        self.assertIn("orcamentobrasileiro.com.br", ts.UA_ASCII)

    def test_link_de_outra_empresa(self):
        with self.assertRaises(SemConsulta):
            ts.coletar(ORGAO | {"link": "https://exemplo.com.br/servidores"}, 12)

    def test_eleito(self):
        self.assertEqual(ts.eleito({"cargo": "", "funcao": "VICE PREFEITO"}), ("vice-prefeito", "VICE PREFEITO"))
        self.assertEqual(ts.eleito({"cargo": "PREFEITO", "funcao": ""}), ("prefeito", "PREFEITO"))
        self.assertIsNone(ts.eleito({"cargo": "", "funcao": "SECRETARIO EXECUTIVO DO PREFEITO"}))
        self.assertIsNone(ts.eleito({"cargo": "MOTORISTA", "funcao": "VICE DIRETOR DE ESCOLA PORTE I"}))

    def test_mesa_da_camara_com_o_nome_do_posto(self):
        mesa = {"cargo": "", "funcao": "PRIMEIRO SECRETARIO(A)", "vinculo": "Eletivo", "orgao": "VEREADORES"}
        self.assertEqual(ts.eleito(mesa, camara=True), ("vereador", "PRIMEIRO SECRETARIO(A)"))
        self.assertIsNone(ts.eleito(mesa))   # na prefeitura, não
        assessor = {"cargo": "", "funcao": "ANALISTA LEGISLATIVO", "vinculo": "Comissionado",
                    "orgao": "GAB. VEREADOR FULANO"}
        self.assertIsNone(ts.eleito(assessor, camara=True))
        seletivo = mesa | {"vinculo": "CONTRATADO (Processo Seletivo)"}
        self.assertIsNone(ts.eleito(seletivo, camara=True))
        conselho = {"cargo": "", "funcao": "CONSELHEIRO TUTELAR", "vinculo": "Eletivo", "orgao": "CONSELHO TUTELAR"}
        self.assertIsNone(ts.eleito(conselho, camara=True))


if __name__ == "__main__":
    unittest.main()
