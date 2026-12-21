"""Robôs pequenos (um portal ou poucos órgãos) e as partes comuns deles (_mensal, _tabela), sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import (
    _mensal, abaco, acessoinformacao, alztecnologia, breubranco, camaradsl, cmcruzdasalmas, cmpinhao, comtransparencia,
    contasabertas, drhtransparencia, eddydata, eportalservidor, mdinfor, mossoro, pelotas, portaldatransparenciainfo,
    portallegislativo, portalpublicom, portaltransp, rhsys, semconsulta, sigop, sistemasalfa, tecnosolutions,
    transparenciagov, transparenciapublica, tudotransparente)


class Hoje(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


def orgao(orgao="prefeitura", link="", municipio="Cidade", uf="XX"):
    return {"uf": uf, "municipio": municipio, "orgao": orgao, "ibge": "1234567", "link": link, "empresa": ""}


class SessaoFalsa:
    """Responde pela primeira chave (trecho da URL) que aparece na URL pedida."""

    def __init__(self, respostas: dict):
        self.respostas, self.pedidos = respostas, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        for trecho, r in self.respostas.items():
            if trecho in url:
                r = r(url, form) if callable(r) else r
                return 200, "text/html", r.encode() if isinstance(r, str) else r
        return 404, "", b""

    def texto(self, url, form=None, **kw):
        st, _, corpo = self.pedir(url, form, **kw)
        if st >= 400:
            raise ConnectionError(url)
        return corpo.decode()


@mock.patch.object(_mensal, "date", Hoje)
class TestMensal(unittest.TestCase):
    def test_num(self):
        self.assertEqual([_mensal.num(x) for x in ("R$ 1.234,56", "1234.56", "4097,5", "1.000", 32718.4, "", None)],
                         [1234.56, 1234.56, 4097.5, 1000.0, 32718.4, None, None])

    def test_percorrer_so_eleitos_do_orgao_e_para_nos_vazios(self):
        pedidos = []

        def buscar(ano, mes):
            pedidos.append((ano, mes))
            if (ano, mes) in ((2026, 11), (2026, 10)):
                return [{"nome": "ANA", "cargo": "PREFEITA MUNICIPAL", "bruto": "20.000,00", "liquido": "15.000,00"},
                        {"nome": "BIA", "cargo": "VEREADORA", "bruto": "9.000,00"},
                        {"nome": "CAIO", "cargo": "SECRETARIO DO PREFEITO", "bruto": "5.000,00"}]
            return []

        linhas, resumo = _mensal.percorrer(orgao(), "x", "http://fonte", 12, buscar)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto) for x in linhas],
                         [("2026-11", "prefeito", "ANA", 20000.0), ("2026-10", "prefeito", "ANA", 20000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertIn("2 linhas de mandato do outro órgão", resumo["consulta"])
        self.assertEqual(len(pedidos), 1 + 2 + _mensal.MESES_VAZIOS)   # dezembro vazio, 2 publicados, 6 vazios

    def test_percorrer_sem_folha(self):
        with self.assertRaises(SemConsulta):
            _mensal.percorrer(orgao(), "x", "http://fonte", 12, lambda a, m: [])


@mock.patch.object(_mensal, "date", Hoje)
class TestJsonDoMes(unittest.TestCase):
    def test_transparenciapublica(self):
        corpo = json.dumps({"data": [
            {"nome": "DEBORA", "cargo": "PREFEITO (A) MUNICIPAL", "regime": "Estatutário", "provento": 32718.4,
             "liquido": 23965.36},
            {"nome": "JOSE", "cargo": "VICE-PREFEITO(A)", "regime": "Agente Político", "provento": 23032.72,
             "liquido": 16891.1}]})
        s = SessaoFalsa({"mes=11&ano=2026": corpo, "careegafolha": json.dumps({"data": []})})
        linhas, r = transparenciapublica.coletar(orgao(), 12, s)
        self.assertEqual([(x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", 32718.4, 23965.36), ("vice-prefeito", 23032.72, 16891.1)])
        self.assertEqual(r["ultimo_mes"], "2026-11")

    def test_cmcruzdasalmas_e_cmpinhao(self):
        cruz = cmcruzdasalmas.por_mes([{"competencia_ano": 2026, "competencia_mes": 11, "nome": "A", "cargo": "VEREADOR",
                                        "remuneracao_bruta": 20864.79, "remuneracao_liquida": 17635.4, "status": "Ativo"}])
        self.assertEqual(cruz[(2026, 11)][0]["bruto"], 20864.79)
        pinhao = cmpinhao.por_mes({"items": [{"nomeServidor": "B", "cargoServidor": "Vereador", "valorBruto": "8.553,42",
                                              "valorLiquido": "6.393,61", "mesExercicio": "11/2026"}]})
        self.assertEqual(pinhao[(2026, 11)][0]["liquido"], "6.393,61")
        with self.assertRaises(SemConsulta):
            cmpinhao.coletar(orgao("prefeitura"), 12, SessaoFalsa({}))

    def test_mossoro_nao_copia_o_cpf(self):
        pagina = "<script>var registros = " + json.dumps([
            {"CPF": "00000000000", "NOME": "MARCOS", "CARGO": "PREFEITO", "FUNCAO": "PREFEITO", "FOLHA": "MENSAL",
             "PROVENTOS": "34774.64", "TOTAL_LIQUIDO": "25403.99", "SITUACAO": "ATIVO"},
            {"CPF": "00000000000", "NOME": "MARCOS", "CARGO": "PREFEITO", "FOLHA": "13 SALARIO", "PROVENTOS": "1"}]) + ";</script>"
        regs = mossoro.registros(pagina)
        self.assertEqual(regs, [{"nome": "MARCOS", "cargo": "PREFEITO", "bruto": "34774.64", "liquido": "25403.99",
                                 "situacao": "ATIVO"}])
        self.assertNotIn("CPF", json.dumps(regs))

    def test_tecnosolutions_liquido_e_vantagens_menos_descontos(self):
        regs = tecnosolutions.ler(json.dumps([{"nome": "N", "cargo": "PREFEITO", "vinculo": "Eletivo",
                                               "totalVantagens": 20000.0, "totalDescontos": 11707.61}]).encode())
        self.assertEqual((regs[0]["bruto"], regs[0]["liquido"]), (20000.0, 8292.39))
        self.assertEqual(tecnosolutions.raiz("https://www.tecnosolutions.inf.br/transparencia/caetes/prefeitura/remuneracao.faces"),
                         "https://www.tecnosolutions.inf.br/transparencia/caetes/prefeitura/")

    def test_transparenciagov_mesa_da_camara(self):
        pagina = "<script>var mydata = " + json.dumps([
            {"servidor": "A", "cargo": "1SECRETARIO", "vinculo": "Eletivo", "SALARIO_BRUTO": "R$ 9500,00", "LIQUIDO": "R$ 1,00"},
            {"servidor": "B", "cargo": "ASSESSOR PARLAMENTAR", "vinculo": "Cargo Comissionado", "SALARIO_BRUTO": "R$ 1,00"}
        ]) + ";\nvar outra = 1;</script>"
        regs = transparenciagov.ler(pagina, camara=True)
        self.assertEqual([r["cargo"] for r in regs], ["VEREADOR (1SECRETARIO)", "ASSESSOR PARLAMENTAR"])

    def test_eportalservidor(self):
        self.assertEqual(eportalservidor.cidade("https://e-portalservidor.com.br/portal/ubaira/gasto-pessoal/05-2026"), "ubaira")
        regs = eportalservidor.ler({"gastos": [{"nome": "U", "cargo": "PREFEITO", "total_proventos": "25600.00",
                                                 "total_descontos": "6743.35", "regime": "ELETIVO"}]})
        self.assertEqual((regs[0]["bruto"], regs[0]["liquido"]), (25600.0, 18856.65))

    def test_sistemasalfa_competencia_e_cargo_eletivo(self):
        self.assertEqual([sistemasalfa.competencia(x) for x in ("9/2026", "2026-3", "x")], [(2026, 9), (2026, 3), None])
        pagina = '<div id="app" data-page="{&quot;version&quot;:&quot;v1&quot;}"></div>'
        itens = {"data": [{"nome": "TIAGO", "cargo": "PREFEITO", "referencia": "8/2026", "valor_bruto": "10000.00",
                           "valor_liquido": "7546.00"},
                          {"nome": "TIAGO", "cargo": "ELETIVO", "referencia": "2026-7", "valor_bruto": "10000.00",
                           "valor_liquido": "7546.00"}], "next_page_url": None}
        s = SessaoFalsa({"busca=": json.dumps({"props": {"items": itens}}), "/servidores": pagina})
        linhas, r = sistemasalfa.coletar(orgao(link="https://piranhas.sistemasalfa.com.br/servidores"), 12, s)
        self.assertEqual([(x.competencia, x.cargo) for x in linhas], [("2026-08", "PREFEITO"), ("2026-07", "PREFEITO")])


@mock.patch.object(_mensal, "date", Hoje)
class TestTabelas(unittest.TestCase):
    def test_acessoinformacao_pula_o_bloco_com_cpf_e_confere_o_mes(self):
        pagina = ("<table><tbody><tr><td><button onclick=\"x('.show-details_0')\"></button></td><td>MANUELA</td>"
                  "<td>VICE-PREFEITO(A)</td><td>GABINETE</td><td>Out/2026</td><td>R$ 13.500,00</td><td>R$ 988,07</td>"
                  "<td>R$ 9.979,88</td></tr><tr class=\"show-details_0 hidden\"><td colspan=\"9\"><strong>CPF: </strong>"
                  "########500</td></tr></tbody></table>")
        self.assertEqual(acessoinformacao.ler(pagina), [{"nome": "MANUELA", "cargo": "VICE-PREFEITO(A)",
                                                         "bruto": "R$ 13.500,00", "liquido": "R$ 9.979,88",
                                                         "ref": "Out/2026"}])
        self.assertEqual(acessoinformacao.base("https://www.acessoinformacao.com.br/ba/jacobina/folha-de-pessoal/"),
                         "https://www.acessoinformacao.com.br/ba/jacobina")
        self.assertEqual(acessoinformacao.base("https://camaramacajuba.ba.gov.br/folha-de-pessoal"),
                         "https://camaramacajuba.ba.gov.br")   # o mesmo WordPress no domínio do órgão
        s = SessaoFalsa({"mes_referencia%5D=10": pagina, "data.php": pagina.replace("Out/2026", "Out/2026")})
        linhas, r = acessoinformacao.coletar(orgao(link="https://acessoinformacao.org.br/ba/x/folha"), 12, s)
        self.assertEqual([x.competencia for x in linhas], ["2026-10"])   # os outros meses devolvem outubro: ficam fora

    def test_alztecnologia(self):
        pagina = ("<table><thead><tr><th>Nome</th></tr></thead><tbody><tr><td>FLAVIO</td><td>ATIVO</td><td>1-1</td>"
                  "<td>PREFEITO MUNICIPAL</td><td>PREFEITO MUNICIPAL</td><td>GOVERNO</td><td>R$ 34.774,64</td>"
                  "<td>R$ 17.508,27</td><td>40</td><td>02/04/2026</td><td></td></tr><tr><td>X</td><td>ATIVO</td>"
                  "<td>2</td><td>MOTORISTA</td><td>MOTORISTA</td><td>G</td><td>1</td><td>1</td><td>40</td><td></td>"
                  "<td></td></tr></tbody></table>")
        self.assertEqual(alztecnologia.ler(pagina), [{"nome": "FLAVIO", "cargo": "PREFEITO MUNICIPAL",
                                                      "bruto": "R$ 34.774,64", "liquido": "R$ 17.508,27",
                                                      "situacao": "ATIVO"}])
        self.assertEqual(alztecnologia.ler(pagina.replace("PREFEITO MUNICIPAL", "GARI")), [{"nome": "", "cargo": ""}])

    def test_breubranco_cargo_embaixo_do_nome(self):
        tr = ("<tr><td>FLAVIO MEZZOMO<br><span>PREFEITO MUNICIPAL</span></td><td>19800.00</td><td>19800.00</td>"
              "<td>0</td><td>0</td><td>0</td><td>988.07</td><td>4264.55</td><td>5252.62</td><td>14547.38</td></tr>")
        self.assertEqual(breubranco.ler(tr), [{"nome": "FLAVIO MEZZOMO", "cargo": "PREFEITO MUNICIPAL",
                                               "bruto": "19800.00", "liquido": "14547.38"}])

    def test_sigop_mdinfor_portallegislativo_eddydata_portalpublicom(self):
        self.assertEqual(sigop.ler("<tbody><tr><td></td><td></td><td>***</td><td>JANES</td><td>01/01/2005</td>"
                                   "<td>N/A</td><td>Eletivos</td><td>40</td><td>FOPAG</td><td>VEREADOR(A)</td>"
                                   "<td>9.900,00</td><td>5.799,44</td><td>4.100,56</td></tr></tbody>")[0]["liquido"], "4.100,56")
        self.assertEqual(sigop.base("https://www.sigop.com.br/portal-cmrm/folha-pagamentos"),
                         "https://www.sigop.com.br/portal-cmrm/folha-pagamentos")
        # o mesmo sistema no domínio do órgão, sem a coluna "Data Exoneração"; a pessoa repetida conta uma vez
        self.assertEqual(sigop.base("https://www.pmsaraguaia.pa.gov.br/transparencia/folha-pagamentos?page=3"),
                         "https://www.pmsaraguaia.pa.gov.br/transparencia/folha-pagamentos")
        cab = "".join(f"<th>{t}</th>" for t in ("Detalhes", "", "CPF", "Nome", "Admissão", "Vínculo",
                                                "Carga horária semanal", "Lotação", "Cargo/Função",
                                                "Total de Proventos", "Total de Descontos", "Líquido"))
        vice = ("<tr><td></td><td></td><td>***</td><td>DANIEL</td><td>01/01/2025</td><td>AGENTE POLITICO</td><td></td>"
                "<td>GABINETE</td><td>VICE PREFEITO</td><td>15.000,00</td><td>3.932,62</td><td>11.067,38</td></tr>")
        self.assertEqual(sigop.ler(f"<table><thead><tr>{cab}</tr></thead><tbody>{vice}{vice}</tbody></table>"),
                         [{"nome": "DANIEL", "situacao": "AGENTE POLITICO", "cargo": "VICE PREFEITO",
                           "bruto": "15.000,00", "liquido": "11.067,38"}])
        md = mdinfor.ler("<tbody><tr><td>1</td><td>JOAO Prefeitura • Outubro/2026</td><td>PREFEITO / AGENTE POLITICO</td>"
                         "<td>22.000,00</td><td>0</td><td>0</td><td>22.000,00</td><td>1</td><td>1</td><td>0</td>"
                         "<td>15.281,98</td></tr></tbody>")
        self.assertEqual((md[0]["nome"], md[0]["cargo"], md[0]["bruto"]), ("JOAO", "PREFEITO", "22.000,00"))
        pl = portallegislativo.ler("<tr><td>ANDREIA</td><td>000121</td><td>VEREADOR(A)</td><td>SEDE</td>"
                                   "<td>10.432,39</td></tr>")
        self.assertEqual(pl, [{"nome": "ANDREIA", "cargo": "VEREADOR(A)", "bruto": "10.432,39", "liquido": None}])
        ed = eddydata.ler("<tbody><tr><td>ALEXANDRO SOUZA 01/01/2025</td><td>VEREADOR CORPO LEGISLATIVO</td>"
                          "<td>200 h/mês</td><td>FOLHA</td><td>R$ 4.000,00</td><td>R$ 368,58</td><td>R$ 3.631,42</td></tr>")
        self.assertEqual((ed[0]["nome"], ed[0]["bruto"], ed[0]["liquido"]), ("ALEXANDRO SOUZA", "R$ 4.000,00", "R$ 3.631,42"))
        pp = portalpublicom.ler("<tbody><tr><td>*****</td><td>BENEDITO</td><td>0101005 - VEREADOR</td><td>V</td>"
                                "<td>01/01/2021</td><td></td><td>150</td><td>R$ 13.200,00</td><td>R$ 7.342,35</td>"
                                "<td>R$ 5.857,65</td></tr><tr><td>ROZA</td><td>PREFEITO</td><td>L</td><td>01/02/2016</td>"
                                "<td></td><td>40</td><td>R$ 3.538,56</td><td>R$ 3.205,69</td></tr></tbody>")
        self.assertEqual([(x["nome"], x["cargo"], x["bruto"]) for x in pp],
                         [("BENEDITO", "VEREADOR", "R$ 13.200,00"), ("ROZA", "PREFEITO", "R$ 3.538,56")])

    def test_tudotransparente(self):
        lista = tudotransparente.lista('<tr><td>10/2026</td><td>2229</td><td><a href="/servidores/detalhes/2/2/2026/10">'
                                       'ANA</a></td><td>VEREADOR</td><td>***119***</td><td>CAMARA</td></tr>')
        self.assertEqual(lista, [{"nome": "ANA", "cargo": "VEREADOR", "detalhe": "/servidores/detalhes/2/2/2026/10"}])
        self.assertEqual(tudotransparente.valores("<p>ANA</p><th>Data</th><th>Valor bruto</th><th>Descontos</th>"
                                                  "<th>Valor líquido</th><td>10/2026</td><td>6.750,00</td>"
                                                  "<td>1.408,84</td><td>5.341,16</td>"), ("6.750,00", "5.341,16"))

    def test_portaltransp_prefeitura_e_camara(self):
        pref = portaltransp.historico("<tr><td>0087 – PREFEITO MUNICIPAL</td><td>ADM</td><td>24.208,93</td>"
                                      "<td>Novembro/2026</td></tr>")
        cam = portaltransp.historico("<tr><td>0002 &#8211; VEREADOR</td><td>LEG</td><td>11.145,60</td><td>3.505,34</td>"
                                     "<td>7.640,26</td><td>Novembro/2026</td></tr>")
        self.assertEqual(pref, [(2026, 11, "PREFEITO MUNICIPAL", None, "24.208,93")])
        self.assertEqual(cam, [(2026, 11, "VEREADOR", "11.145,60", "7.640,26")])
        self.assertEqual(portaltransp.codigo("https://portaltransp.com.br/remuneracao/servidores/?data=pjtb&valuable=2026"), "pjtb")

    def test_pelotas(self):
        pag = ('<option value="12085" data-ano="2026">Prefeitura - Novembro de 2026</option>'
               '<option value="12000" data-ano="2026">Prefeitura 13º - Novembro de 2026</option>')
        self.assertEqual(pelotas.referencias(pag), {(2026, 11): "12085"})
        card = ('<article class="salario-card"><h2><a class="x" href="https://t/salarios-extrato-vencimento/12085/5">'
                ' FERNANDO </a></h2><strong>Cargo</strong> <span>Prefeito</span></article>')
        self.assertEqual(pelotas.cartoes(card), [{"nome": "FERNANDO", "cargo": "Prefeito",
                                                  "extrato": "https://t/salarios-extrato-vencimento/12085/5"}])
        self.assertEqual(pelotas.totais("TOTAL BRUTO: <b>30.275,23</b> TOTAL LÍQUIDO: 22.141,91"),
                         ("30.275,23", "22.141,91"))

    def test_drhtransparencia_e_alpercata_e_comtransparencia(self):
        t = ("Nome: CLAUDIONOR COSTA Vínculo: AGENTES POLÍTICOS Cargo/Função: PREFEITO U.O.: Unidade : GAB "
             "Admissão: 01/01/2025 CH. Semanal: 40 Dias Trab.: 30 35.200,00 35.200,00 9.473,92 25.726,08 Ativo")
        self.assertEqual(drhtransparencia.ler(t), [{"nome": "CLAUDIONOR COSTA", "cargo": "PREFEITO", "bruto": "35.200,00",
                                                    "liquido": "25.726,08", "situacao": "AGENTES POLÍTICOS"}])
        al = portaldatransparenciainfo.ler("<tbody><tr><td>1</td><td>RAFAEL</td><td>PREFEITO MUNICIPAL</td><td>L</td>"
                                           "<td>AGENTES</td><td>R$ 8559,67</td><td>10/2026</td></tr></tbody>")
        self.assertEqual(al[(2026, 10)][0]["bruto"], "R$ 8559,67")
        csv = "﻿ID;Matricula;Servidor;Cargo;Vinculo;Rendimentos;Descontos;Liquido;Ano;Mes\n1;2;OSORIO;PREFEITO(A) MUNICIPAL;" \
              "ELETIVO;15000.00;3932.62;11067.38;2026;11\n"
        self.assertEqual(comtransparencia.ler(csv.encode())[(2026, 11)][0]["liquido"], "11067.38")

    def test_camaradsl_lista_e_detalhe_por_vereador(self):
        lista = ('<table><tbody><tr><th><a href="detalhes-folha-servidor.php?matricula=111&ano=2026">ver</a></th>'
                 '<td>Ana Lima</td><td>Sala dos Vereadores</td><td>Vereador</td><td>Ativo</td></tr></tbody></table>')
        det = ('<table><tbody><tr><td>Maio</td><td>R$ 4.587,44</td><td>R$ 1.893,71</td><td>R$ 2.693,73</td></tr>'
               '<tr><td>Junho</td><td>R$ 4.587,44</td><td>R$ 1.893,71</td><td>R$ 2.693,73</td></tr></tbody></table>')
        s = SessaoFalsa({"ano=2026": lambda u, f: det if "matricula=111" in u else lista,
                         "ano=2025": "<table></table>"})
        linhas, resumo = camaradsl.coletar(orgao("camara"), 12, s)
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-06", "Ana Lima", 4587.44, 2693.73), ("2026-05", "Ana Lima", 4587.44, 2693.73)])
        self.assertEqual(resumo["ultimo_mes"], "2026-06")
        self.assertEqual(sum("matricula=111&ano=2026" in u for u, _ in s.pedidos), 1)


@mock.patch.object(_mensal, "date", Hoje)
class TestApis(unittest.TestCase):
    def test_rhsys(self):
        self.assertEqual(rhsys.base("http://admrh.pmsap.thema.cloud:9090/rhsysportaltransp/#!/relacaoservidoresmes"),
                         "http://admrh.pmsap.thema.cloud:9090/rhsysportaltransp/")
        self.assertEqual(rhsys.bruto_liquido({"vlrendimentoliquido": "18586.09", "vldeducoesobrigatorias": "6477.87",
                                              "vldeducoesteto": "0"}), (25063.96, 18586.09))
        # Câmara de Caxias do Sul: sem as colunas de deduções, com "Total Créditos"
        self.assertEqual(rhsys.bruto_liquido({"vlrendimentoliquido": "14166.3", "vltotalcreditos": "17822.09",
                                              "vltotaldebitos": "3655.79"}), (17822.09, 14166.3))
        R = {"check-config": json.dumps({"exigeCaptcha": "N"}),
             "lov/referencia": json.dumps({"dados": [{"codigo": "2026-11-01T03:00:00Z[UTC]", "descricao": "11/2026"}]}),
             "lov/cargo": json.dumps({"dados": [{"codigo": 1, "descricao": "VEREADOR"},
                                                {"codigo": 2, "descricao": "ASSESSOR DE VEREADOR"}]}),
             "relacaoservidores/folha": json.dumps({"dados": {"valoresColunas": {"vlrendimentoliquido": "100",
                                                                                 "vldeducoesobrigatorias": "50"}}}),
             "relacaoservidores?": json.dumps({"count": 1, "dados": [{"matricula": 9, "nmfuncionario": "9 - ANA",
                                                                      "nmcargo": "VEREADOR", "nmvinculo": "Eletivo"}]}),
             "rhsysportaltransp/": "<html></html>"}
        s = SessaoFalsa(R)
        linhas, r = rhsys.coletar(orgao("camara", "https://x.admrh.inf.br/rhsysportaltransp/#!/x"), 12,
                                  rhsys.Portal("https://x.admrh.inf.br/rhsysportaltransp/", s))
        self.assertEqual([(x.competencia, x.nome, x.bruto, x.liquido) for x in linhas], [("2026-11", "ANA", 150.0, 100.0)])
        self.assertFalse(any("cargo=2" in u for u, _ in s.pedidos))   # o assessor não foi pedido

    def test_rhsys_cargo_duplo_pelo_nome(self):
        # Prefeitura de Rio Grande: prefeita e vice no mesmo cargo "PREFEITO/VICE-PREFEITO"
        eleitos = [("VICE-PREFEITO", "PAULO RENATO"), ("PREFEITO", "DARLENE PEREIRA"), ("VEREADOR", "ANA")]
        self.assertEqual(rhsys.cargo_pelo_nome("PREFEITO/VICE-PREFEITO", "Darlene Pereira", eleitos),
                         "PREFEITO (pelo nome, TSE 2024)")
        self.assertEqual(rhsys.cargo_pelo_nome("PREFEITO/VICE-PREFEITO", "PAULO RENATO", eleitos),
                         "VICE-PREFEITO (pelo nome, TSE 2024)")
        self.assertIsNone(rhsys.cargo_pelo_nome("PREFEITO/VICE-PREFEITO", "OUTRO", eleitos))
        self.assertEqual(rhsys.cargo_pelo_nome("VEREADOR", "OUTRO", eleitos), "VEREADOR")
        self.assertEqual(rhsys.cargo_pelo_nome("PREFEITO MUNICIPAL", "OUTRO", eleitos), "PREFEITO MUNICIPAL")

    def test_rhsys_tls_como_o_urllib(self):
        # Passo Fundo: o WAF responde 403 a um ClientHello sem a autenticação pós-handshake
        self.assertTrue(rhsys.TLS.post_handshake_auth)

    def test_rhsys_com_captcha(self):
        s = SessaoFalsa({"check-config": json.dumps({"exigeCaptcha": "S"}), "rhsysportaltransp/": "<html></html>"})
        with self.assertRaisesRegex(SemConsulta, "captcha"):
            rhsys.coletar(orgao("camara"), 12, rhsys.Portal("https://x/rhsysportaltransp/", s))

    def test_abaco(self):
        self.assertEqual(abaco.base("https://spdiacam.abaco.com.br/transparencia/#/servidores/servidores"),
                         "https://spdiacam.abaco.com.br/transparencia/")
        self.assertEqual(abaco.valores({"SDTServidorValor_2": [
            {"ServidorValorDescricao_2": "BRUTO", "ServidorValorValor_2": "19.803,83"},
            {"ServidorValorDescricao_2": "LÍQUIDO", "ServidorValorValor_2": "14.550,16"}]}), ("19.803,83", "14.550,16"))

    def test_contasabertas(self):
        R = {"lista-de-servidores": json.dumps({"results": [
                {"matricula": 68, "nome": "ALAECIO", "cargo": {"descricao": "VEREADOR"}},
                {"matricula": 5, "nome": "X", "cargo": {"descricao": "CONTADOR"}}]}),
             "folha-de-pagamento/index.php?anoReferencia=2026&matriculaServidor=68": json.dumps({"results": [
                {"mes": {"codigo": 10}, "proventos": {"salario": "6000.00"}, "liquido": "5025.53"}]}),
             "folha-de-pagamento": json.dumps({"results": []}), "entidade/": "<html></html>"}
        s = SessaoFalsa(R)
        linhas, r = contasabertas.coletar(orgao("camara", "https://contasabertas.inf.br/entidade/cm-x/servidores/"), 12, s,
                                          hoje=Hoje.today())
        self.assertEqual([(x.competencia, x.bruto, x.liquido) for x in linhas], [("2026-10", 6000.0, 5025.53)])
        self.assertFalse(any("matriculaServidor=5" in u for u, _ in s.pedidos))


class TestSemConsulta(unittest.TestCase):
    def test_motivo_da_correcao(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "correcoes.csv"
            arq.write_text("ibge,uf,municipio,orgao,empresa,link,motivo,data\n"
                           "1234567,XX,Cidade,camara,sem-consulta,http://x,só PDF,2026-12-05\n", encoding="utf-8")
            self.assertEqual(semconsulta.motivo(orgao("camara"), arq), "só PDF")
            self.assertEqual(semconsulta.motivo(orgao("prefeitura"), arq), "")
            with arq.open("a", encoding="utf-8") as f:   # vale a última correção do órgão, como no mapa
                f.write("1234567,XX,Cidade,camara,sem-consulta,http://x,responde 406,2026-12-06\n")
            self.assertEqual(semconsulta.motivo(orgao("camara"), arq), "responde 406")
        with self.assertRaises(SemConsulta):
            semconsulta.coletar(orgao("camara"), 12)


if __name__ == "__main__":
    unittest.main()
