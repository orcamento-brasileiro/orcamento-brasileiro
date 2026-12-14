"""Testes do robô da CR2, sem rede: a página da CR2 aponta para a folha da Layout, da RPM ou do Governo Transparente.

    uv run -q python -m unittest tests.test_folha_municipal_cr2
"""

from __future__ import annotations

import json
import re
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import cr2

ORGAO = {"ibge": "1504703", "uf": "PA", "municipio": "Moju", "orgao": "prefeitura", "empresa": "cr2",
         "link": "https://www.portalcr2.com.br/relacao-remuneracao/relacao-nominal-remuneracao-moju"}


class HttpFalso:
    """Responde pelo começo do endereço; guarda os pedidos."""

    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for rx, resp in self.respostas:
            if re.search(rx, url):
                resp = resp(url) if callable(resp) else resp
                if isinstance(resp, tuple):
                    return resp
                return 200, (resp if isinstance(resp, str) else json.dumps(resp)).encode()
        return 404, b"nao achou"


def _bubble(resultados):
    return {"response": {"cursor": 0, "results": resultados, "count": len(resultados), "remaining": 0}}


def cr2_com(*links):
    """A página da CR2 com os links da folha, um por ano (o primeiro é o mais novo)."""
    rnr = [{"ano": str(2026 - i), "linkRNR": u, "deletado": False, "Modified Date": "2026-01-01"}
           for i, u in enumerate(links)]
    rnr.append({"ano": "2027", "linkRNR": "https://apagado.example/x", "deletado": True})
    return [
        (r"/obj/modulo\?", _bubble([{"_id": "M1", "Slug": "relacao-nominal-remuneracao-moju"}])),
        (r"/obj/relacao_nominal_remuneracao\?", _bubble(rnr)),
        (r"/obj/(modulo_link_externo|link_externo)\?", _bubble([])),
    ]


def _pagina(r):
    return {"count": len(r), "next": None, "previous": None, "results": r}


def _layout_pessoas(url):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    gente = {"253": [{"nome": "RUBENS", "cpf": "***.111.222-**", "cargo": "PREFEITO", "total_proventos": "20.000,00",
                      "liquido": "14.674,38", "situacao_funcional": "ATIVO"}],
             "072": [{"nome": "RAIMUNDO", "cpf": "***.333.444-**", "cargo": "VICE PREFEITO",
                      "total_proventos": "15.000,00", "liquido": "5.311,30", "situacao_funcional": "ATIVO"}]}
    return _pagina(gente.get(q["cargo"][0], []))


LAYOUT = [
    (r"apitransparencia.*/entidades/\?codigo=447901", _pagina([{"id": 168, "codigo": "447901", "uf": "PA",
                                                                 "descricao": "PREFEITURA MUNICIPAL DE MOJU"}])),
    (r"apitransparencia.*/exercicios/", _pagina([{"id": 1, "ano": 2025}, {"id": 2, "ano": 2026}])),
    (r"apitransparencia.*/transparencias/.*exercicio=2026", _pagina([
        {"id": 11, "competencia_display": "Novembro / 2026", "tipo": 1, "ativo": True},
        {"id": 12, "competencia_display": "Outubro / 2026", "tipo": 3, "ativo": True},  # adiantamento do 13º
        {"id": 13, "competencia_display": "Outubro / 2026", "tipo": 1, "ativo": True}])),
    (r"apitransparencia.*/transparencias/.*exercicio=2025", _pagina([
        {"id": 21, "competencia_display": "Dezembro / 2025", "tipo": 1, "ativo": True}])),
    (r"apitransparencia.*/cargos/", _pagina([
        {"codigo": "063", "descricao": "PMM/DAS-1 CHEFE DE GABINETE PREFEITO"},
        {"codigo": "072", "descricao": "VICE PREFEITO"}, {"codigo": "253", "descricao": "PREFEITO"},
        {"codigo": "001", "descricao": "MAG 2 PROFESSOR"}])),
    (r"apitransparencia.*/resumoservidores/", _layout_pessoas),
]


