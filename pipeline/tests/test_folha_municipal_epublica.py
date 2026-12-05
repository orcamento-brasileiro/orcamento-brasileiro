"""Robô da e-Pública (folha_municipal/robos/epublica.py), sem rede: respostas falsas do portal e-Pública e dos sites
da SIASP.

    uv run -q python -m unittest tests.test_folha_municipal_epublica
"""

from __future__ import annotations

import json
import re
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import epublica


class HttpFalso:
    """Faz o papel de comum.Http: cada rota é (regex da URL, função(url, corpo) -> (status, bytes | obj))."""

    def __init__(self, rotas):
        self.rotas, self.pedidos = rotas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        for rx, resp in self.rotas:
            if re.search(rx, url):
                st, dados = resp(url, corpo)
                if not isinstance(dados, bytes):
                    dados = (dados if isinstance(dados, str) else json.dumps(dados)).encode()
                return st, dados
        return 404, b"Not Found"


def orgao(tipo, link):
    return {"uf": "SC", "municipio": "Calmon", "orgao": tipo, "ibge": "4203154", "empresa": "e-publica",
            "link": link}


# ---------------------------------------------------------------- portal e-Pública

UGS = [{"value": {"id": 1, "tipoUnidadeGestora": "PREFEITURA", "denominacao": "Município"}, "desc": "Município"},
       {"value": {"id": 2, "tipoUnidadeGestora": "CAMARA", "denominacao": "Câmara"}, "desc": "Câmara"},
       {"value": {"id": 3, "tipoUnidadeGestora": "FUNDO_SAUDE", "denominacao": "Fundo"}, "desc": "Fundo"}]
FILTROS = {"rows": [], "pagination": {"page": 0, "size": 0, "count": 25}, "searchBean": {"searchAdvanced": [
    {"name": "Filtrar por", "components": [
        {"property": "unidadeGestora", "searchType": "ADVANCED", "searchRestrictionType": "MULTI_ENUM_POJO",
         "condition": {"value": "IGUAL"}, "params": {"values": UGS}},
        {"property": "listFolha.data", "searchType": "ADVANCED", "searchRestrictionType": "DATE",
         "condition": {"value": "IGUAL"}, "params": {"mode": "month"}, "defaultValue": "2026-11-01",
         "defaultValueCompare": "2026-11-30"},
        {"property": "listFolha.historico.cargo.denominacao", "searchType": "ADVANCED",
         "searchRestrictionType": "MULTI_FIELD", "condition": {"value": "CONTEM"}, "params": {}}]}]}}


def servidor(id_, nome, cargo, ug, mes, bruto, desc, liq):
    return {"id": id_, "nome": nome, "cargo": cargo, "cpf": "008.***.***-38", "unidadeGestora": {"id": ug},
            "valorVantagens": bruto, "valorDescontos": desc, "valorSalarioLiquido": liq, "mesReferencia": mes,
            "situacao": "Trabalhando", "vinculo": "Agente político"}


def folha(mes):
    """A folha da entidade (prefeitura e Câmara juntas). Novembro ainda não fechou."""
    if mes == 11:
        return []
    m = f"{mes:02d}"
    return [servidor(f"p{m}", "HELIO PREFEITO", "00.00 - PREFEITO MUNICIPAL ", 1, m, 15967.25, 4198.61, 11768.64),
            servidor(f"v{m}", "JAIMIR VICE", "01 VICE PREFEITO", 1, m, 6109.92, 1082.63, None),
            servidor(f"g{m}", "PAMELA", "CHEFE DE GABINETE DO PREFEITO", 1, m, 4219.98, 394.98, 3825.0),
            servidor(f"c{m}", "CLAUDIA VEREADORA", "VEREADOR", 2, m, 4469.68, 427.25, 4042.43),
            servidor(f"x{m}", "PRESIDENTE DO FUNDO", "12 PRESIDENTE DO CONSELHO", 3, m, 3000.0, 100.0, 2900.0)]


