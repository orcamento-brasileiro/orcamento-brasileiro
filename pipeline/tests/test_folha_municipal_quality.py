"""Robô da Quality Sistemas sem rede: um portal falso que responde como a API de web.qualitysistemas.com.br."""

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import quality


def _pessoa(contrato, nome, cargo, base, liquido, outros=0.0, decimo=0.0, situacao="Ativo"):
    return {"contrato": contrato, "tipoCargo": "Cargo Eletivo", "nome": nome, "cpf": "***.123.456-**",
            "cargo": cargo, "situacao": situacao, "salarioBase": base, "decimoTerceiro": decimo,
            "gratificacao": outros, "ferias": 0, "beneficio": 0, "outrosProventos": outros,
            "descontos": round(base + outros + decimo - liquido, 2), "salarioLiquido": liquido}


# (ano, mês) -> [(secretaria, departamento, pessoa)]
FOLHA = {
    (2026, 11): [("GABINETE DO PREFEITO", "GABINETE DO PREFEITO", _pessoa(1, "Ana Lima", "Prefeito", 19900, 14619.88)),
                 ("GABINETE DO PREFEITO", "GABINETE DO PREFEITO", _pessoa(2, "Bia  Souza", "Vice Prefeito", 13900, 10269.88)),
                 ("GABINETE DO PREFEITO", "GABINETE DO PREFEITO", _pessoa(3, "Caio Reis", "Chefe De Gabinete", 7400, 4813.7)),
                 ("CAMARA", "VEREADORES", _pessoa(9, "Duda Prefeito", "Vereador", 6265.63, 2613.76, outros=500)),
                 ("CAMARA", "VEREADORES", _pessoa(10, "Enzo Melo", "Presidente Da Camara", 8000, 6000)),
                 ("CAMARA", "SERVIDORES", _pessoa(11, "Gil Ramos", "Assessor De Vereador", 3000, 2500))],
    (2026, 10): [("GABINETE DO PREFEITO", "GABINETE DO PREFEITO",
                  _pessoa(1, "Ana Lima", "Prefeito", 19900, 20000.0, decimo=9950))],
}


