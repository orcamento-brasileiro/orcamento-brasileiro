"""Robô da AGE Assessoria sem rede: páginas e respostas da selectRows falsas, no formato do portal."""

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ageassessoria as age

HOST = "https://cmteste.ageassessoria.com.br"
CAT, SUB = "8a543293-4e82-4922-a215-94d42bdfd3dc", "mpoczr8a2jq"


def rsc(obj) -> str:
    """Um trecho do payload do React como vem no HTML: JSON dentro de string JS, com as aspas escapadas."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace('"', '\\"')


def item(slug, titulo, tipo, cat=CAT):
    return {"id": "x" + slug, "categoryId": cat, "icon": "CircleUserRound", "href": None, "slug": slug,
            "title": titulo, "referenceId": None, "typeId": tipo}


INICIAL = "<script>self.__next_f.push([1,\"" + rsc([
    item("3bd330", "Servidores", "EXTERNAL_LINK"),
    item("e8602c", "Vereadores", "EXTERNAL_LINK", cat="52646dd3"),
    item(SUB, "Remuneração Nominal dos Servidores", "SUBCATEGORY"),
]) + "\"])</script>"


def pagina_tabela(tid, titulo, colunas):
    cols = [{"id": "c" + s, "title": t, "align": "LEFT", "customColumnTypeId": "LINE", "isRequired": True, "slug": s}
            for s, t in colunas]
    return ('<script src="/_next/static/chunks/abc.js"></script><script>self.__next_f.push([1,"'
            + rsc({"tableId": tid, "columns": cols, "messages": {"noResults": "Nenhum"}, "title": titulo,
                   "subtitle": "Informações atualizadas em 05/12/2026"}) + '"])</script>')


COLS_ANO = [("org", "Orgão/Lotação"), ("nome", "Nome"), ("cargo", "Cargo"), ("adm", "Data Admissão"),
            ("prov", "Proventos")]
COLS_MES = [("nome", "Nome completo"), ("cargo", "Cargo/Fun ção"), ("ing", "Forma de ingresso"),
            ("comp", "Competência"), ("prov", "Proventos"), ("liq", "Salário líquido")]


def linha(**v):
    return {"id": "r", **{"slug_" + k: x for k, x in v.items()}}


class Falso(age.Age):
    def __init__(self, paginas, linhas):
        super().__init__(http=object())
        self.paginas, self.dados, self.pedidos = paginas, linhas, []

    def pagina(self, url):
        self.pedidos.append(url)
        if url not in self.paginas:
            raise ConnectionError(url)
        return self.paginas[url]

    def acao(self, html, base):
        return "acao123"

    def linhas(self, url, acao, tabela, pagina):
        self.pedidos.append((tabela, pagina))
        rows = self.dados[tabela]
        n = 2   # duas linhas por página, para testar a paginação
        return {"rows": rows[(pagina - 1) * n:pagina * n], "total": len(rows), "pages": max(1, -(-len(rows) // n))}


ORGAO = {"uf": "RN", "municipio": "Teste", "orgao": "camara", "ibge": "2402006",
         "empresa": "outra:ageassessoria.com.br", "link": f"{HOST}/c/{CAT}"}
RAIZ = f"{HOST}/c/{CAT}/{SUB}"
SUBPAGINA = f'<a href="/c/{CAT}/{SUB}/t2026">2026</a><a href="/c/{CAT}/{SUB}/t2025">2025</a>' \
            f'<a href="/c/{CAT}/{SUB}/t2026">de novo</a><a href="/c/{CAT}">voltar</a>'


class TestAge(unittest.TestCase):
    def test_tabelas_anuais_sem_mes_viram_sem_consulta(self):
        a = Falso({f"{HOST}/": INICIAL, RAIZ: SUBPAGINA,
                   f"{RAIZ}/t2026": pagina_tabela("T26", "Remuneração Nominal dos Servidores - 2026", COLS_ANO),
                   f"{RAIZ}/t2025": pagina_tabela("T25", "Remuneração Nominal dos Servidores - 2025", COLS_ANO)},
                  {})
        with self.assertRaises(SemConsulta) as c:
            age.coletar(ORGAO, 12, a)
        self.assertIn("só tabelas anuais (2026, 2025)", str(c.exception))
        self.assertIn("sem dizer o mês", str(c.exception))
        self.assertFalse([p for p in a.pedidos if isinstance(p, tuple)])   # nem pediu as linhas

    def test_mes_no_titulo_e_na_coluna(self):
        rows_titulo = [linha(org="CAMARA", nome="ANA  VEREADORA", cargo="VEREADOR(A)", adm="01/01/2025",
                             prov="R$ 14.900,00"),
                       linha(org="CAMARA", nome="BETO", cargo="ASSESSOR DE VEREADOR", adm="", prov="R$ 3.000,00"),
                       linha(org="CAMARA", nome="CARLA", cargo="PRESIDENTE DA CAMARA", adm="", prov="16.000,5")]
        rows_coluna = [linha(nome="ANA VEREADORA", cargo="VEREADOR", ing="ELETIVO", comp="10/2026",
                             prov="14900", liq="11.234,56"),
                       linha(nome="ANA VEREADORA", cargo="VEREADOR", ing="ELETIVO", comp="Setembro/2026",
                             prov="14900", liq="11.234,56"),
                       linha(nome="VELHO", cargo="VEREADOR", ing="ELETIVO", comp="01/2024", prov="1", liq="1")]
        a = Falso({f"{HOST}/": INICIAL, RAIZ: SUBPAGINA,
                   f"{RAIZ}/t2026": pagina_tabela("T26", "Remuneração - Novembro/2026", COLS_ANO),
                   f"{RAIZ}/t2025": pagina_tabela("T25", "Remuneração 2026", COLS_MES)},
                  {"T26": rows_titulo, "T25": rows_coluna})
        linhas, resumo = age.coletar(ORGAO, 6, a)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)   # 11, 10 e 09/2026; 01/2024 fica fora da janela
        self.assertEqual(resumo["consulta"], RAIZ)
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR; VEREADOR(A)")
        self.assertEqual(sorted((x.competencia, x.nome, x.bruto, x.liquido) for x in linhas), [
            ("2026-09", "ANA VEREADORA", 14900.0, 11234.56),
            ("2026-10", "ANA VEREADORA", 14900.0, 11234.56),
            ("2026-11", "ANA VEREADORA", 14900.0, None),
            ("2026-11", "CARLA", 16000.5, None)])
        x = next(x for x in linhas if x.competencia == "2026-10")
        self.assertEqual((x.mandato, x.situacao, x.empresa, x.ibge, x.fonte),
                         ("vereador", "ELETIVO", "ageassessoria", 2402006, f"{RAIZ}/t2025"))
        # paginou: 3 linhas em páginas de 2
        self.assertIn(("T26", 2), a.pedidos)

    def test_sem_secao_de_remuneracao(self):
        a = Falso({f"{HOST}/": "<html>nada</html>"}, {})
        with self.assertRaisesRegex(SemConsulta, "não tem a seção de remuneração"):
            age.coletar(ORGAO, 12, a)

    def test_link_de_outra_empresa(self):
        with self.assertRaisesRegex(SemConsulta, "não é de um portal da AGE"):
            age.coletar(ORGAO | {"link": "https://transparencia.agilirn.com.br/x"}, 12, Falso({}, {}))

    def test_mes_do_texto(self):
        self.assertIsNone(age.mes_do_texto("Remuneração Nominal dos Servidores - 2026"))
        self.assertEqual(age.mes_do_texto("Folha - Março de 2026"), (2026, 3))
        self.assertEqual(age.mes_do_texto("JAN/2025"), (2025, 1))
        self.assertEqual(age.mes_do_texto("2026-07"), (2026, 7))
        self.assertEqual(age.mes_do_texto("12/2025"), (2025, 12))

    def test_papel_das_colunas(self):
        self.assertEqual([age._papel(t) for t in ("Nome completo", "Cargo/Fun ção", "Carga horária semanal",
                                                  "Vlr. Liquido", "Proventos", "Forma de ingresso",
                                                  "Data de admissão", "Órgão/Lota ção")],
                         ["nome", "cargo", None, "liquido", "bruto", "vinculo", None, None])

    def test_num(self):
        self.assertEqual([age._num(v) for v in ("R$ 14.900,00", "2168,15", "1653,7", "14900", "", "1.234")],
                         [14900.0, 2168.15, 1653.7, 14900.0, None, 1234.0])

    def test_acha_a_acao_nos_js(self):
        js = ('let uT=(0,uN.createServerReference)("7fdeadbeef00112233445566778899aabbccddeeff",uN.callServer,'
              'void 0,uN.findSourceMapURL,"selectRows");')

        class H:
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, js.encode()
        a = age.Age(http=H())
        self.assertEqual(a.acao('<script src="/_next/static/chunks/abc.js">', HOST),
                         "7fdeadbeef00112233445566778899aabbccddeeff")

    def test_resposta_de_erro_da_acao(self):
        class H:
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, (b'0:{"a":"$@1"}\n1:["$undefined",{"id":"INTERNAL","title":"Erro no servidor!"}]\n')
        with self.assertRaisesRegex(ConnectionError, "selectRows falhou"):
            age.Age(http=H()).linhas(HOST, "x", "T", 1)


if __name__ == "__main__":
    unittest.main()