def listall(url, corpo):
    if corpo is None:
        return 200, FILTROS
    props = corpo["searchBean"]["searchProperties"]
    mes = int(props["Filtrar porlistFolha.data"]["value"][5:7])
    palavra = (props.get("Filtrar porlistFolha.historico.cargo.denominacao") or {}).get("value")
    linhas = [r for r in folha(mes) if not palavra or palavra in r["cargo"]]
    pag = corpo["pagination"]
    ini = (pag["page"] - 1) * pag["count"]
    return 200, {"rows": linhas[ini:ini + pag["count"]], "pagination": {"page": pag["page"] - 1, "size": len(linhas)}}


PORTAL = [(r"/epublica-portal/rest/calmon/gestaoDePessoal/servidores/listAll", listall)]


class LerLink(unittest.TestCase):
    def test_link_direto(self):
        self.assertEqual(epublica.ler_link("https://transparencia.e-publica.net/epublica-portal/#/calmon/portal/"
                                           "gestaoDePessoal/servidoresTable?entidade=1071"),
                         ("transparencia.e-publica.net", "calmon", "1071"))
        self.assertEqual(epublica.ler_link("ttps://transparencia.joinville.sc.gov.br/epublica-portal/#/joinville/"
                                           "portal?entidade=19"), ("transparencia.joinville.sc.gov.br", "joinville", "19"))
        self.assertEqual(epublica.ler_link("https://x.e-publica.net/epublica-portal/#/pocao/portal/gestaoDePessoal/"
                                           "servidoresView?params=%7B%22id%22:%22MDE%22"), ("x.e-publica.net", "pocao", None))
        self.assertIsNone(epublica.ler_link("https://camaraitau.rn.gov.br/resumofolhacargo"))

    def test_pagina_com_varios_links(self):
        html = ('<a href="https://transparencia.e-publica.net/epublica-portal/#/itau/portal?entidade=1033">a</a>'
                '<a href="https://transparencia.e-publica.net/epublica-portal/#/itau/portal/despesa?entidade=1033">b</a>'
                '<a href="https://transparencia.e-publica.net/epublica-portal/#/itau/portal">c</a>')
        self.assertEqual(epublica.ler_link(html), ("transparencia.e-publica.net", "itau", "1033"))


