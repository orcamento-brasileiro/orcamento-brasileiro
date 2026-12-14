"""Testes do robô da GeoSIAP, sem rede: um portal falso que responde como o <cliente>.geosiap.net.br.

    uv run -q python -m unittest tests.test_folha_municipal_geosiap
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import geosiap

BASE = "https://pmx.geosiap.net.br/pmx/websis/portal_transparencia/financeiro"
LINK = BASE + "/contas_publicas/index.php?consulta=../lei_acesso/lai_remuneracoes"

PAGINA = """<html><head><meta charset="ISO-8859-1" /></head><body>
<h2 class="no-margin"><b>MUNICIPIO DE XIS</b></h2>
<form id="formRemuneracoes" method='post'>
<select name="ds_schema" id="ds_schema" class="form-control chosen" autofocus="">
<option value="">Escolha uma entidade...</option>
<option value=0|entidade001 data-id-entidade='5' >PREFEITURA DA CIDADE DE XIS</option><option value=1|entidade002 data-id-entidade='6' >C\xc2MARA MUNICIPAL DE XIS</option><option value=2|entidade001 data-id-entidade='7' >FMS - FUNDO MUNICIPAL DE SAUDE</option>            </select>
<select name="competencia" id="competencia"><option value="">Carregando...</option></select>
</form></body></html>""".encode("latin-1")

COMBO = ("<optgroup label='2026'><option value='02/2026' >Fevereiro de 2026</option><option value='01/2026' >Janeiro de "
         "2026</option></optgroup><optgroup label='2025'><option value='13/2025' >13&deg; Sal&aacute;rio de 2025</option>"
         "<option value='12/2025' >Dezembro de 2025</option></optgroup>")


def _tr(nome, cargo, vinculo, valor, h="abc"):
    return (f"<tr>\n<td>2**</td>\n<td>{nome}</td>\n<td>{cargo}</td>\n<td>{vinculo}</td>\n"
            f"<td class='text-right' >{valor}</td>\n<td class='text-center'> <button class='btn' "
            f"onclick=\"MM_openBrWindow('../lei_acesso/lai_folha_hollerith.php?hash=={h}');\"  type='button'>"
            f"<i class='fa fa-money'></i> Detalhes</button></td>\n</tr>")


def folha(linhas):
    return ("<html><body><form id=\"formRemuneracoes\"></form><table id=\"grid\" class=\"table\">\n<thead>\n<tr>\n"
            "<td></td>\n<td>Nome</td>\n<td>Cargo</td>\n<td>V\xednculo</td>\n<td>Remunera\xe7\xe3o</td>\n"
            "<td>Holerith</td>\n</tr>\n</thead>\n<tbody>\n" + "\n".join(linhas) + "\n</tbody></table></body></html>"
            ).encode("latin-1")


HOLERITE = """<table><tr class='info'><td align='left'>1024</td><td>BASE DO INSS</td><td>834.01</td>
<td align='right'>7 375,00</td></tr>
<tr class='info'><td align='left'>1697</td><td>Total de Vencimentos</td><td align='center'>0</td>
<td align='right'></td><td align='right'></td><td align='right'>7 375,00</td></tr>
<tr class='info'><td align='left'>1695</td><td>Total L\xedquido</td><td align='center'>0</td>
<td align='right'></td><td align='right'></td><td align='right'>4 847,76</td></tr>
<tr class='grh_online_liquido'>
    <td colspan='5' align='left'><strong>L\xedquido</strong></td>
    <td align='right'><b>4 847,76</b></td>