class PortalFalso:
    """Responde como o servidor: 403 sem cookie, /index.html dá o cookie, a busca acha o termo em qualquer campo."""

    def __init__(self, anos=(2026, 2025), folha=None, cookie=False, nome_por_cpf=False):
        self.anos, self.folha, self.cookie = list(anos), FOLHA if folha is None else folha, cookie
        self.nome_por_cpf = nome_por_cpf
        self.urls = []

    def pedir(self, url):
        self.urls.append(url)
        u = urllib.parse.urlparse(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/index.html":
            self.cookie = True
            return 200, b"<html></html>"
        if not self.cookie:
            return 403, json.dumps({"message": "Sessao expirada", "code": "ACESSO_DO_PORTAL_NEGADO"}).encode()
        partes = u.path.split("/")[4:]   # /api/v1/folha-de-pagamento/<entidade>/...
        if u.path.startswith("/api/v1/entidade/") and partes[0] == "so_cargos":
            return 200, json.dumps({"modulos": [{"nome": "Cargos e Salários"}, {"nome": "Holerite On Line"},
                                                {"nome": "Licitações"}]}).encode()
        if partes[0] in ("nao_existe", "so_cargos"):
            return 404, json.dumps({"message": "Entidade nao encontrada", "code": "ENTIDADE_NAO_ENCONTRADA"}).encode()
        if len(partes) == 1:
            return 200, json.dumps({"entidade": {"link": partes[0]}, "anos": self.anos,
                                    "regras": {"nomePorCpf": self.nome_por_cpf}}).encode()
        linhas = self.folha.get((int(q["ano"]), int(q["mes"])), [])
        if partes[1:] == ["orgaos"]:
            return 200, json.dumps([{"id": 1, "descricao": "X"}] if linhas else []).encode()
        if partes[1:] == ["cargos", "busca"]:
            t = q["termo"].upper()
            achou = [(s, d, p) for s, d, p in linhas
                     if any(t in str(x).upper() for x in (s, d, p["nome"], p["cargo"]))]
            secs = {}
            for s, d, p in achou:
                secs.setdefault((s, d), []).append(p)
            return 200, json.dumps([{"secretaria": s, "departamento": d,
                                     "grupos": [{"tipoCargo": "Cargo Eletivo", "servidores": ps}]}
                                    for (s, d), ps in secs.items()]).encode()
        return 404, b"{}"


ORGAO = {"ibge": "5001508", "uf": "MS", "municipio": "Bandeirantes", "orgao": "prefeitura",
         "empresa": "outra:qualitysistemas.com.br",
         "link": "https://web.qualitysistemas.com.br/folha_de_pagamento/prefeitura_municipal_de_bandeirantes"}
HOJE = date(2026, 12, 5)


class TestQuality(unittest.TestCase):
    def coletar(self, portal, meses=12, orgao=ORGAO):
        return quality.coletar(orgao, meses, quality.Quality(portal), hoje=HOJE)

    def test_coleta_os_eleitos_dos_meses_publicados(self):
        linhas, resumo = self.coletar(PortalFalso())
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        nov = {(x.nome, x.mandato) for x in linhas if x.competencia == "2026-11"}
        # a prefeitura busca só "PREFEIT"; Duda vem pelo nome, mas o mandato sai do cargo
        self.assertEqual(nov, {("Ana Lima", "prefeito"), ("Bia Souza", "vice-prefeito"), ("Duda Prefeito", "vereador")})
        self.assertEqual(resumo["cargos"], "PREFEITO; VEREADOR; VICE PREFEITO")

    def test_camara_busca_os_termos_de_vereador(self):
        portal = PortalFalso()
        linhas, resumo = self.coletar(portal, orgao=ORGAO | {"orgao": "camara"})
        self.assertEqual({(x.nome, x.mandato) for x in linhas}, {("Duda Prefeito", "vereador"), ("Enzo Melo", "vereador")})
        self.assertEqual(len(linhas), 2)   # ninguém repetido, mesmo achado por dois termos
        self.assertFalse(any("termo=PREFEIT" in u for u in portal.urls))
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")

    def test_valores_bruto_e_liquido(self):
        linhas, _ = self.coletar(PortalFalso())
        duda = next(x for x in linhas if x.nome == "Duda Prefeito")
        self.assertEqual((duda.bruto, duda.liquido), (6765.63, 2613.76))   # salário base + outros proventos
        ana_out = next(x for x in linhas if x.nome == "Ana Lima" and x.competencia == "2026-10")
        self.assertEqual(ana_out.bruto, 29850.0)   # com o 13º
        self.assertEqual(ana_out.empresa, "quality")
        self.assertIn("prefeitura_municipal_de_bandeirantes?ano=2026&mes=10", ana_out.fonte)

    def test_nao_guarda_cpf(self):
        linhas, _ = self.coletar(PortalFalso())
        self.assertFalse(any("***" in str(v) for x in linhas for v in vars(x).values()))

    def test_ganha_cookie_quando_o_portal_nega(self):
        portal = PortalFalso(cookie=False)
        linhas, _ = self.coletar(portal)
        self.assertTrue(linhas)
        self.assertEqual(sum(u.endswith("/index.html") for u in portal.urls), 1)

    def test_limita_aos_meses_pedidos(self):
        linhas, resumo = self.coletar(PortalFalso(), meses=1)
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_pula_anos_sem_folha(self):
        portal = PortalFalso(anos=[2025], folha={(2025, 3): FOLHA[(2026, 10)]})
        linhas, resumo = self.coletar(portal)
        self.assertEqual(resumo["ultimo_mes"], "2025-03")
        self.assertFalse(any("ano=2026" in u for u in portal.urls))
        self.assertEqual(len(linhas), 1)

    def test_sem_eleitos(self):
        so_servidor = {(2026, 11): [("CAMARA", "SERVIDORES", _pessoa(5, "Hugo", "Motorista", 2000, 1800))]}
        linhas, resumo = self.coletar(PortalFalso(folha=so_servidor))
        self.assertEqual(linhas, [])
        self.assertEqual((resumo["ultimo_mes"], resumo["cargos"]), ("2026-11", ""))

    def test_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            self.coletar(PortalFalso(anos=[]))
        with self.assertRaises(SemConsulta):
            self.coletar(PortalFalso(), orgao=ORGAO | {"link": "https://web.qualitysistemas.com.br/folha_de_pagamento/nao_existe"})
        with self.assertRaises(SemConsulta):
            self.coletar(PortalFalso(), orgao=ORGAO | {"link": "https://outro.portal.gov.br/folha"})
        with self.assertRaisesRegex(SemConsulta, "sem o módulo Folha de Pagamento .tem: Cargos e Salários, Holerite"):
            self.coletar(PortalFalso(), orgao=ORGAO | {"link": "https://web.qualitysistemas.com.br/cargos_e_salarios/so_cargos"})

    def test_orgao_que_mostra_cpf_no_lugar_do_nome(self):
        sem_nome = {(2026, 11): [("CAMARA", "VEREADORES", _pessoa(7, "", "Vereador", 13202.55, 6229.26)
                                  | {"identificacao": "7 - ***.410.871-**"}),
                                 ("CAMARA", "VEREADORES", _pessoa(8, "", "Vereador", 13202.55, 7368.5))]}
        linhas, resumo = self.coletar(PortalFalso(folha=sem_nome, nome_por_cpf=True), orgao=ORGAO | {"orgao": "camara"})
        self.assertEqual([(x.nome, x.bruto) for x in linhas], [("", 13202.55), ("", 13202.55)])   # dois contratos
        self.assertIn("sem nome", resumo["consulta"])
        self.assertFalse(any("***" in str(v) for x in linhas for v in vars(x).values()))

    def test_entidade_do_link(self):
        self.assertEqual(quality.entidade_do_link(
            "https://web.qualitysistemas.com.br/portal/transparencia_publica/camara_municipal_de_aparecida_do_taboado"),
            "camara_municipal_de_aparecida_do_taboado")
        self.assertEqual(quality.entidade_do_link(
            "https://web.qualitysistemas.com.br/cargos_e_salarios/municipio_de_ladario"), "municipio_de_ladario")


if __name__ == "__main__":
    unittest.main()