class PortalEPublica(unittest.TestCase):
    LINK = "https://transparencia.e-publica.net/epublica-portal/#/calmon/portal/gestaoDePessoal/servidoresTable"

    def test_prefeitura_na_mesma_entidade_da_camara(self):
        http = HttpFalso(PORTAL)
        linhas, resumo = epublica.coletar(orgao("prefeitura", self.LINK), 2, http=http)
        # novembro vazio: os dois meses publicados mais novos são outubro e setembro
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "00.00 - PREFEITO MUNICIPAL; 01 VICE PREFEITO")   # código antes do cargo
        self.assertEqual(sorted((l.competencia, l.mandato) for l in linhas),
                         [("2026-09", "prefeito"), ("2026-09", "vice-prefeito"),
                          ("2026-10", "prefeito"), ("2026-10", "vice-prefeito")])
        p = next(l for l in linhas if l.mandato == "prefeito")
        self.assertEqual((p.nome, p.cargo, p.bruto, p.liquido, p.situacao),
                         ("HELIO PREFEITO", "00.00 - PREFEITO MUNICIPAL", 15967.25, 11768.64, "Trabalhando"))
        v = next(l for l in linhas if l.mandato == "vice-prefeito")
        self.assertEqual(v.liquido, 5027.29)   # sem líquido na resposta: vantagens menos descontos
        self.assertTrue(p.fonte.endswith("#/calmon/portal/gestaoDePessoal/servidoresTable"))
        # só palavras de prefeito são pedidas e o CPF nunca sai do robô
        palavras = {(c["searchBean"]["searchProperties"].get("Filtrar porlistFolha.historico.cargo.denominacao")
                     or {}).get("value") for _, c in http.pedidos if c}
        self.assertEqual(palavras, {None, "PREFEIT", "POLITIC"})
        self.assertNotIn("008", json.dumps([vars(l) for l in linhas]))

    def test_camara_separada_pela_unidade_gestora(self):
        linhas, resumo = epublica.coletar(orgao("camara", self.LINK + "?entidade=1071"), 1, http=HttpFalso(PORTAL))
        self.assertEqual([(l.nome, l.mandato, l.competencia) for l in linhas],
                         [("CLAUDIA VEREADORA", "vereador", "2026-10")])
        self.assertEqual(resumo["consulta"], "transparencia.e-publica.net/calmon?entidade=1071")

    def test_paginacao(self):
        http = HttpFalso(PORTAL)
        ep = epublica.EPublica("transparencia.e-publica.net", "calmon", None, http)
        total, linhas = ep.buscar(2026, 10, None, por_pagina=50)
        self.assertEqual((total, len(linhas)), (5, 5))
        total, linhas = ep.buscar(2026, 10, None, por_pagina=1)   # só conta
        self.assertEqual((total, len(linhas)), (5, 1))

    def test_portal_sem_folha(self):
        vazio = [(PORTAL[0][0], lambda u, c: (200, FILTROS) if c is None else
                  (200, {"rows": [], "pagination": {"size": 0}}))]
        http = HttpFalso(vazio)
        linhas, resumo = epublica.coletar(orgao("prefeitura", self.LINK), 12, http=http)
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))
        self.assertLessEqual(len(http.pedidos), 15)   # desiste depois de um ano de meses vazios

    def test_captcha(self):
        http = HttpFalso([(r"listAll", lambda u, c: (405, "<html>... captcha ...</html>"))])
        with self.assertRaises(SemConsulta):
            epublica.coletar(orgao("prefeitura", "https://transparencia.bc.sc.gov.br/epublica-portal/#/balneario_"
                                                 "camboriu/portal/gestaoDePessoal/servidoresTable?entidade=817"),
                             12, http=http)


# ---------------------------------------------------------------- sites da SIASP

NOMINAL = """<form><select id='' name='ano' class='form-control'><option value=''>Exercício</option>
<option value='2026' selected='selected'>2026</option><option value='2025'>2025</option><select>
<select name='mes' class='form-control'><option value='01FN'>JANEIRO - FOLHA NORMAL</option>
<option value='02FN'>FEVEREIRO - FOLHA NORMAL</option><option value='02AD1'>FEVEREIRO - ADIANTAMENTO</option><select>
<a href="/servidores_nominal/export?exp=json">JSON</a></form>"""
NOMINAL_2025 = NOMINAL.replace("'01FN'", "'12FN'").replace("'02FN'", "'11FN'").replace("'02AD1'", "'12DF1'")


def exportar(url, corpo):
    mes = re.search(r"mes=(\d\d)FN", url).group(1)
    ano = re.search(r"ano=(\d{4})", url).group(1)
    return 200, [{"Funcionário": "ANTONIO LISBOA", "Cargo": "VEREADOR(A)", "Matrícula": "130002-4",
                  "Competência": f"{mes}/{ano}", "Vinculo": "ELETIVO"},
                 {"Funcionário": "ALAN ASSESSOR", "Cargo": "ASSESSOR DE VEREADOR", "Matrícula": "130039-3",
                  "Competência": f"{mes}/{ano}", "Vinculo": "COMISSIONADO"}]


