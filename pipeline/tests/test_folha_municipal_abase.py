"""Testes do robô da Abase, sem rede: o link, a escolha da entidade e os dois sistemas de folha com respostas falsas.

    uv run -q python -m unittest tests.test_folha_municipal_abase
"""

from __future__ import annotations

import datetime
import json
import unittest
import unittest.mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import abase

ENTIDADES = [{"cod_Entidade": 0, "prefeitura": "PREFEITURA MUNICIPAL DE EXEMPLO"},
             {"cod_Entidade": 1, "prefeitura": "REGIME PROPRIO DE PREVIDENCIA SOCIAL-EXEMPLO/RS"},
             {"cod_Entidade": 2, "prefeitura": "CAMARA MUNICIPAL DE VEREADORES - EXEMPLO"}]


class DataFixa(datetime.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


class Janeiro(datetime.date):
    @classmethod
    def today(cls):
        return cls(2027, 1, 10)


class AbaseFalsa:
    """Responde como a API da Abase. `rotas` = {caminho: função(params, form) -> dict}."""

    def __init__(self, rotas):
        self.rotas, self.pedidos = rotas, []

    def get(self, caminho, params):
        return self.post(caminho, params, None)

    def post(self, caminho, params, form=None):
        self.pedidos.append((caminho, params, form))
        if caminho not in self.rotas:
            raise ConnectionError(f"404 {caminho}")
        return self.rotas[caminho](params, form)


def _usuario(linhas_por_cargo, anos="2026,2025"):
    def lista(params, form):
        assert form["tipo_folha"] == "3" and form["entidade"] == "2" and form["ano"] == anos, form
        todas = [r for r in linhas_por_cargo.get(form["cargo"], []) if str(r["ano"]) in anos.split(",")]
        ini, n = int(form["start"]), int(form["length"])
        return {"status": "success", "recordsFiltered": len(todas), "data": todas[ini:ini + n]}

    return {
        "Usuario/Cargos_salarios/listaAnosFolha": lambda p, f: {"status": "success", "data": [2027, 2026, 2025, 2024]},
        "Usuario/Cargos_salarios/ListaEntidades": lambda p, f: {"status": "success", "data": ENTIDADES},
        "Usuario/Cargos_salarios/listaCargos": lambda p, f: {"status": "success", "data": [
            "VEREADOR                     ", "ASSESSOR DE BANCADA ", "SUB-PREFEITO", "DIRETOR DA CAMARA DE VEREADORES"]},
        "Usuario/Cargos_salarios/ListaFolhaPagamento": lista,
        "Usuario/Cargos_salarios/BuscaPorId": lambda p, f: {"status": "success", "data": {"liquido": 4000 + p["id"]}},
    }


def _ver(codigo, nome, ano, mes, salario, cpf="***.***.***-20"):
    return {"codigo": codigo, "nome": nome + "      ", "cpf": cpf, "ano": ano, "mes": mes,
            "cargo": "VEREADOR                ", "salario": salario, "situacao": "Ativo"}


ORGAO = {"uf": "RS", "municipio": "Exemplo", "orgao": "camara", "ibge": "4300000", "empresa": "abase",
         "link": "https://transparencia.abase.com.br/folha-de-pagamento/gvlA%C3%87maD8!M=?entidade=2"}


class Link(unittest.TestCase):
    def test_ler_link(self):
        self.assertEqual(abase.ler_link(ORGAO["link"]), ("usuario", "gvlAÇmaD8!M=", "2"))
        self.assertEqual(abase.ler_link("https://transparencia.abase.com.br/folha-de-pagamento-contratos/"
                                        "WkaZ9hL8hQw=?ano=2026&mes=4&entidade=0&tipoFolhaFiltro=5"),
                         ("gespam", "WkaZ9hL8hQw=", "0"))
        self.assertEqual(abase.ler_link("https://transparencia.abase.com.br/home/Bv9IQ9%C3%87XVN4="),
                         ("", "Bv9IQ9ÇXVN4=", None))
        self.assertEqual(abase.ler_link("https://transparencia.abase.com.br/folha-de-pagamento/x=?entidade=null")[2],
                         None)
        with self.assertRaises(SemConsulta):
            abase.ler_link("https://transparencia.abase.com.br/")

    def test_entidade(self):
        self.assertEqual(abase.escolher_entidade(ENTIDADES, "camara", None)[0], "2")
        self.assertEqual(abase.escolher_entidade(ENTIDADES, "prefeitura", "2")[0], "0")  # o link errado não manda
        self.assertEqual(abase.escolher_entidade(ENTIDADES, "prefeitura", None)[0], "0")
        so_camara = [{"cod_Entidade": 0, "prefeitura": "Câmara de Vereadores de Três de Maio"}]
        self.assertEqual(abase.escolher_entidade(so_camara, "camara", "0")[0], "0")
        with self.assertRaises(SemConsulta):
            abase.escolher_entidade(so_camara, "prefeitura", "0")


class SistemaUsuario(unittest.TestCase):
    def test_coleta(self):
        # 230 linhas, 10 vereadores por mês de jan/2025 a nov/2026: a lista vem em duas páginas de 200
        linhas = [_ver(1000 + i, f"PESSOA {i % 10}", 2025 + (i // 10) // 12, (i // 10) % 12 + 1, 5804.65)
                  for i in range(230)]
        linhas.append(_ver(9998, "SUPLENTE", 2026, 12, 0))      # dezembro ainda aberto: só zeros, fica de fora
        a = AbaseFalsa(_usuario({"VEREADOR": linhas}))
        with unittest.mock.patch.object(abase, "date", DataFixa):
            out, resumo = abase.coletar(ORGAO, 12, a)
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertIn("entidade 2", resumo["consulta"])
        self.assertEqual(len(out), 120)
        l0 = out[0]
        self.assertEqual((l0.competencia, l0.mandato, l0.nome, l0.cargo, l0.bruto), ("2025-12", "vereador",
                                                                                   "PESSOA 0", "VEREADOR", 5804.65))
        self.assertEqual(l0.liquido, 4000 + l0_codigo(linhas, l0))
        self.assertTrue(l0.fonte.startswith("https://transparencia.abase.com.br/folha-de-pagamento/gvlA"))
        self.assertNotIn("cpf", json.dumps([o.__dict__ for o in out]).lower())
        # pediu só o cargo de vereador (não o sub-prefeito nem o diretor da Câmara)
        pedidos = {f["cargo"] for c, p, f in a.pedidos if c.endswith("ListaFolhaPagamento")}
        self.assertEqual(pedidos, {"VEREADOR"})

    def test_em_janeiro_ainda_sao_doze_meses(self):
        # 2027 já está na lista de anos, sem folha, e dezembro não saiu: o 12º mês é o de dez/2025
        linhas = [_ver(1000 + i, "PESSOA", 2025 + i // 12, i % 12 + 1, 5804.65) for i in range(23)]
        a = AbaseFalsa(_usuario({"VEREADOR": linhas}, anos="2027,2026,2025"))
        with unittest.mock.patch.object(abase, "date", Janeiro):
            out, resumo = abase.coletar(ORGAO, 12, a, com_liquido=False)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 12))
        self.assertEqual(min(l.competencia for l in out), "2025-12")


def l0_codigo(linhas, l):
    ano, mes = map(int, l.competencia.split("-"))
    return next(r["codigo"] for r in linhas if r["ano"] == ano and r["mes"] == mes and r["nome"].strip() == l.nome)


def _gespam():
    def cargos(params, form):
        tabela = {"PREFEIT": [{"car_descricao": "MOTORISTA DO PREFEITO", "car_id": 51},
                              {"car_descricao": "PREFEITO", "car_id": 55},
                              {"car_descricao": "VICE-PREFEITO", "car_id": 61}],
                  "VEREAD": [{"car_descricao": "VEREADOR", "car_id": 140}]}
        return {"status": "success", "data": tabela.get(form["busca"], []) if form["start"] == 0 else []}

    def lista(params, form):
        f = json.loads(form["jsonData"])
        assert f["rec_execucao"] == "5" and f["entidade"] == "0" and f["mes"] is None, f
        if f["car_id"] == "55" and f["ano"] == "2026":
            dados = [{"cont_id": 1096, "nome": "JOAO", "situacao": 1, "car_descricao": "PREFEITO",
                      "rec_periodo": 202600 + m, "cal_valor": 16360.15} for m in (9, 10, 11)]
        elif f["car_id"] == "61" and f["ano"] == "2026":
            dados = [{"cont_id": 2000, "nome": "CLARICE", "situacao": 2, "car_descricao": "VICE-PREFEITO",
                      "rec_periodo": 202611, "cal_valor": 11452.1}]
        else:
            dados = []
        return {"status": "success", "recordsFiltered": len(dados), "data": dados}

    def detalhe(params, form):
        f = json.loads(params["jsonData"])
        return {"status": True, "data": {"liquido": 11045.92 if f["cont_id"] == 1096 else 9000.0}}

    return {
        "Administrador/Parametros/TotalizarFolhaPorAgrupadores": lambda p, f: {"status": "success", "data": False},
        "Usuario/Transparencia/BuscaAnos": lambda p, f: {"status": "success",
                                                         "data": [{"exercicio": 2026}, {"exercicio": 2025}]},
        "Usuario/Transparencia/BuscaEntidades": lambda p, f: {"status": "success", "data": ENTIDADES},
        "Usuario/ContratosFolhaPagamento/ListaCargosScroll": cargos,
        "Usuario/ContratosFolhaPagamento/ListaValoresContratoFuncionario": lista,
        "Usuario/ContratosFolhaPagamento/BuscaInformacoesPorContratoPeriodo": detalhe,
    }


class SistemaGespam(unittest.TestCase):
    def test_coleta(self):
        o = ORGAO | {"orgao": "prefeitura", "link": "https://transparencia.abase.com.br/folha-de-pagamento-contratos/"
                                                    "WkaZ9hL8hQw=?ano=2026&mes=4&entidade=0&tipoFolhaFiltro=5"}
        out, resumo = abase.coletar(o, 2, AbaseFalsa(_gespam()))
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual([(l.competencia, l.mandato, l.bruto, l.liquido, l.situacao) for l in out], [
            ("2026-10", "prefeito", 16360.15, 11045.92, "Ativo"),
            ("2026-11", "vice-prefeito", 11452.1, 9000.0, "Afastado"),
            ("2026-11", "prefeito", 16360.15, 11045.92, "Ativo")])

    def test_em_janeiro_as_entidades_sao_as_do_ultimo_ano_com_entidades(self):
        # em janeiro 2027 pode não estar na lista de anos, ou estar e ainda não ter entidade nenhuma
        def entidades(p, f):
            return {"status": "success", "data": ENTIDADES if p["ano"] == 2026 else []}

        o = ORGAO | {"orgao": "prefeitura", "link": "https://transparencia.abase.com.br/folha-de-pagamento-contratos/"
                                                    "WkaZ9hL8hQw=?entidade=0"}
        for anos in ([2026, 2025], [2027, 2026, 2025]):
            rotas = _gespam() | {
                "Usuario/Transparencia/BuscaEntidades": entidades,
                "Usuario/Transparencia/BuscaAnos": lambda p, f, anos=anos: {
                    "status": "success", "data": [{"exercicio": x} for x in anos]}}
            with self.subTest(anos=anos), unittest.mock.patch.object(abase, "date", Janeiro):
                _, resumo = abase.coletar(o, 2, AbaseFalsa(rotas), com_liquido=False)
                self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))

    def test_cai_no_outro_sistema(self):
        # o link é da página inicial; o sistema "folha-de-pagamento" não responde, o Gespam sim
        o = ORGAO | {"orgao": "prefeitura", "link": "https://transparencia.abase.com.br/home/Bv9IQ9%C3%87XVN4="}
        out, _ = abase.coletar(o, 1, AbaseFalsa(_gespam()), com_liquido=False)
        self.assertEqual({l.nome for l in out}, {"JOAO", "CLARICE"})
        self.assertTrue(all(l.liquido is None for l in out))

    def test_sistema_velho_perde(self):
        # o link é do sistema "folha-de-pagamento", mas lá o último mês é de 2025; o Gespam tem 2026 e ganha
        velho = [{"codigo": 7, "nome": "ANTIGO", "ano": 2025, "mes": 5, "cargo": "PREFEITO", "salario": 15000.0,
                  "situacao": "Ativo"}]
        rotas = _usuario({}) | _gespam() | {
            "Usuario/Cargos_salarios/listaCargos": lambda p, f: {"status": "success", "data": ["PREFEITO"]},
            "Usuario/Cargos_salarios/ListaFolhaPagamento": lambda p, f: {"status": "success", "recordsFiltered": 1,
                                                                         "data": velho if f["start"] == "0" else []}}
        o = ORGAO | {"orgao": "prefeitura", "link": "https://transparencia.abase.com.br/folha-de-pagamento/x=?entidade=0"}
        with unittest.mock.patch.object(abase, "date", DataFixa):
            out, resumo = abase.coletar(o, 12, AbaseFalsa(rotas), com_liquido=False)
        self.assertIn("folha-de-pagamento-contratos", resumo["consulta"])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertNotIn("ANTIGO", {l.nome for l in out})

    def test_sem_cargos(self):
        rotas = _gespam() | {"Usuario/ContratosFolhaPagamento/ListaCargosScroll":
                             lambda p, f: {"status": "success", "data": []}}
        with self.assertRaises(SemConsulta):
            abase.coletar(ORGAO, 12, AbaseFalsa(rotas))

    def test_rede_caida_e_erro(self):
        # sem rede não é "sem-consulta": a exceção sobe e o órgão fica como erro, para tentar de novo
        def caiu(p, f):
            raise abase.ForaDoAr("Abase: nodename nor servname provided")
        rotas = _gespam() | {"Usuario/Transparencia/BuscaAnos": caiu}
        o = ORGAO | {"link": "https://transparencia.abase.com.br/folha-de-pagamento-contratos/x=?entidade=0"}
        with self.assertRaises(abase.ForaDoAr):
            abase.coletar(o, 12, AbaseFalsa(rotas))


if __name__ == "__main__":
    unittest.main()
