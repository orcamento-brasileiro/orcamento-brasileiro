"""Testes do robô da Publicsoft (folha_municipal/robos/publicsoft.py), sem rede: um portal falso que responde como a
API do portal da transparência (`/api/v1`) e a da folha (`portaldoservidor-api`).

    uv run -q python -m unittest tests.test_folha_municipal_publicsoft
"""

from __future__ import annotations

import base64
import json
import unittest
import urllib.parse
from dataclasses import asdict
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import publicsoft as ps

HASH_CAMARA = "a" * 40
HASH_PREF = "b" * 40
HASH_OUTRA = "c" * 40
DB = "MTE5ODYwNTYwMDAxODM"


def _ok(dados) -> tuple[int, bytes]:
    return 200, json.dumps({"status": "success", "message": "", "data": dados}).encode()


def _pessoa(nome, cargo, tipo, vant, desc, mes, ano, demissao=""):
    return {"cod": "1", "exercicio": str(ano), "mes": str(mes), "nome": nome, "cpf": "***.123.456-**", "cargo": cargo,
            "tipoCargo": tipo, "dtAdmissao": "01/01/2025", "dtDemissao": demissao, "salarioBase": vant,
            "totalVantagens": vant, "totalDescontos": desc, "matricula": "1"}


def folha_camara(mes, ano):
    return [_pessoa("ANA VEREADORA", "VEREADOR(A)", "2-Eletivo", "6950.000000", "1950.000000", mes, ano),
            _pessoa("BRUNO PRESIDENTE", "PRESIDENTE", "2-Eletivo", "10425.000000", "3425.000000", mes, ano),
            _pessoa("CARLA ASSESSORA", "ASSESSOR PARLAMENTAR", "1-Comissionado", "2100.000000", "166.23", mes, ano),
            _pessoa("DIEGO PENSAO", "PENSAO ALIMENTICIA", "14-Pensão Judicial", "500", "0", mes, ano)]


def folha_prefeitura(mes, ano):
    return [_pessoa("EVA PREFEITA", "PREFEITO(A)", "2-Eletivo", "24000.000000", "11000.000000", mes, ano),
            _pessoa("FABIO VICE", "VICE-PREFEITO (A)", "2-Eletivo", "9000", "4000", mes, ano, demissao="10/11/2026"),
            _pessoa("GIL CHEFE", "CHEFE DE GABINETE DO PREFEITO (A)", "13-Função de Confiança", "5000", "1000", mes, ano)]


class PortalFalso:
    """Faz o papel do `comum.Http`: guarda os pedidos e responde pelo endereço."""

    def __init__(self, meses_com_dados=((2026, 11), (2026, 10), (2026, 9)), ugs=None, infos=None, configs=None,
                 paginas=None, folhas=None, legados=None):
        self.pedidos = []
        self.meses = set(meses_com_dados)
        self.ugs = ugs if ugs is not None else []
        self.infos = infos if infos is not None else {
            HASH_CAMARA: {"razaoSocial": "Câmara Municipal de Juru", "cidade": "Juru", "uf": "PB"},
            HASH_PREF: {"razaoSocial": "Prefeitura Municipal de Juru", "cidade": "Juru", "uf": "PB"}}
        api = {"modo": "api", "db": DB, "id_instituicao": 2, "links_externos": None, "instituicoes": []}
        self.configs = configs if configs is not None else {HASH_CAMARA: api, HASH_PREF: api | {"id_instituicao": 1}}
        self.paginas = paginas or {}
        self.folhas = folhas or {2: folha_camara, 1: folha_prefeitura}
        self.legados = legados if legados is not None else {"NoW8": HASH_CAMARA, "MYpd": HASH_PREF}

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        if u.netloc == "portaldoservidor-api.publicsoft.com.br":
            inst, mes, ano = (int(x) for x in q["params"][0].split(","))
            linhas = self.folhas[inst](mes, ano) if q["db"][0] == DB and (ano, mes) in self.meses else []
            return 200, json.dumps({"result": linhas, "config": "N", "erro": "", "message": ""}).encode()
        if u.netloc == "portaldatransparencia.publicsoft.com.br":
            partes = urllib.parse.unquote(u.path).split("/")
            if u.path.startswith("/api/v1/portal/legado/"):
                h = self.legados.get(partes[5])
                return _ok({"hash_id": h}) if h else (404, b'{"status":"error"}')
            if u.path.startswith("/api/v1/portal/info/"):
                return _ok(self.infos.get(partes[5], {"razaoSocial": "", "cidade": "", "uf": ""}))
            if u.path == "/api/v1/catalogo/ugs":
                return _ok(self.ugs)
            if u.path.startswith("/api/v1/catalogo/ugs/"):
                return _ok(self.configs.get(partes[5]))
        if url in self.paginas:
            return 200, self.paginas[url].encode()
        return 404, b""


