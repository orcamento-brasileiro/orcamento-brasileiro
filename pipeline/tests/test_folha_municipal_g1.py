"""Testes dos robôs pequenos do lote G1, sem rede: `_g1_juntar`, `dcsite`, `transparenciatab` e os leitores do
`sitesg1` (escolha do leitor pelo endereço, colunas lidas, CPF e cadastro fora, mês conferido).

    uv run -q python -m unittest tests.test_folha_municipal_g1
"""

from __future__ import annotations

import io
import json
import unittest
import zipfile
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import _g1_juntar as gj
from orcamento_pipeline.folha_municipal.robos import dcsite, sitesg1, transparenciatab

PREF = {"ibge": "2104628", "uf": "MA", "municipio": "Governador Luiz Rocha", "orgao": "prefeitura",
        "link": "https://governadorluizrocha.ma.gov.br/transparencia/folha"}
CAMARA = {"ibge": "2106904", "uf": "MA", "municipio": "Monção", "orgao": "camara",
          "link": "https://cmmoncao.ma.gov.br/transparencia/folhapagamento"}


class Sessao:
    """Responde pelo primeiro trecho de endereço que casar (ou por uma função); guarda os pedidos."""

    def __init__(self, respostas: dict):
        self.respostas, self.pedidos = respostas, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        for trecho, resposta in self.respostas.items():
            if trecho in url:
                if callable(resposta):
                    resposta = resposta(url, form)
                if isinstance(resposta, tuple):
                    return resposta
                corpo = resposta if isinstance(resposta, bytes) else resposta.encode()
                return 200, "text/html", corpo
        return 404, "text/html", b"<html>404</html>"

    def texto(self, url, form=None, **kw):
        return self.pedir(url, form)[2].decode()


class Http:
    def __init__(self, respostas: dict):
        self.respostas, self.urls = respostas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.urls.append(url)
        for trecho, resposta in self.respostas.items():
            if trecho in url:
                return 200, resposta.encode("utf-8")
        return 404, b""