def detalhe(url, corpo):
    ano = re.search(r"_(\d{4})_FN_$", url).group(1)
    linhas = "".join(f"<tr><td>{m}/{ano}</td><td>{t}</td><td>{b}</td><td>1.000,00</td><td>{l}</td></tr>"
                     for m, t, b, l in [("Fevereiro", "FOLHA NORMAL", "6.500,00", "3.604,78"),
                                        ("Fevereiro", "ADIANTAMENTO DE DÉCIMO", "3.250,00", "3.250,00"),
                                        ("Janeiro", "FOLHA NORMAL", "6.500,00", "3.700,00"),
                                        ("Dezembro", "FOLHA NORMAL", "6.000,00", "3.500,00"),
                                        ("Novembro", "FOLHA NORMAL", "6.000,00", "3.400,00")])
    return 200, ("<p>CPF: ***.139.448-**</p><h3>HISTÓRICO FUNCIONAL</h3><table><thead><tr><th>Competência</th>"
                 "<th>Tipo folha</th><th>Remuneração</th><th>Salário</th><th>Liquido</th>"
                 f"</tr></thead><tbody>{linhas}</tbody></table>")


def detalhe_sem_liquido(url, corpo):
    st, html = detalhe(url, corpo)
    html = html.replace("<th>Liquido</th>", "")
    return st, re.sub(r"<td>[\d.,]+</td></tr>", "</tr>", html)


SIASP = [(r"/acessoainformacao$", lambda u, c: (200, "<footer>© 2026 SIASP. <a href='https://transparencia."
                                                      "e-publica.net/epublica-portal/#/major/portal'>x</a></footer>")),
         (r"/servidores_nominal/export", exportar),
         (r"/servidores_nominal\?ano=2025", lambda u, c: (200, NOMINAL_2025)),
         (r"/servidores_nominal(\?ano=\d{4})?$", lambda u, c: (200, NOMINAL)),
         (r"/recursoshumanos/", detalhe)]


