"""Robô da Equiplano, sem rede: portal antigo (formulário + JSON), prefeitura grande (meses antigos pelo nome), portal
novo (api.equiplano.cloud) e o link que é o site do órgão.

    uv run -q python -m unittest tests.test_folha_municipal_equiplano
"""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import equiplano


class Hoje(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 4)


class ClienteFalso(equiplano.Cliente):
    """Responde pela URL; guarda cada pedido (url, formulário)."""

    def __init__(self, rotas):
        super().__init__(pausa=0)
        self.rotas, self.pedidos, self.cabecalhos = rotas, [], []

    def chamar(self, url, corpo=None, cabecalhos=None, form=None):
        self.pedidos.append((url, form))
        self.cabecalhos.append((url, cabecalhos or {}))
        for trecho, resp in self.rotas:
            if trecho in url:
                r = resp(url, form) if callable(resp) else resp
                return 200, (r if isinstance(r, bytes) else json.dumps(r).encode())
        return 404, b"nao achou"


BASE = "https://cafearapr.equiplano.com.br:7473/transparencia"
PAGINA = """<form><select name="formulario.codEntidade" id="formulario.codEntidade"><option value=""></option>
<option value="620">C&acirc;mara Municipal de Cafeara<option value="474">Fundo de Previdência Municipal de Cafeara
<option value="473">Prefeitura Municipal de Cafeara</option></select>
<select name="formulario.ano"><option value=""></option><option value="2026">2026<option value="2025">2025</select>
</form>""".encode()


def _reg(nome, cargo, bruto, desconto, mat):
    return {"matriculaServidor": mat, "nmServidor": nome, "nmCargoServidor": cargo, "totalVantagensCol4": bruto,
            "valorTotalDesconto": desconto, "dsSituacao": "Ativo", "cpf": "nunca deveria sair"}


CAMARA = [_reg("ANA VEREADORA", "VEREADOR", 4079.9, 1382.84, 52), _reg("ISAAC", "PRESIDENTE DE CAMARA", 4450.78,
          1633.51, 58), _reg("LEONARDO", "PROCURADOR JURÍDICO", 14883.53, 4822.59, 24),
          _reg("JOAO", "CHEFE DE GABINETE DA PRESIDENCIA", 5000, 0, 25)]


def _ajax_camara(url, form):
    # 12/2026 e 11/2026 ainda não publicados; de 10/2026 para trás tem folha
    if form["formulario.codEntidade"] != "620":
        return {"paginacao": {"quantidadeTotal": 0, "registros": []}}
    vazio = int(form["formulario.exercicio"]) == 2026 and int(form["formulario.mes"]) >= 11
    regs = [] if vazio else CAMARA
    ini, tam = int(form["start"]), int(form["length"])
    return {"paginacao": {"quantidadeTotal": len(regs), "registros": regs[ini:ini + tam]}}