class TesteJuntar(unittest.TestCase):
    def test_so_eleitos_do_orgao_nos_meses_mais_novos(self):
        regs = [
            {"competencia": (2026, 10), "nome": "FULANO", "cargo": "PREFEITO", "bruto": "18.000,00", "liquido": None},
            {"competencia": (2026, 9), "nome": "FULANO", "cargo": "PREFEITO", "bruto": 18000.0, "liquido": 1.0},
            {"competencia": (2026, 8), "nome": "FULANO", "cargo": "PREFEITO", "bruto": 18000.0, "liquido": 1.0},
            {"competencia": (2026, 10), "nome": "BELTRANO", "cargo": "VEREADOR", "bruto": 9.0, "liquido": 1.0},
            {"competencia": (2026, 10), "nome": "CICLANO", "cargo": "SECRETARIO", "bruto": 9.0, "liquido": 1.0},
            {"competencia": (2026, 10), "nome": "FULANO", "cargo": "PREFEITO", "bruto": "18.000,00", "liquido": None},
        ]
        out, resumo = gj.juntar(PREF, "x", "https://fonte", regs, 2, hoje=date(2026, 12, 6))
        self.assertEqual([(l.competencia, l.nome, l.bruto) for l in out],
                         [("2026-10", "FULANO", 18000.0), ("2026-09", "FULANO", 18000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("1 linhas de mandato do outro órgão", resumo["consulta"])

    def test_sem_eleitos_e_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            gj.juntar(PREF, "x", "f", [{"competencia": (2026, 1), "nome": "A", "cargo": "VIGIA"}], 12)


DC_PAGINA = ('<select name="cargo"><option value="">Todos</option><option value="7">VEREADOR</option>'
             '<option value="8">MOTORISTA</option></select>')
DC_CSV = ("﻿Competência;Matrícula;Servidor;CPF;Vínculo;Cargo;Tipo;Admissão;Proventos;Descontos;Líquido\n"
          "11/2026;1;FULANA;***.111.222-**;ELETIVO;VEREADOR;Mensal;01/01/2025;6.000,00;1.000,00;5.000,00\n"
          "11/2026;1;FULANA;***.111.222-**;ELETIVO;VEREADOR;13º Salário;01/01/2025;6.000,00;0,00;6.000,00\n"
          "10/2026;1;FULANA;***.111.222-**;ELETIVO;VEREADOR;Mensal;01/01/2025;6.000,00;1.000,00;5.000,00\n")


class TesteDcsite(unittest.TestCase):
    def test_base_no_dominio_do_orgao(self):
        o = {"link": "https://bomsucesso.pb.leg.br/transparenciafolha/index.php"}
        self.assertEqual(dcsite.base(o), "https://bomsucesso.pb.leg.br/transparenciafolha/")
        with self.assertRaises(SemConsulta):
            dcsite.base({"link": ""})

    def test_coleta_so_cargo_de_mandato_e_folha_mensal(self):
        http = Http({"export=csv": DC_CSV, "/transparenciafolha/": DC_PAGINA})
        orgao = CAMARA | {"link": "https://bomsucesso.pb.leg.br/transparenciafolha/"}
        out, resumo = dcsite.coletar(orgao, 12, http=http, hoje=date(2026, 12, 6))
        self.assertEqual([(l.competencia, l.bruto, l.liquido, l.situacao) for l in out],
                         [("2026-11", 6000.0, 5000.0, "ELETIVO"), ("2026-10", 6000.0, 5000.0, "ELETIVO")])
        self.assertTrue(any("cargo=7" in u for u in http.urls))
        self.assertFalse(any("cargo=8" in u for u in http.urls))
        self.assertNotIn("111.222", repr(out))


class TesteTransparenciatab(unittest.TestCase):
    def test_endereco(self):
        o = {"link": "https://www.joaquimpires.pi.leg.br/transparencia?tab=folha&id_repre=8&id_rep=8"}
        self.assertEqual(transparenciatab.endereco(o),
                         "https://www.joaquimpires.pi.leg.br/transparencia?tab=folha&id_repre=8&id_rep=8")
        with self.assertRaises(SemConsulta):
            transparenciatab.endereco({"link": "https://www.joaquimpires.pi.leg.br/transparencia"})

    def test_cargo_nao_informado_vem_do_tse(self):
        dados = {"dados": [{"servidor": "FULANO", "cargo": "Não informado", "lotacao": "CM VEREADORES",
                            "remuneracao_bruta": "5000.00", "remuneracao_liquida": "4000.00", "cpf": "123"},
                           {"servidor": "BELTRANO", "cargo": "Não informado", "remuneracao_bruta": "1.0"}]}
        ls = transparenciatab.linhas(dados, lambda n: "VEREADOR" if n == "FULANO" else "")
        self.assertEqual(ls[0]["cargo"], "VEREADOR")
        self.assertEqual(ls[1]["cargo"], "Não informado")
        self.assertNotIn("cpf", ls[0])


class TesteSitesg1Leitor(unittest.TestCase):
    def test_host_desconhecido_e_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            sitesg1.leitor({"link": "https://outro.site.gov.br/folha"})

    def test_escolhe_pelo_host_sem_www_e_pelo_caminho_do_datatables(self):
        ler, base = sitesg1.leitor({"link": "https://www.palmeiradosindios.al.leg.br/home/transparencia/"})
        self.assertIs(ler, sitesg1.palmeiradosindios)
        self.assertEqual(base, "https://www.palmeiradosindios.al.leg.br")
        ler, base = sitesg1.leitor({"link": "https://transparencia.x.al.gov.br/servidores/folhas/servidores/"})
        self.assertIs(ler, sitesg1.folhas_datatables)
        self.assertEqual(base, "https://transparencia.x.al.gov.br/servidores/folhas/servidores/")

    def test_leitores_extra_entram(self):
        self.assertIn("cml.pe.gov.br", sitesg1.LEITORES)


class TesteSitesg1Sites(unittest.TestCase):
    def test_governador_luiz_rocha_le_so_o_nome_em_negrito(self):
        pagina = ("<table><tr><th>Nome<br>CPF</th></tr><tr><td><strong>FULANO DE TAL</strong><br>***.123.456-**</td>"
                  "<td>ELETIVO<br>1</td><td>PREFEITO MUNICIPAL</td><td>GAB</td><td>10/2026</td><td>01/01/2025</td>"
                  "<td>R$ 18.000,00</td></tr></table>")
        ls = sitesg1.governadorluizrocha(Sessao({"folha?": pagina}), "https://g", 2026, 10, dict(PREF))
        self.assertEqual(ls, [{"nome": "FULANO DE TAL", "cargo": "PREFEITO MUNICIPAL", "bruto": "R$ 18.000,00",
                               "liquido": None, "situacao": "ELETIVO"}])

    def test_moncao_e_timbiras(self):
        corpo = json.dumps({"data": [{"nome": "FULANA", "cpf": "12345678901", "cargo": "VEREADOR",
                                      "valor_bruto": "6.500,00", "valor_liquido": "1.265,18", "unidade": "U"}]})
        s = Sessao({"getFolhas": corpo})
        ls = sitesg1.moncao(s, "https://cmmoncao.ma.gov.br", 2026, 10, {})
        self.assertEqual(ls[0]["bruto"], "6.500,00")
        self.assertNotIn("12345678901", repr(ls))
        self.assertIn("competencia=2026-10|1", s.pedidos[0][0])
        self.assertIs(sitesg1.LEITORES["camaratimbiras.ma.gov.br"], sitesg1.moncao)

    def test_sucupira_presidente_pelo_tse(self):
        csv_ = ("COMPETENCIA;CPF;NOME;VINCULO;CARGO;TIPO_FOLHA;SALARIO_BRUTO;SALARIO_LIQUIDO\n"
                "10/2026;11122233344;FULANO;ELETIVO;PRESIDENTE;MENSAL;9000,00;7000,00\n"
                "10/2026;11122233355;BELTRANO;ELETIVO;VEREADOR;13 SALARIO;9000,00;7000,00\n").encode("latin-1")
        s = Sessao({"out-2026.csv": (200, "text/csv", csv_)})
        with mock.patch.object(sitesg1, "cargo_tse", return_value=lambda n: "VEREADOR" if n == "FULANO" else ""):
            ls = sitesg1.sucupira(s, "https://c", 2026, 10, dict(CAMARA))
        self.assertEqual(ls, [{"nome": "FULANO", "cargo": "VEREADOR", "bruto": "9000,00", "liquido": "7000,00",
                               "situacao": "ELETIVO"}])

    def test_senadorsa_le_so_nome_do_cadastro(self):
        sim = "\n".join([
            "K050|x|x|0003293|x|x|x|FULANA DE TAL|11122233344|PIS|01011980|MAE",
            "K250|x|N|N|06|0601|0601012|0003293|082026|x|111250|00|333|PREFEITA MUNICIPAL|4|AGENTE POLÍTICO|001|"
            "22853|x|0|0|14011,93|15000|0|0|15000|333||200|14011,93|0|4904,18|40|ATIVO",
        ]).encode("latin-1")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("08 AGOSTO/AGOSTO 2026FOLHA NORMAL", sim)
            z.writestr("08 AGOSTO/AGOSTO 2026 FOLHA DECIMO TERCEIRO", b"K250|lixo")
        lista = json.dumps([{"titulo": "FOLHA DE PAGAMENTO - AGOSTO - 2026", "caminho_arquivo": "/api_uploads/a.zip"}])
        s = Sessao({"arquivos/54": lista, "/api_uploads/a.zip": (200, "application/zip", buf.getvalue())})
        o = {}
        ls = sitesg1.senadorsa(s, "https://senadorsa.ce.gov.br", 2026, 8, o)
        self.assertEqual(ls, [{"nome": "FULANA DE TAL", "cargo": "PREFEITA MUNICIPAL", "bruto": "15000",
                               "liquido": "14011,93", "situacao": "AGENTE POLÍTICO"}])
        self.assertNotIn("11122233344", repr(ls))
        self.assertEqual(sitesg1.senadorsa(s, "https://senadorsa.ce.gov.br", 2026, 9, o), [])

    def test_procede_api_sem_liquido_e_mes_conferido(self):
        corpo = json.dumps({"dados": [
            {"nome": "FULANA", "cargo_titulo": "Prefeita", "salario": "15900.00", "liquido": "0.00",
             "referencia": "2026-09-01T03:00:00.000Z"},
            {"nome": "OUTRO MES", "cargo_titulo": "Prefeita", "salario": "1.00", "liquido": "0.00",
             "referencia": "2026-10-01T03:00:00.000Z"}]})
        o = {"link": "https://apipref.procede.api.br/portal/servidores/iuiu"}
        s = Sessao({"/portal/servidores/iuiu?referencia=2026-09-01": corpo})
        ls = sitesg1.procede_api(s, "https://apipref.procede.api.br", 2026, 9, o)
        self.assertEqual(ls, [{"nome": "FULANA", "cargo": "Prefeita", "bruto": "15900.00", "liquido": None,
                               "situacao": ""}])

    def test_serrano_mes_fora_da_lista_volta_vazio(self):
        def pagina(marcado):
            return ('<select name="cargo"><option value="35-PREFEITO (A)">35-PREFEITO (A)</option>'
                    '<option value="9-VIGIA">9-VIGIA</option></select>'
                    f'<select name="mes_ano"><option value="1026" selected>{marcado}</option></select>'
                    '<table><tr><th>Matrícula</th><th>Nome</th><th>Cargo</th><th>Provento</th><th>Líquido</th></tr>'
                    '<tr><td>1</td><td>FULANO</td><td>35-PREFEITO (A)</td><td>R$ 18.000,00</td>'
                    '<td>R$ 13.242,38</td></tr></table>')
        s = Sessao({"mes_ano=1026": pagina("Outubro/26"), "mes_ano=1226": pagina("Outubro/26"),
                    "/servidores": pagina("Outubro/26")})
        o = {}
        ls = sitesg1.serrano(s, "https://serrano.ma.gov.br", 2026, 10, o)
        self.assertEqual(ls, [{"nome": "FULANO", "cargo": "PREFEITO (A)", "bruto": "R$ 18.000,00",
                               "liquido": "R$ 13.242,38"}])
        self.assertEqual(o["_cargos"], ["35-PREFEITO (A)"])
        self.assertEqual(sitesg1.serrano(s, "https://serrano.ma.gov.br", 2026, 12, o), [])

    def test_messias_bruto_zero_vira_liquido_mais_descontos(self):
        corpo = json.dumps([{"nome": "FULANO", "cargo": "PREFEITO", "bruto": 0, "descontos": 4207.62,
                             "liquido": 11792.38, "vinculo": "ELETIVO", "cpf": "111"}])
        ls = sitesg1.messias(Sessao({"base44.app": corpo}), "https://m", 2026, 10, {})
        self.assertEqual(ls[0]["bruto"], 16000.0)
        self.assertNotIn("cpf", ls[0])

    def test_major_isidoro_so_liquido(self):
        corpo = json.dumps({"data": [{"cpf": "***.1-**", "nome": "FULANO", "cargo": "PREFEITO   ",
                                      "valor_liquido": "R$ 15.879,93", "competencia": "10/2026/000"},
                                     {"nome": "FULANO", "cargo": "PREFEITO", "valor_liquido": "R$ 1,00",
                                      "competencia": "10/2026/013"}]})
        ls = sitesg1.majorisidoro(Sessao({"salarios-subsidios": corpo}), "https://f", 2026, 10, {})
        self.assertEqual(ls, [{"nome": "FULANO", "cargo": "PREFEITO", "bruto": None, "liquido": "R$ 15.879,93"}] * 2)

    def test_json_com_bom(self):
        corpo = "\ufeff" + json.dumps([{"nome": "FULANA", "cargo_funcao": "PREFEITO(A)", "valor": 1.0,
                                         "liquido": 0.5, "tipo_folha": "MENSAL"}])
        pagina = "<option value='abc-1.json'>FOLHA 09/2026</option>"
        s = Sessao({"/storage/folhas/abc-1.json": corpo.encode("utf-8"), "/folha": pagina})
        ls = sitesg1.wee(s, "https://igarapedomeio.ma.gov.br", 2026, 9, {})
        self.assertEqual(ls[0]["nome"], "FULANA")

    def test_por_coluna_pelo_cabecalho(self):
        pagina = ("<table><thead><tr><th>Código</th><th>Nome do servidor</th><th>Função / cargo</th>"
                  "<th>Bruto (R$)</th><th>Descontos</th><th>Líquido (R$)</th><th>Valor global</th></tr></thead>"
                  "<tbody><tr><td>1</td><td>FULANO</td><td>VEREADOR(A)</td><td>10.430,00</td><td>1,00</td>"
                  "<td>7.274,88</td></tr></tbody></table>")
        self.assertEqual(sitesg1._por_coluna(pagina, "NOME", "FUNÇÃO", "BRUTO", "LÍQUIDO"),
                         [{"nome": "FULANO", "cargo": "VEREADOR(A)", "bruto": "10.430,00", "liquido": "7.274,88"}])

    def test_site_parado_e_erro(self):
        o = {"link": "http://jussiape.ba.gov.br/"}
        with self.assertRaises(ConnectionError):
            sitesg1.ainda_sem_leitor(Sessao({"jussiape": "<title>Default Plesk page</title>"}), "http://j", 2026, 1, o)
        with self.assertRaises(SemConsulta):
            sitesg1.ainda_sem_leitor(Sessao({"jussiape": "<html>Prefeitura</html>"}), "http://j", 2026, 1, o)
        with self.assertRaises(ConnectionError):
            sitesg1.ainda_sem_leitor(Sessao({"jussiape": (500, "", b"")}), "http://j", 2026, 1, o)


if __name__ == "__main__":
    unittest.main()
