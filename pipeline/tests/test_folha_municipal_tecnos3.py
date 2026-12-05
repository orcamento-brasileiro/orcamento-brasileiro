"""Robô da 3Tecnos (folha no Município Online), sem rede: respostas falsas no formato do portal."""

import json
import unittest
from urllib.parse import parse_qs, urlparse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tecnos3

URL = "https://www.municipioonline.com.br/se/camara/nossasenhoradasdores/cidadao/servidor"
PAGINA = """
<h2 class="dark-text logo-title"><span id="lblOrgao">Camara Municipal de Nossa Senhora das Dores</span></h2>
<input type="hidden" name="ctl00$body$hfMesRH" id="body_hfMesRH" value="11" />
<input type="hidden" name="ctl00$body$hfUnidGestoraFolhaPagamento" id="body_hfUnidGestoraFolhaPagamento" value="00073093000184" />
<script>$('#ddlAnoFolhaPagamento').append("<option value='2026' selected>2026</option>");
$('#ddlAnoFolhaPagamento').append("<option value='2025'>2025</option>");
headers: {                                'X-token': 'abc-123'                     },</script>
"""
TIPOS = ["00073093000184", [{"tp_cargo": 1, "nm_tipoCargo": "Comissionado", "ds_tipoCargo": "Comissionado"},
                            {"tp_cargo": 3, "nm_tipoCargo": "Efetivo", "ds_tipoCargo": "Efetivo"},
                            {"tp_cargo": 4, "nm_tipoCargo": "Eletivo", "ds_tipoCargo": "Eletivo"}]]


def pessoa(nome, cargo, tipo, bruto="R$ 9.000,00", liquido="R$ 4.025,02", saida="-"):
    return {"Cpf": "cifrado", "Chave": "cifrado-" + nome, "nu_cpf": "123.***.***-45", "nm_funcionario": nome,
            "nm_cargo": cargo, "nm_tipoCargo": tipo, "vl_salario": bruto, "vl_proventos": bruto,
            "vl_descontos": "R$ 1,00", "vl_liquido": liquido, "dt_exoneracao": saida}


FOLHA = [pessoa("ANA", "VEREADOR", "Eletivo"), pessoa("ANA", "VEREADOR", "Eletivo", "R$ 3.338,36", "R$ 3.338,36"), pessoa("BIA", "VEREADORA PRESIDENTE", "Eletivo", "R$ 12.500,50"),
         pessoa("CAIO", "ASSESSOR DE VEREADOR", "Comissionado", "R$ 2.000,00"),
         pessoa("DUDA", "VEREADOR ", "Eletivo", saida="15/10/2026")]


class Falso:
    """Faz o papel do HttpForm: responde como o Município Online e guarda os pedidos."""

    def __init__(self, folha=FOLHA, tipos=TIPOS, vazios=(), pagina=PAGINA, existe=True):
        self.folha, self.tipos, self.vazios, self.html, self.existe = folha, tipos, set(vazios), pagina, existe
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo, cabecalhos))
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        if not self.existe:
            return 500, b"erro"
        if u.path.endswith("/dados"):
            assert (cabecalhos or {}).get("X-token") == "abc-123" and isinstance(corpo, dict)
            linhas = [] if (q["a"], q["m"]) in self.vazios else \
                [r for r in self.folha if (q["tc"] == "0" or r["nm_tipoCargo"] == "Eletivo")
                 and q["b"].upper() in (r["nm_cargo"] + " " + r["nm_funcionario"]).upper()]
            ini, n = int(corpo["start"]), int(corpo["length"])
            return 200, json.dumps({"draw": corpo["draw"], "recordsTotal": len(linhas),
                                    "recordsFiltered": len(linhas), "data": linhas[ini:ini + n]}).encode()
        if q.get("operacao") == "TiposDeCargos":
            return 200, json.dumps(self.tipos).encode()
        return 200, self.html.encode()


ORGAO = {"uf": "SE", "municipio": "Nossa Senhora das Dores", "orgao": "camara", "ibge": "2804607", "empresa": "3tecnos",
         "link": "https://cmdores.se.gov.br/portaltransparencia/?servico=cidadao/servidor"}


class Site:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for trecho, html in self.respostas.items():
            if trecho in url:
                return 200, html.encode()
        raise ConnectionError("fora do ar")


