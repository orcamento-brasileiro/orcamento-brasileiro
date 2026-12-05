"""Robô da Rede Municipal (folha_municipal/robos/redemunicipal.py), sem rede: respostas falsas do portal MG Cidades.

    uv run -q python -m unittest tests.test_folha_municipal_redemunicipal
"""

from __future__ import annotations

import json
import re
import unittest
from datetime import date
from urllib.parse import parse_qs, urlparse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import redemunicipal as rm


class HttpFalso:
    """Faz o papel de comum.Http: cada rota é (regex da URL, função(url) -> (status, obj))."""

    def __init__(self, rotas):
        self.rotas, self.pedidos = rotas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for rx, resp in self.rotas:
            if re.search(rx, url):
                st, dados = resp(url)
                return st, json.dumps(dados).encode()
        return 404, b"Not Found"


def orgao(tipo, link):
    return {"uf": "MG", "municipio": "Martinho Campos", "orgao": tipo, "ibge": "3140506",
            "empresa": "outra:redemunicipal.com.br", "link": link}


def linha(mat, nome, cargo, vinculo, valor, chave, tipo="Pagamento"):
    return {"matriculanome": f"{mat} - {nome}", "vinculo": vinculo, "funcaocargo": cargo, "tipo": tipo, "grau": "",
            "nivel": "", "proventototal": valor, "chave": chave, "cdcae": 303}


CAD = {"ocultarContasPublicas": False, "nome": "Prefeitura Municipal de Martinho Campos", "sigla": "PMRC",
       "cnpj": "18315234000193", "id": 314050601,
       "clientIds": [{"additionalInformation": '{"iddom": 41, "idorg": 314050601}'}]}


def folha_prefeitura(ano, mes):
    if (ano, mes) > (2026, 11):
        return []   # ainda não publicado
    c = f"{ano}{mes:02d}"
    out = [linha("006158", "WILSON PREFEITO", "PREFEITO", "Agente Político", 16437.28, f"1507;1;{c};1"),
           linha("006159", "VICE DA SILVA", "VICE-PREFEITO", "Agente Político", 8218.64, f"1508;1;{c};1"),
           linha("006136", "JOANA SECRETARIA", "SEC MUN DE EDUCACAO", "Agente Político", 4992.44, f"3047;1;{c};1"),
           linha("006499", "ABADIA PROFESSORA", "PROFESSOR EDUC.BASICA I", "Contratos Administrativos", 3674.24,
                 f"3656;1;{c};1")]
    if mes == 11:  # o 13º do prefeito sai em novembro e não pode virar uma segunda linha
        out.append(linha("006158", "WILSON PREFEITO", "PREFEITO", "Agente Político", 16437.28, f"1507;9;{c};1",
                         tipo="Décimo Terceiro"))
    return out


def detalhe(url):
    chave = parse_qs(urlparse(url).query)["chave"][0]
    if chave.startswith("1507;"):
        return 200, [{"rubrica": "0169.004 - Subsidio Prefeito", "vlrprovento": 16437.28, "vlrdesconto": 0.0},
                     {"rubrica": "0402.001 - IPSEMG", "vlrprovento": 0.0, "vlrdesconto": 1198.47},
                     {"rubrica": "0404.001 - Imposto De Renda", "vlrprovento": 0.0, "vlrdesconto": 3281.94}]
    return 500, {"erro": "falhou"}


def rotas(folha=folha_prefeitura, cad=CAD):
    def da_folha(url):
        q = parse_qs(urlparse(url).query)
        assert q["cnpj"] == [cad["cnpj"]] and q["organizacao"] == [str(cad["id"])]
        return 200, folha(int(q["ano"][0]), int(q["mes"][0]))
    return [(r"servercad/pub/organizacao/\d+$", lambda u: (200, cad)),
            (r"/pub/41/portal-transparencia/folha/detalhe\?", detalhe),
            (r"/pub/41/portal-transparencia/folha\?", da_folha)]


LINK = ("https://mgcidades.redemunicipal.com.br/41/314050601/dados/acesso-informacao/remuneracao-mensal-servidores"
        "?ano=2026&page=0&mes=5")


