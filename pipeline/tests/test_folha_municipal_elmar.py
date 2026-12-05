"""Robô da Elmar Tecnologia sem rede: respostas falsas da API do portal."""

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import elmar

API = elmar.API


def pessoa(comp, nome, cargo, vantagens, liquido, regime="ELETIVO"):
    return {"competencia": comp, "matricula": "1", "nome": nome, "cpf": "***12345678**", "cargo": cargo,
            "regime": regime, "vantagens": vantagens, "descontos": vantagens - liquido, "liquido": liquido}


def folha_do_mes(comp):
    return [pessoa(comp, "ANA PREFEITA", "PREFEITO(A)", 20000.0, 15575.71),
            pessoa(comp, "BETO VICE", "VICE PREFEITO", 10000.0, 7442.38),
            pessoa(comp, "CARLA SECRETARIA", "SECRETARIO DO PREFEITO", 5000.0, 4000.0, "CARGO COMISSIONADO"),
            pessoa(comp, "DANI GARI", "GARI", 1518.0, 1400.0, "ESTATUTÁRIO")]


ENTIDADES = {
    "201026": {"ecode": "201026", "nome": "PREFEITURA MUNICIPAL DE BELEM", "cidade": "", "uf": "",
               "folhapaG_ATIVO": "1"},
    "101026": {"ecode": "101026", "nome": "CAMARA MUNICIPAL DE BELEM", "cidade": "", "uf": "", "folhapaG_ATIVO": "0"},
    "201179": {"ecode": "201179", "nome": "PREFEITURA MUNICIPAL DE SAO DOMINGOS", "cidade": "SAO DOMINGOS",
               "uf": "PB", "folhapaG_ATIVO": "1"},
    "101199": {"ecode": "101199", "nome": "CAMARA MUNICIPAL DE SAO VICENTE DE SERIDO",
               "cidade": "SO VICENTE DO SERID", "uf": "PB", "folhapaG_ATIVO": "1"},
}


class ApiFalsa(elmar.Elmar):
    """Belém (PB): prefeitura 201026 com folha de 11/2026 para trás (sem 09/2026); Câmara 101026 sem folha."""

    def __init__(self, paginas=None, meses_vazios=("09/2026",), ultimo="11/2026"):
        super().__init__(http=object())
        self.paginas, self.vazios, self.ultimo, self.pedidos = paginas or {}, set(meses_vazios), ultimo, []

    def json(self, url):
        self.pedidos.append(url)
        if "/portal/dados-entidade" in url:
            cod = url.split("/api/")[1].split("/")[0]
            return {"data": ENTIDADES[cod]} if cod in ENTIDADES else None
        assert "/v2/201026/pessoal/folha_pagamento" in url, url
        comp = url.split("competencia=")[1].replace("%2F", "/") if "competencia=" in url else self.ultimo
        mes, ano = map(int, comp.split("/"))
        if comp in self.vazios or (ano, mes) > tuple(map(int, reversed(self.ultimo.split("/")))):
            return {"data": []}
        return {"data": folha_do_mes(comp)}

    def pagina(self, url):
        self.pedidos.append(url)
        return self.paginas.get(url, "")


BELEM = {"uf": "PB", "municipio": "Belém", "orgao": "prefeitura", "ibge": "2501906",
         "empresa": "outra:elmartecnologia.com.br", "site": "https://www.belem.pb.gov.br/",
         "link": "https://transparencia.elmartecnologia.com.br/FolhaPag?e=201026&Tab=1&isModal=false&ctx=201026"}