</tr></table>""".encode("latin-1")


class HttpFalso:
    def __init__(self, pagina=PAGINA, pagina_status=200, menu=None):
        self.pagina, self.pagina_status, self.menu, self.pedidos = pagina, pagina_status, menu, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        if "menu_itens" in url:
            return (200, json.dumps(self.menu).encode()) if self.menu is not None else (404, b"")
        if "combo_competencia" in url:
            assert url.endswith("entidade_id=6") or url.endswith("entidade_id=5"), url
            return 200, COMBO.encode("latin-1")
        if "hollerith" in url:
            return 200, HOLERITE
        if corpo is None:
            if "/pmy/" in url:  # o alias certo, achado pelo menu do portal novo
                return 200, PAGINA
            return self.pagina_status, self.pagina
        assert corpo["ds_schema"] in ("0|entidade001", "1|entidade002"), corpo
        if corpo["ds_schema"] == "1|entidade002":
            return 200, folha([_tr("FULANO", "Vereador(a)", "Agente Pol\xedtico", "7.375,00"),
                               _tr("BELTRANA", "Presidente da C\xe2mara", "Agente Pol\xedtico", "11.000,00"),
                               _tr("ASSESSOR", "Assessor Parlamentar", "Servidor P\xfablico n\xe3o Efetivo",
                                   "3.915,52")])
        return 200, folha([_tr("PREFEITO X", "PREFEITO", "Secretario - (Agente Pol\xedtico)", "13.330,89"),
                           _tr("SECRETARIO", "SECRETARIO MUNICIPAL", "Secretario - (Agente Pol\xedtico)", "8.892,36"),
                           _tr("VICE Y", "VICE-PREFEITO", "Agente Pol\xedtico", "6.000,00")])


def _orgao(orgao="camara", link=LINK):
    return {"ibge": "3500001", "uf": "SP", "municipio": "Xis", "orgao": orgao, "empresa": "outra:geosiap.net.br",
            "link": link}


class TestGeoSiap(unittest.TestCase):
    def test_camara(self):
        h = HttpFalso()
        linhas, resumo = geosiap.coletar(_orgao(), 2, geosiap.GeoSiap(h))
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)  # sem o 13º
        self.assertEqual(resumo["cargos"], "Presidente da Câmara; Vereador(a)")
        self.assertEqual(len(linhas), 4)  # 2 pessoas x 2 meses
        f = linhas[0]
        self.assertEqual((f.nome, f.mandato, f.competencia, f.bruto, f.liquido), ("FULANO", "vereador", "2026-02",
                                                                                  7375.0, 4847.76))
        self.assertEqual(linhas[1].mandato, "vereador")  # Presidente da Câmara
        self.assertEqual({x.competencia for x in linhas}, {"2026-02", "2026-01"})
        posts = [c for _, c in h.pedidos if c]
        self.assertEqual(posts[0], {"ds_schema": "1|entidade002", "competencia": "02/2026"})

    def test_prefeitura_ignora_fundo_e_secretario(self):
        linhas, _ = geosiap.coletar(_orgao("prefeitura"), 1, geosiap.GeoSiap(HttpFalso()))
        self.assertEqual(sorted((x.nome, x.mandato) for x in linhas),
                         [("PREFEITO X", "prefeito"), ("VICE Y", "vice-prefeito")])

    def test_alias_pelo_menu_do_portal_novo(self):
        menu = [{"titulo": "Remuneração", "link": "https://pmx.geosiap.net.br/pmy/websis/portal_transparencia"
                 "/financeiro/contas_publicas/index.php?consulta=../lei_acesso/lai_remuneracoes"}]
        h = HttpFalso(pagina=b"Alias n\xe3o definido", menu=menu)
        linhas, resumo = geosiap.coletar(_orgao(link="https://pmx.geosiap.net.br/portal-transparencia/home"), 1,
                                         geosiap.GeoSiap(h))
        self.assertIn("/pmy/websis/", resumo["consulta"])
        self.assertEqual(len(linhas), 2)

    def test_sem_pagina(self):
        with self.assertRaises(SemConsulta):
            geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(HttpFalso(pagina=b"Alias n\xe3o definido")))

    def test_camara_ausente(self):
        so_pref = PAGINA.replace("C\xc2MARA MUNICIPAL DE XIS".encode("latin-1"), b"SAAE DE XIS")
        with self.assertRaises(SemConsulta):
            geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(HttpFalso(pagina=so_pref)))

    def test_entidade_sem_mes_publicado(self):
        class SemMeses(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                if "combo_competencia" in url:
                    return 200, b"</optgroup>"
                return super().chamar(url, corpo, cabecalhos)

        with self.assertRaisesRegex(SemConsulta, "nenhum mês de remuneração"):
            geosiap.coletar(_orgao(), 2, geosiap.GeoSiap(SemMeses()))

    def test_folha_da_camara_sem_vereador(self):
        class SoServidores(HttpFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                if corpo and corpo.get("ds_schema") == "1|entidade002":
                    return 200, folha([_tr("ASSESSOR", "Assessor Parlamentar", "Comissionado", "3.915,52")])
                return super().chamar(url, corpo, cabecalhos)

        with self.assertRaisesRegex(SemConsulta, "não traz nenhum vereador"):
            geosiap.coletar(_orgao(), 2, geosiap.GeoSiap(SoServidores()))

    def test_partes(self):
        self.assertEqual(geosiap.base_do_link("http://cm.geosiap.net.br:8080//cm/websis/portal_transparencia/"
                                              "financeiro/contas_publicas/index.php?consulta=x"),
                         "http://cm.geosiap.net.br:8080/cm/websis/portal_transparencia/financeiro")
        self.assertIsNone(geosiap.base_do_link("https://x.geosiap.net.br/portal-transparencia/home"))
        self.assertEqual(geosiap._num("4 847,76"), 4847.76)
        self.assertEqual(geosiap._num("13.330,89"), 13330.89)
        self.assertIsNone(geosiap._num(""))
        # Câmara de Pindamonhangaba: a tabela traz o valor com ponto decimal
        self.assertEqual(geosiap._num("6152.23"), 6152.23)
        self.assertEqual(geosiap._num("13382.5"), 13382.5)
        self.assertEqual(geosiap._num("1.234"), 1234.0)
        self.assertEqual(geosiap.meses_do_combo(COMBO), [(2026, 2), (2026, 1), (2025, 12)])


# A versão nova: o POST devolve a tabela vazia e o script que chama o grid; as linhas vêm da API.
PAGINA_NOVA = """<html><body><form id="formRemuneracoes"></form>
<input type="hidden" name="detalhes_holerite"   value="1">
<input type="hidden" name="exibe_chapa"         value="1">
<table id="grid" class="table"><thead><tr><td>CPF **</td><td>Nome</td><td>Remunera\xe7\xe3o</td></tr></thead>
<tbody></tbody></table>
<script>
        var exibe_chapa        = $("[name=exibe_chapa]").val();
        var detalhes_holerite  = $("[name=detalhes_holerite]").val();
        let cp_mes             = '02';
        let cp_ano             = '2026';
        let ds_schema = '1|entidade002';
                "ajax": {
                    url: "../lei_acesso/lai_remuneracoes_ajax_grid.php",
                    type: "POST",
                    data: {
                        exibeSalarioZerado: ' inner ',
                        cp_ano: cp_ano,
                        cp_mes: cp_mes,
                        detalhes_holerith: detalhes_holerite,
                        numero_conta: '2040',
                        exibe_chapa: exibe_chapa,
                        ds_schema: ds_schema
                    }
                },