class SiteSiasp(unittest.TestCase):
    def test_camara(self):
        http = HttpFalso(SIASP)
        o = orgao("camara", "https://camarademajorsales.rn.gov.br/acessoainformacao")
        linhas, resumo = epublica.coletar(o, 3, http=http)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)
        # fevereiro e janeiro de 2026 e dezembro de 2025; o adiantamento do 13º fica de fora
        self.assertEqual(sorted((l.competencia, l.bruto, l.liquido) for l in linhas),
                         [("2025-12", 6000.0, 3500.0), ("2026-01", 6500.0, 3700.0), ("2026-02", 6500.0, 3604.78)])
        self.assertTrue(all(l.nome == "ANTONIO LISBOA" and l.mandato == "vereador" for l in linhas))
        self.assertIn("/recursoshumanos/130002-4_02_2026_FN_", linhas[0].fonte + linhas[1].fonte + linhas[2].fonte)
        self.assertFalse(any("130039-3" in u for u, _ in http.pedidos))   # o assessor nem é aberto
        self.assertNotIn("139", json.dumps([vars(l) for l in linhas]))

    def test_historico_sem_liquido(self):
        rotas = [(rx, detalhe_sem_liquido if rx == r"/recursoshumanos/" else f) for rx, f in SIASP]
        o = orgao("camara", "https://cmsaofranciscodooeste.rn.gov.br/acessoainformacao")
        linhas, _ = epublica.coletar(o, 1, http=HttpFalso(rotas))
        self.assertEqual([(l.competencia, l.bruto, l.liquido) for l in linhas], [("2026-02", 6500.0, None)])

    def test_so_anos_passados(self):
        # o seletor só tem 2025: a página do ano corrente não serve para achar os meses
        rotas = [(r"/servidores_nominal\?ano=2025", lambda u, c: (200, NOMINAL_2025)),
                 (r"/servidores_nominal(\?ano=\d{4})?$", lambda u, c: (200, NOMINAL.replace(
                     "<option value='2026' selected='selected'>2026</option>", "").replace("'01FN'", "'x'").replace(
                     "'02FN'", "'y'")))] + SIASP
        o = orgao("camara", "https://camarademajorsales.rn.gov.br/acessoainformacao")
        linhas, resumo = epublica.coletar(o, 12, http=HttpFalso(rotas))
        self.assertEqual(resumo["ultimo_mes"], "2025-12")
        self.assertEqual(sorted(l.competencia for l in linhas), ["2025-11", "2025-12"])

    def test_versao_antiga(self):
        pagina = """<select name="ANO"><option selected='selected' value='2026'>2026</option></select>
<select name="MES"><option value='11FN'>NOVEMBRO - FOLHA NORMAL</option><option value='11FC1'>NOVEMBRO - 1ª
FOLHA COMPLEMENTAR</option><option value='10FN'>OUTUBRO - FOLHA NORMAL</option></select>
<select name="funcao"><option value=''>Todas</option><option value='124'>124 - PREFEITO MUNICIPAL</option>
<option value='125'>125 - VICE-PREFEITO</option><option value='001'>001 - CHEFE DE GABINETE CIVIL</option></select>
<a href="recursoshumanos.php">x</a>"""

        def tabela(url, corpo):
            cod = re.search(r"funcao=(\d+)", url)
            if not cod or cod.group(1) == "139":   # a página do link do PNTP (agentes de saúde)
                return 200, pagina
            nome, cargo = {"124": ("ANTONIO WALTER", "PREFEITO MUNICIPAL"), "125": ("LARA", "VICE-PREFEITO")}[
                cod.group(1)]
            return 200, ("<table><tr><th>Admissão</th><th>Matrícula</th><th>Funcionário</th><th>Vínculo</th>"
                         "<th>Cargo</th><th>Setor</th><th>Situação</th><th>C.H</th><th>Proventos</th><th>Desc. </th>"
                         "<th>Líq.</th><th>Demissão</th></tr><tr><td>01/01/2025</td><td>120672-9</td>"
                         f"<td>{nome}</td><td>AGENTE POLITICO</td><td>{cargo}</td><td>GABINETE</td><td>ATIVA</td>"
                         "<td>160</td><td>19.000,00</td><td>4.980,48</td><td>14.019,52</td><td>- - -</td></tr></table>")

        http = HttpFalso([(r"recursoshumanos\.php", tabela)])
        o = orgao("prefeitura", "https://lucrecia.rn.gov.br/recursoshumanos.php?&MES=04FN&ANO=2026&funcao=139")
        linhas, resumo = epublica.coletar(o, 12, http=http)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(sorted((l.competencia, l.mandato, l.nome, l.bruto, l.liquido) for l in linhas),
                         [("2026-10", "prefeito", "ANTONIO WALTER", 19000.0, 14019.52),
                          ("2026-10", "vice-prefeito", "LARA", 19000.0, 14019.52),
                          ("2026-11", "prefeito", "ANTONIO WALTER", 19000.0, 14019.52),
                          ("2026-11", "vice-prefeito", "LARA", 19000.0, 14019.52)])
        self.assertFalse(any("funcao=001" in u for u, _ in http.pedidos))   # só cargos de mandato são pedidos

    def test_site_com_link_para_o_portal(self):
        site = (r"caruaru\.pe\.gov\.br", lambda u, c: (200, '<a href="https://transparencia.e-publica.net/epublica-'
                                                           'portal/#/calmon/portal/gestaoDePessoal/servidoresTable">'))
        linhas, _ = epublica.coletar(orgao("prefeitura", "https://caruaru.pe.gov.br/portal-da-transparencia/"),
                                     1, http=HttpFalso(PORTAL + [site]))
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito"})

    def test_site_sem_nada(self):
        http = HttpFalso([(r".", lambda u, c: (200, "<html>outra empresa</html>"))])
        with self.assertRaises(SemConsulta):
            epublica.coletar(orgao("camara", "camaraqualquer.rn.gov.br/"), 12, http=http)


if __name__ == "__main__":
    unittest.main()