class TestRedeMunicipal(unittest.TestCase):
    def cliente(self, rts):
        http = HttpFalso(rts)
        return rm.RedeMunicipal(http), http

    def test_prefeitura(self):
        c, http = self.cliente(rotas())
        linhas, resumo = rm.coletar(orgao("prefeitura", LINK), 3, c, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertEqual(resumo["consulta"], "41/314050601")
        # 3 meses × prefeito e vice; o 13º e o secretário (agente político, mas não eleito) ficam de fora
        self.assertEqual(len(linhas), 6)
        self.assertEqual({x.competencia for x in linhas}, {"2026-11", "2026-10", "2026-09"})
        p = next(x for x in linhas if x.mandato == "prefeito" and x.competencia == "2026-11")
        self.assertEqual(p.nome, "WILSON PREFEITO")
        self.assertEqual(p.bruto, 16437.28)
        self.assertEqual(p.liquido, 11956.87)
        self.assertEqual(p.situacao, "Agente Político")
        self.assertIn("/41/314050601/dados/acesso-informacao/remuneracao-mensal-servidores?ano=2026&mes=11", p.fonte)
        v = next(x for x in linhas if x.mandato == "vice-prefeito")
        self.assertIsNone(v.liquido)   # detalhe falhou: fica só o bruto
        self.assertEqual(v.bruto, 8218.64)
        # dezembro foi pedido (vazio), depois novembro, outubro e setembro, e parou
        meses = [parse_qs(urlparse(u).query)["mes"][0] for u in http.pedidos if "folha?" in u]
        self.assertEqual(meses, ["12", "11", "10", "9"])

    def test_camara_mesa(self):
        cad = CAD | {"nome": "Câmara Municipal de Abaeté", "cnpj": "20922217000166", "id": 310020302}

        def folha(ano, mes):
            c = f"{ano}{mes:02d}"
            return [linha("1", "ANA PRESIDENTE", "PRESIDENTE", "Agente Político", 5000.0, f"1;1;{c};1"),
                    linha("2", "BIA VICE", "Vice-Presidente", "Agente Político", 4000.0, f"2;1;{c};1"),
                    linha("3", "CAIO SECRETARIO", "1º SECRETÁRIO", "Agente Político", 4000.0, f"3;1;{c};1"),
                    linha("4", "DUDA VEREADORA", "VEREADOR", "Agente Político", 4000.0, f"4;1;{c};1"),
                    linha("5", "EDU ASSESSOR", "ASSESSOR DE VEREADOR", "Comissionado", 3000.0, f"5;1;{c};1"),
                    linha("6", "FABI SERVIDORA", "SECRETARIA", "Estatutário", 2500.0, f"6;1;{c};1")]
        c, _ = self.cliente(rotas(folha, cad))
        link = "https://mgcidades.redemunicipal.com.br/41/310020302/home"
        linhas, resumo = rm.coletar(orgao("camara", link), 1, c, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-12")
        self.assertEqual(sorted(x.nome for x in linhas),
                         ["ANA PRESIDENTE", "BIA VICE", "CAIO SECRETARIO", "DUDA VEREADORA"])
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))

    def test_mesa_so_na_camara(self):
        self.assertIsNone(rm.mandato_rm("PRESIDENTE", "Agente Político", "prefeitura"))
        self.assertIsNone(rm.mandato_rm("SEC MUN DE SAUDE", "Agente Político", "camara"))
        self.assertIsNone(rm.mandato_rm("PRESIDENTE", "Comissionado", "camara"))
        self.assertEqual(rm.mandato_rm("VEREADOR", "", "camara"), "vereador")

    def test_sem_folha(self):
        c, _ = self.cliente(rotas(lambda a, m: []))
        with self.assertRaises(SemConsulta):
            rm.coletar(orgao("prefeitura", LINK), 3, c, hoje=date(2026, 12, 5))

    def test_dados_escondidos(self):
        c, _ = self.cliente(rotas(cad=CAD | {"ocultarContasPublicas": True}))
        with self.assertRaises(SemConsulta):
            rm.coletar(orgao("prefeitura", LINK), 3, c, hoje=date(2026, 12, 5))

    def test_link_ruim(self):
        with self.assertRaises(SemConsulta):
            rm.ler_link("https://www.prefeitura.mg.gov.br/")
        self.assertEqual(rm.ler_link("https://mgcidades.redemunicipal.com.br/22/315530601"), (22, 315530601))

    def test_duas_matriculas_no_mes(self):
        def folha(ano, mes):
            c = f"{ano}{mes:02d}"
            return [linha("1507", "WILSON PREFEITO", "Prefeito Interino", "Agente Político", 19592.25, f"1507;1;{c};1"),
                    linha("0042", "Wilson Prefeito", "Prefeito Interino", "Agente Político", 348.59, f"42;1;{c};1")]
        c, _ = self.cliente(rotas(folha))
        linhas, _ = rm.coletar(orgao("prefeitura", LINK), 1, c, hoje=date(2026, 12, 5))
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0].bruto, 19940.84)
        self.assertIsNone(linhas[0].liquido)   # um dos detalhes falhou: sem líquido somado pela metade
        self.assertEqual(linhas[0].situacao, "Agente Político; soma de 2 matrículas")

    def test_nome(self):
        self.assertEqual(rm.nome_sem_matricula("006158 - WILSON CORREA"), "WILSON CORREA")
        self.assertEqual(rm.nome_sem_matricula("WILSON - CORREA"), "WILSON - CORREA")


if __name__ == "__main__":
    unittest.main()