class Layout(unittest.TestCase):
    def test_le_so_eleitos_dos_meses_normais(self):
        http = HttpFalso(cr2_com("https://transparencia.layoutsistemas.com.br/servidores/resumo?codigo_entidade=447901")
                         + LAYOUT)
        linhas, resumo = cr2.coletar(ORGAO, 2, http=http)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        self.assertEqual(sorted({li.competencia for li in linhas}), ["2026-10", "2026-11"])
        self.assertEqual(len(linhas), 4)
        p = next(li for li in linhas if li.mandato == "prefeito")
        self.assertEqual((p.nome, p.bruto, p.liquido, p.empresa), ("RUBENS", 20000.0, 14674.38, "cr2"))
        self.assertIn("codigo_entidade=447901", p.fonte)
        # só os cargos de mandato foram pedidos; o chefe de gabinete e o professor não
        pedidos = [u for u in http.pedidos if "resumoservidores" in u]
        self.assertTrue(all(re.search(r"cargo=(253|072)", u) for u in pedidos))
        # dois meses bastam: 2025 nem foi aberto
        self.assertFalse(any("exercicio=2025" in u for u in http.pedidos))
        # nada de CPF nas linhas
        self.assertNotIn("***", json.dumps([vars(li) for li in linhas]))

    def test_cargo_de_mandato_fora_da_lista_de_cargos(self):
        # Prefeitura de Itaituba/PA (out/2026): a lista de cargos não tem prefeito nem vice, mas a folha tem.
        def busca(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            assert "cargo" not in q
            gente = {"PREFEIT": [
                {"id": 1, "nome": "NICODEMOS ALVES DE AGUIAR", "cpf": "***.111.222-**", "vinculo": "AGENTE POLITICO",
                 "cargo": "PREFEITO MUNICIPAL", "departamento": "GABINETE DO PREFEITO - ADMINISTRADORES",
                 "situacao_funcional": "ATIVO", "total_proventos": "32.280,00", "liquido": "23.595,38"},
                {"id": 2, "nome": "DIRCEU BIOLCHI", "cpf": "***.333.444-**", "vinculo": "AGENTE POLITICO",
                 "cargo": "VICE PREFEITO", "departamento": "GABINETE DO PREFEITO - ADMINISTRADORES",
                 "situacao_funcional": "ATIVO", "total_proventos": "23.312,00", "liquido": "17.093,58"},
                {"id": 3, "nome": "FULANO", "cargo": "SUB PREFEITO", "situacao_funcional": "ATIVO",
                 "total_proventos": "4.629,74", "liquido": "4.000,00"},
                {"id": 4, "nome": "BELTRANO", "cargo": "ASSESSOR I", "departamento": "GABINETE DO PREFEITO",
                 "situacao_funcional": "ATIVO", "total_proventos": "2.000,00", "liquido": "1.900,00"}]}
            return _pagina(gente.get(q["search"][0], []))
        sem_mandato = [(r"apitransparencia.*/cargos/", _pagina([{"codigo": "285", "descricao": "SUB PREFEITO"},
                                                                {"codigo": "001", "descricao": "VIGIA"}])),
                       (r"apitransparencia.*/resumoservidores/", busca)]
        http = HttpFalso(cr2_com("https://transparencia.layoutsistemas.com.br/servidores/resumo?codigo_entidade=447901")
                         + sem_mandato + LAYOUT)
        linhas, resumo = cr2.coletar(ORGAO, 1, http=http)
        self.assertEqual(sorted((li.mandato, li.nome, li.bruto, li.liquido) for li in linhas),
                         [("prefeito", "NICODEMOS ALVES DE AGUIAR", 32280.0, 23595.38),
                          ("vice-prefeito", "DIRCEU BIOLCHI", 23312.0, 17093.58)])
        self.assertNotIn("***", json.dumps([vars(li) for li in linhas]))

    def test_link_sem_entidade_procura_pelo_nome(self):
        lista = _pagina([{"id": 9, "codigo": "1", "uf": "PA", "descricao": "CAMARA MUNICIPAL DE MOJU"},
                         {"id": 168, "codigo": "447901", "uf": "PA", "descricao": "PREFEITURA MUNICIPAL DE MOJU"},
                         {"id": 7, "codigo": "2", "uf": "PA", "descricao": "FUNDO MUNICIPAL DE SAUDE DE MOJU"}])
        http = HttpFalso(cr2_com("transparencia.layoutsistemas.com.br/entidades/")
                         + [(r"/entidades/\?page_size", lista)] + LAYOUT)
        linhas, _ = cr2.coletar(ORGAO, 1, http=http)
        self.assertEqual({li.nome for li in linhas}, {"RUBENS", "RAIMUNDO"})


def _rpm_servidores(url):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    self_ = {"14": {"nome": "ALEX", "cpfMascarado": "***.1-**", "cargo": "PREFEITO", "totalVantagens": 12000.0,
                    "valorLiquido": 8944.52, "demissao": None}}
    p = self_.get(q["cargoId"][0])
    assert q["tipoFolha"] == ["Folha normal"]
    return {"content": [p] if p else [], "page": 0, "totalPages": 1 if p else 0}


RPM = [
    (r"/api/transparencia/competencias", [
        {"competencia": "12/2026", "tipo": "Décimo terceiro"}, {"competencia": "10/2026", "tipo": "Folha normal"},
        {"competencia": "09/2026", "tipo": "Folha normal"}, {"competencia": "09/2026", "tipo": "Folha normal (complementar)"}]),
    (r"/api/transparencia/filtros", {"cargos": [{"id": 14, "descricao": "PREFEITO"},
                                                {"id": 3, "descricao": "MOTORISTA DO PREFEITO"}]}),
    (r"/api/transparencia/servidores", _rpm_servidores),
]


class Rpm(unittest.TestCase):
    def test_link_antigo_com_idcnpj(self):
        http = HttpFalso(cr2_com("http://www.rpmsolucoes.com.br/wc/transparenciarh.aspx?idCNPJ=05149083000107") + RPM)
        linhas, resumo = cr2.coletar(ORGAO, 12, http=http)
        self.assertEqual([(li.competencia, li.nome, li.bruto) for li in linhas],
                         [("2026-10", "ALEX", 12000.0), ("2026-09", "ALEX", 12000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertIn("cnpj=05149083000107", linhas[0].fonte)
        self.assertFalse(any("cargoId=3" in u for u in http.pedidos))

    def test_link_do_pntp_direto_na_rpm(self):
        orgao = {**ORGAO, "empresa": "outra:rpmsolucoes.com.br",
                 "link": "https://folha.rpmsolucoes.com.br/transparencia?cnpj=04876538000115&aba=servidores"}
        http = HttpFalso(RPM)
        linhas, resumo = cr2.coletar(orgao, 12, http=http)
        self.assertEqual([(li.competencia, li.nome) for li in linhas], [("2026-10", "ALEX"), ("2026-09", "ALEX")])
        self.assertEqual({li.empresa for li in linhas}, {"outra:rpmsolucoes.com.br"})
        self.assertIn("cnpj=04876538000115", resumo["consulta"])
        self.assertFalse(any("portalcr2" in u for u in http.pedidos))
        self.assertIn("outra:rpmsolucoes.com.br", cr2.EMPRESAS)


GT_PAGINA = """<html><form><select id="tipo_cargo" name="tipo_cargo" class="form-control">
<option value="">SELECIONE O CARGO</option>
<option  value="7">ASSESSOR PARLAMENTAR</option>
<option  value="2">VEREADOR</option></select></form>
<a href="/150013102/foff/listar-por/funcionariosresumo/202501">2025</a>
<a href="/150013102/foff/listar-por/funcionariosresumo/202601">2026</a>
<a href="/150013102/foff/listar-por/funcionariosresumo/202602">Fev</a>
<a href="/150013102/foff/listar-por/funcionariosresumo/202613">13</a>
<table><thead><tr><th></th><th>Matr&iacute;cula</th><th>Nome</th><th>CPF</th><th>Vínculo</th><th>Cargo</th>
<th>Situação</th><th>Remuneração Bruta</th><th>Descontos</th><th>Líquido</th></tr></thead><tbody>
<!-- <tr><td class="details-control"></td><td>comentado</td></tr> -->
{linhas}</tbody></table></html>"""
GT_LINHA = """<tr><td class="details-control"><div class="hide"><div>CPF: 635.XXX.XXX-34</div></div></td>
<td class="text-right">0000027</td><td>{nome}</td><td>635.XXX.XXX-34</td><td>1-AGENTE POLITICO</td><td>2-VEREADOR</td>
<td>ATIVO</td><td class="text-right">R$ 6.752,59</td><td>R$ 6.164,18</td><td>R$ 588,41</td></tr>"""


def _gt(url):
    m = re.search(r"funcionariosresumo/(\d{6})", url)
    if m and m.group(1) == "202501":
        pag = GT_PAGINA.replace("202601", "202512").replace("202602", "202511")
    else:
        pag = GT_PAGINA
    linhas = GT_LINHA.format(nome="DATIVO " + (m.group(1) if m else "")) if "tipo_cargo=2" in url else ""
    return pag.replace("{linhas}", linhas)


class GovernoTransparente(unittest.TestCase):
    def test_meses_de_dois_anos_e_filtro_por_cargo(self):
        http = HttpFalso(cr2_com("https://folha.governotransparente.com.br/150013102/foff/listar-por/funcionarios/")
                         + [(r"governotransparente", _gt)])
        linhas, resumo = cr2.coletar({**ORGAO, "orgao": "camara"}, 3, http=http)
        self.assertEqual([li.competencia for li in linhas], ["2026-02", "2026-01", "2025-12"])
        li = linhas[0]
        self.assertEqual((li.nome, li.cargo, li.mandato, li.bruto, li.liquido, li.situacao),
                         ("DATIVO 202602", "VEREADOR", "vereador", 6752.59, 588.41, "ATIVO"))
        self.assertNotIn("XXX", json.dumps([vars(x) for x in linhas]))
        self.assertFalse(any("tipo_cargo=7" in u for u in http.pedidos))
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertTrue(li.fonte.endswith("/funcionariosresumo/202602"))
        # nunca a página inteira (sem filtro ela traz todos os servidores): ou filtra o cargo ou um nome que não existe
        gt = [u for u in http.pedidos if "governotransparente" in u]
        self.assertTrue(gt and all("tipo_cargo=" in u or "nome=" in u for u in gt))


class Mandato(unittest.TestCase):
    def test_codigo_antes_do_cargo(self):
        casos = {"51-VEREADOR": "vereador", "PMA-PREFEITO -PREFEITO MUNICIPAL": "prefeito",
                 "PMA-VICE-PREF-VICE-PREFEITO": "vice-prefeito", "2-VEREADOR": "vereador",
                 "10 - VEREADOR": "vereador", "14 - PREFEITO MUNICIPAL": "prefeito", "15 - VICE-PREFEITO": "vice-prefeito",
                 "6 - PRESIDENTE DA CAMARA": "vereador",
                 "VEREADOR - 1° SECRETARIO": "vereador", "PREFEITO": "prefeito"}
        for cargo, esperado in casos.items():
            self.assertEqual(cr2.mandato(cargo), esperado, cargo)
        for cargo in ["PMA-CC-CGB-01-CHEFE DE GABINETE DO PREFE", "AUX-VEREADOR", "SUB-PREFEITO", "EX-PREFEITO", "172-ASSESSOR DA PRESIDENCIA",
                      "PMM/DAS-1 CHEFE DE GABINETE PREFEITO", "ASSESSOR P PARLAMENTAR 7 - INT"]:
            self.assertIsNone(cr2.mandato(cargo), cargo)


class Destinos(unittest.TestCase):
    def test_destino_sem_robo_vira_sem_consulta(self):
        http = HttpFalso(cr2_com("https://folha.semrobo.example/transparencia/FP?cliente=733"))
        with self.assertRaises(SemConsulta) as e:
            cr2.coletar(ORGAO, 12, http=http)
        self.assertIn("folha.semrobo.example", str(e.exception))

    def test_tenta_o_link_mais_velho_quando_o_novo_nao_tem_robo(self):
        http = HttpFalso(cr2_com("https://folha.semrobo.example/transparencia/FP?cliente=733",
                                 "http://rpmsolucoes.com.br/wc/transparenciarh.aspx?idCNPJ=05149083000107") + RPM)
        linhas, resumo = cr2.coletar(ORGAO, 1, http=http)
        self.assertEqual(len(linhas), 1)
        self.assertIn("rpmsolucoes", resumo["consulta"])

    def test_link_fora_da_cr2(self):
        with self.assertRaises(SemConsulta):
            cr2.coletar({**ORGAO, "link": "https://www.goianesiadopara.pa.leg.br/x"}, 12, http=HttpFalso([]))

    def test_portal_fora_do_ar_vira_erro(self):
        http = HttpFalso(cr2_com("http://rpmsolucoes.com.br/wc/transparenciarh.aspx?idCNPJ=05149083000107")
                         + [(r"rpmsolucoes", (503, b"fora"))])
        with self.assertRaises(ConnectionError):
            cr2.coletar(ORGAO, 12, http=http)



SITE_WP = """<html><body><a href="https://www.facebook.com/prefeitura">fb</a>
<a href="https://cidade.cr2.site/despesas-com-pessoal/estagiarios/">Estagiários</a>
<h2>Folha de Pagamento</h2><a href="{folha}" target="_blank">Clique aqui para visualizar</a>
<a href="https://www.portalcr2.com.br/leis-e-atos/leis-cidade">Leis</a>
<a href="https://cr2.co/sites-para-prefeituras/">Desenvolvido por CR2</a></body></html>"""


class RoboFalso:
    """Um robô de outra empresa (ex.: Fiorilli): devolve uma linha pronta e guarda o link recebido."""

    def __init__(self):
        self.links = []

    def coletar(self, orgao, meses):
        from orcamento_pipeline.folha_municipal.comum import Linha
        self.links.append(orgao["link"])
        li = Linha(ibge=None, uf=orgao["uf"], municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="fiorilli",
                   mandato="prefeito", nome="FULANO", cargo="PREFEITO", competencia="2026-11", bruto=15000.0,
                   liquido=11000.0, situacao="", fonte=orgao["link"], coletado_em="2026-12-05")
        return [li], {"consulta": "x", "ultimo_mes": "2026-11", "meses_publicados": 1, "cargos": "PREFEITO"}


class SitesWordPress(unittest.TestCase):
    ORGAO = {**ORGAO, "empresa": "outra:cr2.site",
             "link": "https://cidade.cr2.site/portal-da-transparencia/despesas-com-pessoal/"}

    def setUp(self):
        self.antes, self.robo = cr2._ROBOS, RoboFalso()
        cr2._ROBOS = {"fiorilli": self.robo}

    def tearDown(self):
        cr2._ROBOS = self.antes

    def test_site_aponta_para_a_pagina_da_cr2(self):
        site = SITE_WP.replace("{folha}", "https://www.portalcr2.com.br/relacao-remuneracao/relacao-nominal-remuneracao-moju")
        http = HttpFalso([(r"cidade\.cr2\.site", site)]
                         + cr2_com("http://rpmsolucoes.com.br/wc/transparenciarh.aspx?idCNPJ=05149083000107") + RPM)
        linhas, resumo = cr2.coletar(self.ORGAO, 1, http=http)
        self.assertEqual([(li.nome, li.empresa) for li in linhas], [("ALEX", "outra:cr2.site")])
        self.assertIn("rpmsolucoes", resumo["consulta"])
        self.assertFalse(any("leis-e-atos" in u or "facebook" in u for u in http.pedidos))

    def test_site_aponta_para_empresa_com_robo_proprio(self):
        folha = "http://177.190.74.214:8079/transparencia/?AcessoIndividual=LnkServidores"
        http = HttpFalso([(r"cidade\.cr2\.site", SITE_WP.replace("{folha}", folha))])
        linhas, resumo = cr2.coletar(self.ORGAO, 12, http=http)
        self.assertEqual(self.robo.links, [folha])
        self.assertEqual([(li.nome, li.empresa) for li in linhas], [("FULANO", "outra:cr2.site")])
        self.assertEqual(resumo["consulta"], folha)

    def test_destino_vazio_tenta_o_proximo_link(self):
        """Camaragibe/PE: a página da CR2 tem primeiro o Município Online do "funcamara" (sem mês nenhum) e depois
        o da prefeitura; o vazio não pode encerrar a coleta."""
        vazio = "https://www.municipioonline.com.br/pe/funcamara/camaragibe/cidadao/servidor"
        folha = "https://www.municipioonline.com.br/pe/prefeitura/camaragibe/cidadao/servidor"

        class Robo(RoboFalso):
            def coletar(self, orgao, meses):
                if orgao["link"] == vazio:
                    self.links.append(vazio)
                    return [], {"consulta": vazio, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
                return super().coletar(orgao, meses)

        robo = Robo()
        cr2._ROBOS = {"outra:municipioonline.com.br": robo}
        linhas, resumo = cr2.coletar(ORGAO, 12, http=HttpFalso(cr2_com(vazio, folha)))
        self.assertEqual(robo.links, [vazio, folha])
        self.assertEqual([li.nome for li in linhas], ["FULANO"])
        self.assertEqual(resumo["consulta"], folha)

    def test_site_sem_robo_para_o_destino(self):
        http = HttpFalso([(r"cidade\.cr2\.site", SITE_WP.replace("{folha}", "https://kalana.com.br/transparencia/1/servidores"))])
        with self.assertRaises(SemConsulta) as e:
            cr2.coletar(self.ORGAO, 12, http=http)
        self.assertIn("kalana.com.br", str(e.exception))


if __name__ == "__main__":
    unittest.main()