class Tecnos3Teste(unittest.TestCase):
    def test_endereco_pelo_nome_da_cidade(self):
        self.assertEqual(tecnos3.cidade("Itaporanga d'Ajuda"), "itaporangadajuda")
        self.assertEqual(tecnos3.endereco_provavel(ORGAO), URL)
        self.assertEqual(tecnos3.endereco_provavel({"uf": "AL", "orgao": "prefeitura", "municipio": "Jequiá da Praia",
                                                    "link": "https://jequiadapraia.al.gov.br/"}),
                         "https://www.municipioonline.com.br/al/prefeitura/jequiadapraia/cidadao/servidor")

    def test_enderecos_do_municipio_online(self):
        mo = {"uf": "BA", "orgao": "prefeitura", "municipio": "Ipiaú", "empresa": "outra:municipioonline.com.br",
              "link": "https://www.municipioonline.com.br/ba/pm/ipiau/cidadao/servidor?tab=FolhaPagamento#folhapagamento"}
        self.assertEqual(tecnos3.enderecos_provaveis(mo), [
            "https://www.municipioonline.com.br/ba/pm/ipiau/cidadao/servidor",
            "https://www.municipioonline.com.br/ba/prefeitura/ipiau/cidadao/servidor"])
        site = {"uf": "SE", "orgao": "camara", "municipio": "Pedrinhas", "link": "https://cmpedrinhas.se.gov.br/?p=folha"}
        self.assertEqual(tecnos3.enderecos_provaveis(site), [
            "https://www.municipioonline.com.br/se/camara/pedrinhas/cidadao/servidor",
            "https://www.municipioonline.com.br/se/cm/pedrinhas/cidadao/servidor"])
        self.assertEqual(tecnos3.do_link("https://pirambu.se.gov.br/paginas.html?urlp=https://municipioonline.com.br"
                                         "/se/prefeitura/pirambu/cidadao/servidor"),
                         "https://www.municipioonline.com.br/se/prefeitura/pirambu/cidadao/servidor")
        self.assertIn("municipio-online", tecnos3.EMPRESAS)
        self.assertIn("outra:municipioonline.com.br", tecnos3.EMPRESAS)

    def test_confere_o_orgao_da_pagina(self):
        felipe = {"municipio": "São Felipe", "orgao": "camara"}
        self.assertFalse(tecnos3.confere(felipe, "Camara Municipal de Sao Felix"))
        self.assertTrue(tecnos3.confere(felipe, "Câmara Municipal de São Felipe"))
        self.assertFalse(tecnos3.confere({"municipio": "Encanto", "orgao": "camara"}, "Prefeitura Municipal de Encanto"))
        self.assertTrue(tecnos3.confere({"municipio": "Encanto", "orgao": "prefeitura"}, "Prefeitura Municipal de Encanto"))
        self.assertTrue(tecnos3.confere(felipe, ""))  # página sem o nome: aceita
        self.assertTrue(tecnos3.confere({"municipio": "Ilha de Itamaracá", "orgao": "prefeitura"}, "Prefeitura de Itamaracá"))
        self.assertTrue(tecnos3.confere({"municipio": "Matriz de Camaragibe", "orgao": "prefeitura"},
                                        "Prefeitura de Matriz de Camaragibe"))
        self.assertTrue(tecnos3.confere({"municipio": "Camaçari", "orgao": "camara"}, "Câmara de Vereadores de Camaçari"))
        self.assertFalse(tecnos3.confere({"municipio": "Riacho de Santana", "orgao": "prefeitura"},
                                         "Prefeitura Municipal de Riacho da Cruz"))

    def test_servico_nao_contratado(self):
        aviso = "<span id=\"lblOrgao\">Prefeitura Municipal de Dois Riachos</span> AVISO O serviço solicitado está " \
                "indisponível ou não foi contratado pelo órgão"
        with self.assertRaisesRegex(SemConsulta, "não contratou"):
            tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=Falso(pagina=aviso), http_site=Site({})))

    def test_link_de_outra_cidade_e_trocado_pelo_certo(self):
        class Vizinha(Falso):  # o link do PNTP leva à Câmara de São Félix; a de São Felipe existe pelo nome
            def chamar(self, url, corpo=None, cabecalhos=None):
                st, b = super().chamar(url, corpo, cabecalhos)
                if "/dados" not in url and "operacao=" not in url:
                    nome = "Sao Felix" if "/saofelix/" in url else "Sao Felipe"
                    b = b.replace(b"Nossa Senhora das Dores", nome.encode())
                return st, b

        orgao = {"uf": "BA", "municipio": "São Felipe", "orgao": "camara", "ibge": "2929602",
                 "empresa": "outra:municipioonline.com.br",
                 "link": "https://www.municipioonline.com.br/ba/camara/saofelix/cidadao/servidor"}
        linhas, resumo = tecnos3.coletar(orgao, 1, tecnos3.MunicipioOnline(http=Vizinha(), http_site=Site({})))
        self.assertEqual(resumo["consulta"], "https://www.municipioonline.com.br/ba/camara/saofelipe/cidadao/servidor")
        self.assertEqual({x.empresa for x in linhas}, {"municipio-online"})

        class SoVizinha(Vizinha):  # nenhum endereço é de São Felipe: sem-consulta, nada gravado
            def chamar(self, url, corpo=None, cabecalhos=None):
                return super().chamar(url.replace("/saofelipe/", "/saofelix/"), corpo, cabecalhos)

        with self.assertRaisesRegex(SemConsulta, "outro órgão"):
            tecnos3.coletar(orgao, 1, tecnos3.MunicipioOnline(http=SoVizinha(), http_site=Site({})))

    def test_coleta_so_eleitos_da_folha_normal(self):
        f = Falso()
        linhas, resumo = tecnos3.coletar(ORGAO, 3, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADORA PRESIDENTE")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-09", "2026-10", "2026-11"])
        self.assertEqual(len(linhas), 12)  # ANA tem duas linhas por mês (mesma chave, valores diferentes)
        bia = next(x for x in linhas if x.nome == "BIA")
        self.assertEqual((bia.mandato, bia.bruto, bia.liquido, bia.empresa), ("vereador", 12500.5, 4025.02, "3tecnos"))
        self.assertEqual(next(x for x in linhas if x.nome == "DUDA").situacao, "exonerado em 15/10/2026")
        self.assertEqual(bia.fonte, URL)
        # só o tipo "Eletivo" (4) e só a folha normal (tf=1); nada de CPF na saída
        dados = [u for u, *_ in f.pedidos if "/dados?" in u]
        self.assertTrue(dados and all("&tc=4&" in u and "&tf=1&" in u for u in dados))
        self.assertNotIn("cifrado", repr(linhas))
        self.assertNotIn("***", repr(linhas))

    def test_mes_indicado_vazio_nao_conta(self):
        f = Falso(vazios={("2026", "11")})
        linhas, resumo = tecnos3.coletar(ORGAO, 2, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-09", "2026-10"])

    def test_virada_de_ano(self):
        f = Falso()
        linhas, _ = tecnos3.coletar(ORGAO, 13, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        meses = sorted({x.competencia for x in linhas})
        self.assertEqual((meses[0], meses[-1], len(meses)), ("2025-11", "2026-11", 13))

    def test_sem_tipo_eletivo_le_a_folha_toda(self):
        f = Falso(tipos=["x", [{"tp_cargo": 1, "nm_tipoCargo": "Comissionado", "ds_tipoCargo": "Comissionado"}]])
        linhas, resumo = tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        self.assertEqual({x.nome for x in linhas}, {"ANA", "BIA", "DUDA"})  # o assessor fica de fora
        self.assertEqual(len(linhas), 4)  # "VEREAD" e "PRESIDENTE" trazem BIA duas vezes: fica uma
        dados = [u for u, *_ in f.pedidos if "/dados?" in u]
        self.assertTrue(any("&tc=0&b=VEREAD&" in u for u in dados))
        self.assertFalse(any("&b=&" in u and "&tc=0&" in u for u in dados))  # nunca a folha inteira

    def test_paginacao(self):
        folha = [pessoa(f"V{i:03d}", "VEREADOR", "Eletivo") for i in range(450)]
        f = Falso(folha=folha)
        linhas, _ = tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        self.assertEqual(len(linhas), 450)

    def test_endereco_pelo_site_da_3tecnos(self):
        f = Falso()
        f.existe = False
        site = Site({"cmdores": '<a href="https://genesis.transparencia.cloud/servicos/00073093000184/cidadao/servidor">',
                     "genesis": '<object data="https://www.municipioonline.com.br/se/camara/cmdores2/cidadao/servidor">'})

        class Meio(Falso):  # o endereço adivinhado não existe; o lido no site, sim
            def chamar(self, url, corpo=None, cabecalhos=None):
                self.existe = "cmdores2" in url
                return super().chamar(url, corpo, cabecalhos)

        m = Meio()
        linhas, resumo = tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=m, http_site=site))
        self.assertTrue(resumo["consulta"].endswith("/se/camara/cmdores2/cidadao/servidor"))
        self.assertEqual(len(linhas), 4)

    def test_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=Falso(existe=False), http_site=Site({})))
        with self.assertRaises(SemConsulta):  # página sem o formulário da folha
            tecnos3.coletar(ORGAO, 1, tecnos3.MunicipioOnline(http=Falso(pagina="<html></html>"), http_site=Site({})))

    def test_folha_vazia_e_sem_consulta(self):
        f = Falso(folha=[])
        with self.assertRaisesRegex(SemConsulta, "vazia"):
            tecnos3.coletar(ORGAO, 2, tecnos3.MunicipioOnline(http=f, http_site=Site({})))

    def test_folha_sem_eleitos(self):
        f = Falso(folha=[pessoa("CAIO", "ASSESSOR DE VEREADOR", "Comissionado")])
        linhas, resumo = tecnos3.coletar(ORGAO, 2, tecnos3.MunicipioOnline(http=f, http_site=Site({})))
        self.assertEqual((linhas, resumo["ultimo_mes"]), ([], ""))

    def test_valores(self):
        self.assertEqual(tecnos3._num("R$ 26.483,60"), 26483.6)
        self.assertIsNone(tecnos3._num("-"))
        self.assertIsNone(tecnos3._num(None))


if __name__ == "__main__":
    unittest.main()