def orgao(**k):
    base = {"uf": "PB", "municipio": "Juru", "orgao": "camara", "ibge": "2508000", "empresa": "outra:publicsoft.com.br",
            "link": "https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/NoW8/folha-pagamento",
            "site": "https://camarajuru.pb.gov.br/"}
    return base | k


HOJE = date(2026, 12, 5)


class TestColetar(unittest.TestCase):
    def setUp(self):
        ps._ugs = None   # o catálogo fica guardado no módulo

    def test_camara_pelo_codigo_antigo(self):
        portal = PortalFalso()
        linhas, resumo = ps.coletar(orgao(), 2, ps.Publicsoft(portal), HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR(A)")
        self.assertIn("legado NoW8", resumo["consulta"])
        self.assertEqual(len(linhas), 4)   # 2 eleitos x 2 meses; assessor e pensão ficam de fora
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})   # o presidente eletivo é vereador
        ana = next(x for x in linhas if x.nome == "ANA VEREADORA" and x.competencia == "2026-11")
        self.assertEqual((ana.bruto, ana.liquido), (6950.0, 5000.0))
        self.assertEqual(ana.empresa, "publicsoft")
        self.assertEqual(ana.fonte, f"https://portaldatransparencia.publicsoft.com.br/embed/{HASH_CAMARA}/servidores")
        self.assertNotIn("cpf", json.dumps([asdict(x) for x in linhas]).lower())
        self.assertNotIn("***", json.dumps([asdict(x) for x in linhas]))
        # Dezembro não tem folha: o robô voltou um mês e não pediu o catálogo.
        self.assertTrue(any("params=2%2C12%2C2026" in p for p in portal.pedidos))
        self.assertFalse(any(p.endswith("/catalogo/ugs") for p in portal.pedidos))

    def test_prefeitura_pelo_endereco_folha_php(self):
        link = ("https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/views/FolhaPagamento/"
                f"folha.php?db={DB}%2C&idinst=1")
        linhas, resumo = ps.coletar(orgao(orgao="prefeitura", link=link), 1, ps.Publicsoft(PortalFalso()), HOJE)
        self.assertEqual(resumo["consulta"], f"db {DB}|1")
        por_nome = {x.nome: x for x in linhas}
        self.assertEqual(set(por_nome), {"EVA PREFEITA", "FABIO VICE"})
        self.assertEqual(por_nome["EVA PREFEITA"].mandato, "prefeito")
        self.assertEqual(por_nome["FABIO VICE"].mandato, "vice-prefeito")
        self.assertEqual(por_nome["FABIO VICE"].situacao, "desligado em 10/11/2026")

    def test_site_do_orgao_leva_ao_portal(self):
        site = "https://pref.juru.pb.gov.br/transparencia"
        html = ('<a href="https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/MYpd/'
                'despesas">Despesas</a><a href="https://portaldatransparencia.publicsoft.com.br/sistemas/'
                'ContabilidadePublica/MYpd/folha-pagamento">Folha</a>')
        portal = PortalFalso(paginas={site: html})
        linhas, resumo = ps.coletar(orgao(orgao="prefeitura", link=site), 1, ps.Publicsoft(portal), HOJE)
        self.assertIn(HASH_PREF, resumo["consulta"])
        self.assertTrue(any("/portal/legado/MYpd/folha-pagamento" in p for p in portal.pedidos))
        self.assertEqual(len(linhas), 2)

    def test_link_em_base64_no_parametro_acao(self):
        destino = "https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/MYpd/folha-pagamento"
        link = "https://juru.pb.gov.br/portal?acao=" + base64.b64encode(destino.encode()).decode() + "&m=1"
        _, resumo = ps.coletar(orgao(orgao="prefeitura", link=link), 1, ps.Publicsoft(PortalFalso()), HOJE)
        self.assertIn("legado MYpd", resumo["consulta"])

    def test_catalogo_pelo_nome_confere_cidade_e_uf(self):
        ugs = [{"id": 1, "nome": "Prefeitura Municipal de Juru", "hash_id": HASH_OUTRA},   # outra UF
               {"id": 2, "nome": "Câmara Municipal de Juru", "hash_id": "b6589fc6ab0dc82cf12099d1c2d40ab994e8410c"},
               {"id": 2, "nome": "Câmara Municipal de Juru", "hash_id": HASH_CAMARA},
               {"id": 1, "nome": "Prefeitura Municipal de Juru", "hash_id": HASH_PREF}]
        infos = {HASH_OUTRA: {"razaoSocial": "Prefeitura Municipal de Juru", "cidade": "Juru", "uf": "PE"},
                 HASH_PREF: {"razaoSocial": "Prefeitura Municipal de Juru", "cidade": "Juru", "uf": "PB"},
                 HASH_CAMARA: {"razaoSocial": "Câmara Municipal de Juru", "cidade": "Juru", "uf": "PB"}}
        link = "https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/Mt/o/folha-pagamento"
        portal = PortalFalso(ugs=ugs, infos=infos)
        _, resumo = ps.coletar(orgao(orgao="prefeitura", link=link), 1, ps.Publicsoft(portal), HOJE)
        self.assertEqual(resumo["consulta"], f"catalogo {HASH_PREF}")
        self.assertFalse(any(f"/catalogo/ugs/{HASH_OUTRA}" in p for p in portal.pedidos))   # PE: nem abriu

    def test_cadastro_vazio_conferido_pelo_cnpj_do_link(self):
        # O link do Portal do Servidor traz um JWT com o CNPJ; o db é o CNPJ em base64 ("11986056000183").
        carga = base64.urlsafe_b64encode(json.dumps({"cnpjInstituicao": "11986056000183",
                                                     "nomeInstituicao": "Câmara Municipal de Juru"}).encode())
        link = f"https://portaldoservidor.publicsoft.com.br/login?content=eyJhbGciOiJIUzI1NiJ9.{carga.decode()}.assin"
        ugs = [{"id": 2, "nome": "Câmara Municipal de Juru", "hash_id": HASH_CAMARA}]
        api = {"modo": "api", "db": DB, "id_instituicao": 2, "instituicoes": [
            {"nome": "Outro nome qualquer", "modo": "api", "db": DB, "id_instituicao": 2}]}
        portal = PortalFalso(ugs=ugs, infos={}, configs={HASH_CAMARA: api})
        linhas, resumo = ps.coletar(orgao(link=link), 1, ps.Publicsoft(portal), HOJE)
        self.assertEqual(resumo["consulta"], f"catalogo {HASH_CAMARA}")
        self.assertEqual(len(linhas), 2)

    def test_cadastro_vazio_conferido_pelo_nome_fica_por_ultimo(self):
        ugs = [{"id": 2, "nome": "Câmara Municipal de Juru", "hash_id": HASH_OUTRA},
               {"id": 2, "nome": "Câmara Municipal de Juru", "hash_id": HASH_CAMARA}]
        com_nome = {"modo": "api", "db": "OUTRO", "id_instituicao": 2,
                    "instituicoes": [{"nome": "Câmara Municipal de Juru", "modo": "api", "db": "OUTRO"}]}
        infos = {HASH_CAMARA: {"razaoSocial": "Câmara Municipal de Juru", "cidade": "Juru", "uf": "PB"}}
        portal = PortalFalso(ugs=ugs, infos=infos, configs={HASH_OUTRA: com_nome, HASH_CAMARA: PortalFalso().configs[
            HASH_CAMARA]})
        _, resumo = ps.coletar(orgao(link="https://camarajuru.pb.gov.br/"), 1, ps.Publicsoft(portal), HOJE)
        self.assertEqual(resumo["consulta"], f"catalogo {HASH_CAMARA}")   # a conferida pelo cadastro vem antes
        portal = PortalFalso(ugs=ugs[:1], infos={}, configs={HASH_OUTRA: com_nome | {"db": DB}})
        _, resumo = ps.coletar(orgao(link="https://camarajuru.pb.gov.br/"), 1, ps.Publicsoft(portal), HOJE)
        self.assertIn("conferido pelo nome", resumo["consulta"])

    def test_folha_nao_integrada_e_sem_consulta(self):
        nao = {"modo": "nao_integrado", "db": None, "id_instituicao": None, "instituicoes": []}
        portal = PortalFalso(configs={HASH_CAMARA: nao})
        with self.assertRaisesRegex(SemConsulta, "modo nao_integrado"):
            ps.coletar(orgao(), 12, ps.Publicsoft(portal), HOJE)

    def test_sem_mes_publicado(self):
        portal = PortalFalso(meses_com_dados=[(2023, 1)])
        with self.assertRaisesRegex(SemConsulta, "nenhum mês publicado"):
            ps.coletar(orgao(), 12, ps.Publicsoft(portal), HOJE)
        self.assertEqual(sum("portaldoservidor-api" in p for p in portal.pedidos), ps.VOLTA)

    def test_resposta_de_outro_mes_e_descartada(self):
        portal = PortalFalso(folhas={2: lambda mes, ano: folha_camara(10, 2025)})
        with self.assertRaises(SemConsulta):
            ps.coletar(orgao(), 12, ps.Publicsoft(portal), HOJE)

    def test_folha_da_prefeitura_nao_vale_para_a_camara(self):
        portal = PortalFalso(folhas={2: folha_prefeitura})
        with self.assertRaises(SemConsulta):
            ps.coletar(orgao(), 12, ps.Publicsoft(portal), HOJE)

    def test_hash_de_outro_orgao_e_recusado(self):
        portal = PortalFalso(legados={"NoW8": HASH_PREF})   # o link da Câmara leva à prefeitura
        with self.assertRaisesRegex(SemConsulta, "não achado"):
            ps.coletar(orgao(), 12, ps.Publicsoft(portal), HOJE)