</script></body></html>""".encode("latin-1")

API_NOVA = {"success": True, "data": [
    {"cpf": "***.101.046-**", "chapa": "**", "nome": "FULANO", "cargo": "VEREADOR", "funcao": "VEREADOR",
     "remuneracao": 4490.81},
    {"cpf": "***.431.996-**", "chapa": "**", "nome": "ASSESSOR", "cargo": "ASSESSOR DE LICITAÇÕES",
     "funcao": "ASSESSOR", "remuneracao": 5308.55},
    {"cargo_agrupado": "PRESIDENTE DA CAMARA", "cpf": "***.111.222-**", "nome": "BELTRANA", "funcao": "",
     "remuneracao": 6000}]}

GRID_NOVO = {"draw": 0, "data": [
    ["***.101.046-**", "**", "FULANO", "VEREADOR", 4490.81,
     "<button onclick=\"MM_openBrWindow('../lei_acesso/lai_folha_hollerith.php?hash=%3DAB');\">Detalhes</button>"],
    ["***.111.222-**", "**", "BELTRANA", "PRESIDENTE DA CAMARA", 6000,
     "<button onclick=\"MM_openBrWindow('../lei_acesso/lai_folha_hollerith.php?hash=%3DCD');\">Detalhes</button>"]]}

HOLERITE_2 = """<table><tr class='danger'><td align='center'>1044</td><td align='left'>Total de Descontos   </td>
<td align='right'>1 777,45</td></tr><tr class='success'><td align='center'>1045</td>
<td align='left'>Valor do Sal\xe1rio L\xedquido           </td><td align='right'>2 713,36</td></tr></table>
""".encode("latin-1")


class HttpNovo(HttpFalso):
    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        if "lai_remuneracoes_api.php" in url:
            assert "entidade=6" in url and ("competencia=02%2F2026" in url or "competencia=01%2F2026" in url), url
            return 200, json.dumps(API_NOVA).encode()
        if "ajax_grid" in url:
            assert corpo["numero_conta"] == "2040" and corpo["detalhes_holerith"] == "1", corpo
            assert corpo["ds_schema"] == "1|entidade002", corpo
            return 200, json.dumps(GRID_NOVO).encode()
        if "hollerith" in url:
            return 200, HOLERITE_2
        if corpo is not None:
            return 200, PAGINA_NOVA
        return super().chamar(url, corpo, cabecalhos)


class TestVersaoNova(unittest.TestCase):
    def test_api_e_grid(self):
        h = HttpNovo()
        linhas, resumo = geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(h))
        self.assertEqual(sorted((x.nome, x.cargo, x.bruto, x.liquido) for x in linhas),
                         [("BELTRANA", "PRESIDENTE DA CAMARA", 6000.0, 2713.36),
                          ("FULANO", "VEREADOR", 4490.81, 2713.36)])
        self.assertTrue(all("***" not in str(v) for x in linhas for v in vars(x).values()))  # nada de CPF
        grid = [c for u, c in h.pedidos if "ajax_grid" in u]
        self.assertEqual(grid[0]["cp_mes"], "02")

    def test_params_do_grid(self):
        p = geosiap.params_do_grid(PAGINA_NOVA.decode("latin-1"))
        self.assertEqual(p, {"exibeSalarioZerado": " inner ", "cp_ano": "2026", "cp_mes": "02",
                             "detalhes_holerith": "1", "numero_conta": "2040", "exibe_chapa": "1",
                             "ds_schema": "1|entidade002"})
        self.assertIsNone(geosiap.params_do_grid(PAGINA.decode("latin-1")))

    def test_liquido_dos_modelos(self):
        self.assertEqual(geosiap.liquido_do_holerite(HOLERITE.decode("latin-1")), 4847.76)
        self.assertEqual(geosiap.liquido_do_holerite(HOLERITE_2.decode("latin-1")), 2713.36)
        self.assertIsNone(geosiap.liquido_do_holerite("<table><tr><td>BASE DO IRRF</td><td>6 351,40</td></tr></table>"))


# Guaratinguetá: a tabela da página só tem nome e holerite; cargo e valor vêm da API.
PAGINA_SO_NOME = ("<html><body><form id=\"formRemuneracoes\"></form><table id=\"grid\"><thead><tr>"
                  "<th>Matr\xedcula **</th><th>Nome</th><th class=\"text-center\">Holerith</th></tr></thead><tbody>\n"
                  "<tr><td>1**</td><td>FULANO</td><td><button onclick=\"MM_openBrWindow('../lei_acesso/"
                  "lai_folha_hollerith.php?hash=XY');\">Detalhes</button></td></tr>\n"
                  "<tr><td>2**</td><td>ASSESSOR</td><td></td></tr></tbody></table></body></html>").encode("latin-1")


class HttpSoNome(HttpNovo):
    def chamar(self, url, corpo=None, cabecalhos=None):
        if "ajax_grid" in url:
            raise AssertionError("com a tabela da página, o grid não é chamado")
        if corpo is not None and "lai_remuneracoes_api" not in url:
            self.pedidos.append((url, corpo))
            return 200, PAGINA_SO_NOME
        return super().chamar(url, corpo, cabecalhos)


class TestTabelaIncompleta(unittest.TestCase):
    def test_valor_da_api_e_holerite_da_pagina(self):
        linhas, _ = geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(HttpSoNome()))
        self.assertEqual(sorted((x.nome, x.cargo, x.bruto, x.liquido) for x in linhas),
                         [("BELTRANA", "PRESIDENTE DA CAMARA", 6000.0, None),
                          ("FULANO", "VEREADOR", 4490.81, 2713.36)])

    def test_nomes_de_entidade(self):
        self.assertTrue(geosiap.e_do_orgao("Município de Caraguatatuba", "prefeitura"))  # tem "agua" no meio
        self.assertFalse(geosiap.e_do_orgao("SERV. AUT. DE AGUA ESGOTOS", "prefeitura"))
        self.assertFalse(geosiap.e_do_orgao("FMS - FUNDO MUNICIPAL DE SAUDE", "prefeitura"))
        self.assertTrue(geosiap.e_do_orgao("REDENCAO DA SERRA CAMARA MUNICIPAL", "camara"))


class TestHolerite(unittest.TestCase):
    def test_bruto_vem_do_holerite(self):
        # Aparecida, prefeitura: a lista mostra o líquido (13.330,89); o holerite tem o bruto.
        pag = ("<table><tr><td>9999</td><td>Outros Vencimentos</td><td>0</td><td>24 579,51</td><td></td></tr>"
               "<tr><td>1078</td><td>TOTAL LIQUIDO</td><td>0</td><td></td><td>13 330,89</td></tr>"
               "<tr><td>9999</td><td>BASE IRRF</td><td>0</td><td>17 134,02</td></tr>"
               "<tr><td>9999</td><td>TOTAL DE VENCIMENTOS</td><td>0</td><td>24 579,51</td></tr></table>")
        self.assertEqual(geosiap.valores_do_holerite(pag), (24579.51, 13330.89))
        self.assertEqual(geosiap.valores_do_holerite("<table><tr><td>2948</td><td>Total de Proventos</td><td>0</td>"
                                                     "<td>21 611,11</td></tr></table>"), (21611.11, None))
        self.assertEqual(geosiap.valores_do_holerite(HOLERITE.decode("latin-1")), (7375.0, 4847.76))

    def test_coletar_usa_o_bruto_do_holerite(self):
        linhas, _ = geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(HttpFalso()))
        presidente = [x for x in linhas if x.nome == "BELTRANA"][0]
        self.assertEqual(presidente.bruto, 7375.0)  # a lista dizia 11.000,00; o holerite falso diz 7.375,00


def _tr_sjc(nome, cargo, bruto, liquido, tipo="Folha Normal                  "):
    zeros = "".join("<td>0,00</td>\n" for _ in range(7))
    return (f"<tr>\n<td>{nome}</td>\n<td><span class='ajuste'><small>{cargo}</small></span></td>\n<td>{bruto}</td>\n"
            f"{zeros}<td class='negativo'>0,00</td>\n<td class='negativo'>5.842,23</td>\n<td>{bruto}</td>\n"
            f"<td>{liquido}</td>\n<td><small>{tipo}</small></td>\n</tr>")


# Câmara de São José dos Campos (12/2026): tabela personalizada, sem vínculo nem holerite, com bruto e líquido.
FOLHA_SJC = ("<html><body><form id=\"formRemuneracoes\"></form><table id=\"grid\" class=\"table\">\n<thead>\n<tr>\n"
             + "".join(f"<th>{c}</th>\n" for c in (
                 "Nome do Servidor", "Cargo", "Sal\xe1rio Base", "Plano de Carreira", "<small>Gratifica\xe7\xf5es</small>",
                 "Benef\xedcios", "Abono", "<small>Adiantamento</small> Salarial", "F\xe9rias",
                 "<small>D\xe9cimo Terceiro</small>", "<small>Abatimento</small> de Teto", "<small>Descontos*</small>",
                 "Sal\xe1rio Bruto", "Sal\xe1rio L\xedquido", "<small>Suplementar</small>"))
             + "</tr>\n</thead>\n<tbody>\n"
             + "\n".join([_tr_sjc("AMELIA NAOMI OMURA", "VEREADOR", "18.991,68", "13.149,45"),
                          _tr_sjc("JOSE ROBERTO DE CASTRO MORAIS", "PRESIDENTE DA CAMARA", "18.991,68", "7.631,42"),
                          _tr_sjc("ASSESSOR", "ASSESSOR PARLAMENTAR", "6.000,00", "4.900,00")])
             + "\n</tbody></table></body></html>").encode("latin-1")


class HttpSJC(HttpFalso):
    def chamar(self, url, corpo=None, cabecalhos=None):
        if "lai_remuneracoes_api" in url or "ajax_grid" in url or "hollerith" in url:
            raise AssertionError("a tabela da página já vem completa: " + url)
        if corpo is not None:
            self.pedidos.append((url, corpo))
            return 200, FOLHA_SJC
        return super().chamar(url, corpo, cabecalhos)


class TestSalarioBrutoLiquido(unittest.TestCase):
    def test_tabela_com_salario_bruto_e_liquido(self):
        linhas, resumo = geosiap.coletar(_orgao(), 1, geosiap.GeoSiap(HttpSJC()))
        self.assertEqual(sorted((x.nome, x.mandato, x.cargo, x.bruto, x.liquido, x.situacao) for x in linhas),
                         [("AMELIA NAOMI OMURA", "vereador", "VEREADOR", 18991.68, 13149.45, "Folha Normal"),
                          ("JOSE ROBERTO DE CASTRO MORAIS", "vereador", "PRESIDENTE DA CAMARA", 18991.68, 7631.42,
                           "Folha Normal")])
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")


if __name__ == "__main__":
    unittest.main()