class Antigo(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(equiplano, "date", Hoje)
        p.start()
        self.addCleanup(p.stop)

    def cli(self, ajax):
        return ClienteFalso([(f"{equiplano.DETALHADO}Ajax", ajax), (equiplano.DETALHADO, PAGINA)])

    def test_camara_so_eleitos(self):
        c = self.cli(_ajax_camara)
        orgao = {"uf": "PR", "municipio": "Cafeara", "orgao": "camara", "ibge": "4103404",
                 "link": f"{BASE}/srhRelacaoDeServidoresSalariosDetalhado"}
        linhas, resumo = equiplano.coletar(orgao, 3, c)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PRESIDENTE DE CAMARA; VEREADOR")
        self.assertEqual(len(linhas), 6)  # 2 eleitos x 3 meses; procurador e chefe de gabinete ficam de fora
        self.assertEqual({l.competencia for l in linhas}, {"2026-10", "2026-09", "2026-08"})
        isaac = next(l for l in linhas if l.nome == "ISAAC" and l.competencia == "2026-10")
        self.assertEqual((isaac.mandato, isaac.bruto, isaac.liquido), ("vereador", 4450.78, 2817.27))
        self.assertIn("formulario.codEntidade=620", isaac.fonte)
        self.assertNotIn("cpf", json.dumps([vars(l) for l in linhas]))
        # só a Câmara (620) foi pedida
        self.assertTrue(all(f["formulario.codEntidade"] == "620" for _, f in c.pedidos if f))

    def test_prefeitura_grande_busca_pelo_nome(self):
        muitos = [_reg(f"SERVIDOR {i}", "PROFESSOR", 3000, 300, 1000 + i) for i in range(equiplano.GRANDE + 10)]
        folha = muitos + [_reg("FULANO", "PREFEITO", 21287.34, 5661.64, 1), _reg("BELTRANA", "VICE-PREFEITO",
                                                                                 4127.42, 1504.4, 2)]

        def ajax(url, form):
            if int(form["formulario.exercicio"]) == 2026 and int(form["formulario.mes"]) == 12:
                regs = []
            elif form["formulario.nomeServidor"]:
                regs = [r for r in folha if form["formulario.nomeServidor"] in r["nmServidor"]]
            else:
                regs = folha
            ini, tam = int(form["start"]), int(form["length"])
            return {"paginacao": {"quantidadeTotal": len(regs), "registros": regs[ini:ini + tam]}}

        c = self.cli(ajax)
        orgao = {"uf": "PR", "municipio": "Cafeara", "orgao": "prefeitura", "ibge": "4103404", "link": BASE + "/"}
        linhas, resumo = equiplano.coletar(orgao, 3, c)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(len(linhas), 6)
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito"})
        self.assertIn("grande", resumo["consulta"])
        pref = next(l for l in linhas if l.mandato == "prefeito")
        self.assertEqual((pref.bruto, pref.liquido), (21287.34, 15625.7))
        # folha inteira só em 11/2026 (2 páginas); em 10 e 09, uma sondagem e uma busca por nome de cada eleito
        nomes = [f["formulario.nomeServidor"] for _, f in c.pedidos if f and f["formulario.mes"] in (10, 9)]
        self.assertEqual(sorted(n for n in nomes if n), ["BELTRANA", "BELTRANA", "FULANO", "FULANO"])
        self.assertTrue(all(f["formulario.codEntidade"] == "473" for _, f in c.pedidos if f))

    def test_sem_a_entidade(self):
        pagina = PAGINA.replace("C&acirc;mara Municipal de Cafeara".encode(), b"Consorcio de Saude")
        c = ClienteFalso([(equiplano.DETALHADO, pagina)])
        orgao = {"uf": "PR", "municipio": "Cafeara", "orgao": "camara", "ibge": "1", "link": BASE}
        with self.assertRaises(SemConsulta):
            equiplano.coletar(orgao, 3, c)

    def test_sem_detalhado_usa_a_relacao_simples(self):
        # Santa Amélia: a relação detalhada da Câmara volta a página com um aviso; a simples tem a folha
        aviso = ("<html><div id='mensagem'><div class='alert alert-danger alert-dismissable'><p>Regra de "
                 "neg&oacute;cio: N&atilde;o existe configura&ccedil;&atilde;o de Vincula&ccedil;&atilde;o verbas"
                 "</p></div></div></html>").encode()
        regs = [{"matriculaServidor": 150006, "nmServidor": "ANDRE", "nmCargoServidor": "VEREADOR",
                 "vlSalarioBruto": 4000.0, "vlDescontos": 1424.58, "vlLiquido": 2575.4200000000001},
                {"matriculaServidor": 150004, "nmServidor": "EDUARDO", "nmCargoServidor": "ASSISTENTE LEGISLATIVO",
                 "vlSalarioBruto": 5179.24, "vlDescontos": 292.24, "vlLiquido": 4887.0}]

        def simples(url, form):
            vazio = int(form["formulario.exercicio"]) == 2026 and form["formulario.mes"] in ("DEZEMBRO", "NOVEMBRO")
            r = [] if vazio else regs
            return {"paginacao": {"quantidadeTotal": len(r), "registros": r}}

        pagina_simples = PAGINA.split(b'<select name="formulario.ano"')[0] + b"</form>"
        c = ClienteFalso([(f"{equiplano.DETALHADO}Ajax", aviso), (equiplano.DETALHADO, PAGINA),
                          (f"{equiplano.SIMPLES}Ajax", simples), (equiplano.SIMPLES, pagina_simples)])
        orgao = {"uf": "PR", "municipio": "Cafeara", "orgao": "camara", "ibge": "4103404", "link": BASE}
        linhas, resumo = equiplano.coletar(orgao, 2, c)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertIn("Vinculação verbas", resumo["consulta"])
        self.assertEqual([(l.nome, l.competencia, l.bruto, l.liquido) for l in linhas],
                         [("ANDRE", "2026-10", 4000.0, 2575.42), ("ANDRE", "2026-09", 4000.0, 2575.42)])
        self.assertTrue(linhas[0].fonte.endswith(f"{equiplano.SIMPLES}/listData?formulario.codEntidade=620"
                                                 "&formulario.exercicio=2026&formulario.mes=OUTUBRO"))

    def test_valores_sem_total(self):
        r = {"tpGrupoUm": "V", "codigoValorUm": 1000.0, "tpGrupoDois": "V", "codigoValorDois": 500.5,
             "tpGrupoTres": "D", "codigoValorTres": 200.0, "valorTotalDesconto": 200.0}
        self.assertEqual(equiplano._valores_antigo(r), (1500.5, 1300.5))


class Novo(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(equiplano, "date", Hoje)
        p.start()
        self.addCleanup(p.stop)

    def test_camara_no_portal_novo(self):
        def servidores(url, form):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            assert q["entidadeUuid"] == ["cam-1"], q
            return {"totalCount": 3, "sucesso": True,
                    "fields": {"labelCampo1": "Vantagens", "labelCampo3": "Total Vantagens",
                               "labelCampo7": "Total Líquido"},
                    "data": [{"nmServidor": "MARIA", "matriculaServidor": 9, "nmCargoServidor": "Vereadora",
                              "dsSituacao": "Ativo", "valorFormatadoCampo1": "8.000,00",
                              "valorFormatadoCampo3": "8.430,14", "valorFormatadoCampo7": "6.285,10"},
                             {"nmServidor": "JOSE", "matriculaServidor": 10, "nmCargoServidor": "Presidente da Câmara",
                              "dsSituacao": "Ativo", "valorFormatadoCampo3": "10.000,00",
                              "valorFormatadoCampo7": "7.000,00"},
                             {"nmServidor": "PEDRO", "matriculaServidor": 11, "nmCargoServidor": "Assessor Legislativo",
                              "dsSituacao": "Ativo", "valorFormatadoCampo3": "3.000,00"}]}

        c = ClienteFalso([
            # o domínio é da Câmara, mas a entidade padrão dele é a prefeitura (como no portal de Capanema)
            ("dominio/check/legislativo-alvorada-do-sul", {"sucesso": True, "dados": {
                "valido": True, "municipioClienteUuid": "m", "clienteUuid": "c", "entidade": {"uuid": "pref-1"}}}),
            ("entidade_por_exercicio", {"sucesso": True, "dados": [
                {"chave": "pref-1", "valor": "Prefeitura Municipal de Alvorada do Sul", "tipo": {"nome": "Prefeitura"}},
                {"chave": "cam-1", "valor": "Câmara Municipal de Alvorada do Sul", "tipo": {"nome": "Câmara"}}]}),
            ("listMes?exercicio=2026", {"data": [{"mes": "JANEIRO"}, {"mes": "FEVEREIRO"}]}),
            ("listMes?exercicio=2025", {"data": [{"mes": m} for m in equiplano.MESES]}),
            ("listServidores", servidores),
        ])
        orgao = {"uf": "PR", "municipio": "Alvorada do Sul", "orgao": "camara", "ibge": "4100806",
                 "link": "https://portal-legislativo-alvorada-do-sul.equiplano.cloud/relatorio/pessoal/salarios/x"}
        linhas, resumo = equiplano.coletar(orgao, 3, c)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(sorted({l.competencia for l in linhas}), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(len(linhas), 6)
        maria = linhas[0]
        self.assertEqual((maria.nome, maria.mandato, maria.bruto, maria.liquido),
                         ("MARIA", "vereador", 8430.14, 6285.1))
        self.assertIn("mes=FEVEREIRO", maria.fonte)
        self.assertEqual(resumo["cargos"], "Presidente da Câmara; Vereadora")
        # a API responde pela entidade do cabeçalho: meses e folha vão com o da Câmara
        h = [cab["x-entity-uuid"] for u, cab in c.cabecalhos if "listMes" in u or "listServidores" in u]
        self.assertTrue(h and set(h) == {"cam-1"}, h)


class Link(unittest.TestCase):
    def test_site_do_orgao_aponta_o_portal(self):
        site = b'<a href="http://cruzeirodoiguacupr.equiplano.com.br:7417/transparencia/srhRelacaoDeSalarios">x</a>'
        c = ClienteFalso([("cruzeirodoiguacu.pr.leg.br", site)])
        orgao = {"link": "https://www.cruzeirodoiguacu.pr.leg.br/transparencia/rh", "ibge": "1"}
        self.assertEqual(equiplano.achar_portal(orgao, c),
                         ("antigo", "http://cruzeirodoiguacupr.equiplano.com.br:7417/transparencia"))

    def test_site_do_outro_orgao(self):
        # Capanema (PR): o site da Câmara não leva ao portal; o da prefeitura leva ao portal novo, que tem a Câmara
        c = ClienteFalso([("capanema.pr.leg.br", b"<p>sem link</p>"),
                          ("capanema.pr.gov.br", b'<a href="https://portal-prefeitura-capanema.equiplano.cloud/">')])
        orgao = {"link": "https://www.capanema.pr.leg.br/institucional/geral/pessoal/remuneracao-dos-agentes-publicos",
                 "ibge": "4104501", "orgao": "camara"}
        self.assertEqual(equiplano.achar_portal(orgao, c), ("novo", "prefeitura-capanema"))

    def test_portal_antigo_no_servidor_da_prefeitura(self):
        # Campina do Simão (PR): o portal antigo roda em sistema.campinadosimao.com:7474, sem "equiplano" no endereço
        pagina = (b"<link href='/transparencia/static/equiplano/css/fonts.css?1' />"
                  b"<img src='/transparencia/static/img/equiplano_logo.png'>")
        c = ClienteFalso([("campinadosimao.com", pagina)])
        orgao = {"link": "http://sistema.campinadosimao.com:7474/transparencia/srhRelacaoDeServidoresSalarios",
                 "ibge": "4104451", "orgao": "camara"}
        self.assertEqual(equiplano.achar_portal(orgao, c),
                         ("antigo", "http://sistema.campinadosimao.com:7474/transparencia"))
        # sem a marca da Equiplano na página, o endereço com /transparencia não basta
        self.assertIsNone(equiplano.portal_proprio("http://x.gov.br/transparencia/", "<p>outro portal</p>"))

    def test_portais(self):
        self.assertEqual(equiplano._portal("https://portal-camara-imbau.equiplano.cloud/inicio"),
                         ("novo", "camara-imbau"))
        self.assertEqual(equiplano._portal("https://x.equiplano.com.br:7029//transparencia/srh?a=1"),
                         ("antigo", "https://x.equiplano.com.br:7029/transparencia"))
        self.assertEqual(equiplano._portal("https://equiplano.toledo.pr.gov.br:7443/transparencia/srhX"),
                         ("antigo", "https://equiplano.toledo.pr.gov.br:7443/transparencia"))
        self.assertIsNone(equiplano._portal("https://www.capanema.pr.gov.br/transparencia"))
        # o portal antigo no servidor do próprio órgão, sem "equiplano" no endereço
        self.assertEqual(equiplano._portal("http://186.1.2.3:8080/transparencia/srh?a=1"),
                         ("antigo", "http://186.1.2.3:8080/transparencia"))

    def test_mandato_local(self):
        self.assertEqual(equiplano.mandato_local("PRESIDENTE DE CÂMARA"), "vereador")
        self.assertEqual(equiplano.mandato_local("Vice-Prefeito"), "vice-prefeito")
        self.assertIsNone(equiplano.mandato_local("PRESIDENTE DE COMISSAO"))
        # Inácio Martins
        self.assertEqual(equiplano.mandato_local("Subsidio de Vereador"), "vereador")
        self.assertEqual(equiplano.mandato_local("Subsidio Presidente Camara"), "vereador")
        self.assertIsNone(equiplano.mandato_local("Assessor Juridico Presidencia"))

    def test_entidade_certa(self):
        # Foz do Jordão: o fundo de previdência também tem "MUNICIPIO" no nome; a Câmara antiga diz "NÃO USAR"
        ents = [("494", "REGIME PROPRIO DE PREV SOCIAL DO MUNICIPIO DE FOZ DO JORDAO - PREVFOZ"),
                ("492", "Município de Foz do Jordão"), ("518", "Câmara Municipal de Foz do Jordão"),
                ("493", "*** NÂO USAR *** CÂMARA MUNICIPAL DE FOZ DO JORDÃO")]
        for orgao, esperado in (("prefeitura", "492"), ("camara", "518")):
            self.assertEqual(max(ents, key=lambda e: equiplano._eh_orgao(e[1], orgao))[0], esperado, orgao)
            self.assertEqual(sum(equiplano._eh_orgao(n, orgao) > 0 for _, n in ents), 1, orgao)


if __name__ == "__main__":
    unittest.main()