class TestPartes(unittest.TestCase):
    def test_candidatos_no_texto(self):
        t = ('href="/sistemas/ContabilidadePublica/views/page.php?url=FolhaPagamento/index.php" '
             'href="https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/N9Ts/diarias" '
             'href="https://portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/NoQ%3D/folha-pagamento"'
             f' src="/embed/{HASH_CAMARA}/servidores"')
        self.assertEqual(ps.candidatos_no_texto(t), [("legado", "NoQ=|folha-pagamento"), ("legado", "N9Ts|diarias"),
                                                     ("hash", HASH_CAMARA)])

    def test_meses_para_tras(self):
        self.assertEqual(ps.meses_para_tras(date(2026, 2, 1), 3), [(2026, 2), (2026, 1), (2025, 12)])

    def test_confere(self):
        o = orgao()
        self.assertTrue(ps.confere({"razaoSocial": "Câmara Municipal de Juru", "cidade": "JURU", "uf": "PB"}, o))
        self.assertFalse(ps.confere({"razaoSocial": "Prefeitura Municipal de Juru", "cidade": "Juru", "uf": "PB"}, o))
        self.assertFalse(ps.confere({"razaoSocial": "", "cidade": "", "uf": ""}, o))
        # Caaporã: o cadastro tem a razão social no campo da cidade.
        p = orgao(orgao="prefeitura")
        self.assertTrue(ps.confere({"razaoSocial": "Prefeitura Municipal de Juru",
                                    "cidade": "Prefeitura Municipal de Juru", "uf": "PB"}, p))
        self.assertFalse(ps.confere({"razaoSocial": "Prefeitura Municipal de Juru",
                                     "cidade": "Prefeitura Municipal de Outro Juru", "uf": "PB"}, p))
        self.assertFalse(ps.confere({"razaoSocial": "Prefeitura Municipal de Juru", "cidade": "Bom Juru", "uf": "PB"}, p))
        # Um fundo "do Município de Juru" não é a prefeitura.
        p = orgao(orgao="prefeitura")
        self.assertFalse(ps.confere({"razaoSocial": "Fundo Municipal de Saúde do Município de Juru", "cidade": "Juru",
                                     "uf": "PB"}, p))
        self.assertEqual(ps.do_catalogo([{"nome": "Fundo Previdenciário do Município de Juru", "hash_id": "d" * 40},
                                         {"nome": "Prefeitura Municipal de Juru", "hash_id": "e" * 40}], p), ["e" * 40])
        # Caaporã: "Prefetura" no catálogo
        self.assertEqual(ps.do_catalogo([{"nome": "Prefetura Municipal de Juru", "hash_id": "f" * 40}], p), ["f" * 40])


if __name__ == "__main__":
    unittest.main()