class TestElmar(unittest.TestCase):
    def test_coleta_prefeito_e_vice_dos_ultimos_meses(self):
        api = ApiFalsa()
        linhas, resumo = elmar.coletar(BELEM, 3, api)
        self.assertEqual(resumo["consulta"], "201026")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)   # 11 e 10/2026; 09/2026 veio vazio
        self.assertEqual(resumo["cargos"], "PREFEITO(A); VICE PREFEITO")
        self.assertEqual({(x.competencia, x.mandato) for x in linhas},
                         {(c, m) for c in ("2026-11", "2026-10") for m in ("prefeito", "vice-prefeito")})
        ana = next(x for x in linhas if x.nome == "ANA PREFEITA" and x.competencia == "2026-11")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa), (20000.0, 15575.71, "ELETIVO", "elmar"))
        self.assertEqual(ana.ibge, 2501906)
        self.assertIn("ctx=201026", ana.fonte)
        self.assertNotIn("cpf", vars(ana))
        # o último mês vem sem competência; os anteriores pedidos um a um
        folhas = [u for u in api.pedidos if "folha_pagamento" in u]
        self.assertEqual(len(folhas), 3)
        self.assertTrue(folhas[0].endswith("folha_pagamento"))
        self.assertTrue(folhas[2].endswith("competencia=09%2F2026"))

    def test_virada_do_ano(self):
        linhas, resumo = elmar.coletar(BELEM, 3, ApiFalsa(ultimo="01/2026", meses_vazios=()))
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2025-11", "2025-12", "2026-01"])

    def test_codigo_no_site_proprio(self):
        o = BELEM | {"empresa": "elmar", "link": "https://www.belem.pb.gov.br/transparencia/folha/"}
        pagina = ('<iframe src="https://transparencia.elmartecnologia.com.br/FolhaPag?Tab=1&amp;isModal=false'
                  '&amp;ctx=201026&amp;menu=off"></iframe>')
        linhas, resumo = elmar.coletar(o, 1, ApiFalsa(paginas={o["link"]: pagina}))
        self.assertEqual(resumo["consulta"], "201026")
        self.assertEqual(len(linhas), 2)

    def test_codigo_de_outra_cidade_nao_vale(self):
        # Santa Cruz: a página tinha também um link com o código de São Domingos
        o = BELEM | {"municipio": "São Domingos", "link": "https://x.pb.gov.br/folha"}
        pagina = '<a href="https://transparencia.elmartecnologia.com.br/FolhaPag?e=201026">x</a>' \
                 '<a href="https://transparencia.elmartecnologia.com.br/ecode/201179">y</a>'
        codigo, _ = elmar.achar_codigo(ApiFalsa(paginas={o["link"]: pagina}), o)
        self.assertEqual(codigo, "201179")

    def test_cidade_com_letras_perdidas(self):
        o = {"uf": "PB", "municipio": "São Vicente do Seridó", "orgao": "camara"}
        self.assertTrue(elmar.confere(ENTIDADES["101199"], o))
        self.assertFalse(elmar.confere(ENTIDADES["101199"], o | {"orgao": "prefeitura"}))
        self.assertFalse(elmar.confere(ENTIDADES["201026"], {"uf": "PB", "municipio": "Bom Jesus",
                                                             "orgao": "prefeitura"}))
        self.assertTrue(elmar.confere({"nome": "Prefeitura Municipal de Olho Dagua"},
                                      {"uf": "PB", "municipio": "Olho d'Água", "orgao": "prefeitura"}))

    def test_camara_pelo_codigo_da_prefeitura_e_folha_desligada(self):
        o = BELEM | {"orgao": "camara"}   # o link só tem o código da prefeitura: tenta 101026
        with self.assertRaisesRegex(SemConsulta, "desligado"):
            elmar.coletar(o, 1, ApiFalsa())

    def test_sem_link_para_o_portal(self):
        o = BELEM | {"link": "https://x.pb.gov.br/folha", "ibge": "0"}
        with mock.patch.object(elmar, "_vizinho", return_value=None):
            with self.assertRaisesRegex(SemConsulta, "nenhum link"):
                elmar.coletar(o, 1, ApiFalsa())

    def test_codigos(self):
        self.assertEqual(elmar.codigos("https://transparencia.elmartecnologia.com.br/FolhaPag/Index/QuadroFuncional"
                                       "?e%20=101058&ctx=101058&Tab=1"), ["101058"])
        self.assertEqual(elmar.codigos("https://transparencia.elmartecnologia.com.br/FolhaPag?e=101180%2C101180"),
                         ["101180"])
        self.assertEqual(elmar.codigos("https://outro.com.br/?ctx=201026"), [])


if __name__ == "__main__":
    unittest.main()
