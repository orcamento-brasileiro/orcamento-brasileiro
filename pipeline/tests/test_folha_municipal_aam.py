"""Robô do portal AAM sem rede: uma página falsa com a árvore de pastas e a lista de arquivos de cada pasta."""

import json
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import aam

ANO = 2026


def _hoje(ano, mes, dia):
    class Hoje(date):
        @classmethod
        def today(cls):
            return cls(ano, mes, dia)
    return mock.patch.object(aam, "date", Hoje)


def _pagina(anos: dict) -> str:
    """anos: {ano: {"meses": {"01 Janeiro": codigo, ...}, "pasta": codigo}} -> HTML como o do portal."""
    partes = []
    for ano, d in anos.items():
        meses = "".join(f'<li class="has-children"><input type="checkbox"><label data-path="{c}" for="x">{n}</label>'
                        f"<ul class='has-file-on-it'></ul></li>" for n, c in d.get("meses", {}).items())
        partes.append(
            f'<li class="has-children"><input type="checkbox"><label data-path="ano{ano}" for="x">{ano}</label>'
            f"<ul class='has-file-on-it'>"
            f'<li class="has-children"><input type="checkbox"><label data-path="diarias{ano}" for="x">Diarias E '
            f"Passagens</label></li class='has-file-on-it'>"
            f'<li class="has-children"><input type="checkbox"><label data-path="{d.get("pasta", "f" + str(ano))}" '
            f'for="x">Folha De Pagamento</label><ul class=\'has-file-on-it\'>{meses}</ul></li>'
            f"</ul></li>")
    return ('<form id="form-pesquisa-documentos"><input type="hidden" name="_token" value="TOK123"></form>'
            '<ul class="cd-accordion-menu animated">' + "".join(partes) + "</ul>")


class Falso(aam.Sessao):
    def __init__(self, paginas: dict, arquivos: dict):
        super().__init__(pausa=0)
        self.paginas, self.arquivos, self.pedidos = paginas, arquivos, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("/get-files-list"):
            if not form or form.get("_token") != "TOK123":
                return 419, '{"message": ""}'
            return 200, json.dumps({"data": [{"arquivo": a, "downloadto": "x"}
                                             for a in self.arquivos.get(form["path"], [])]})
        org = urllib.parse.urlparse(url).path.split("/")[2]
        return (200, self.paginas[org]) if org in self.paginas else (404, "nada")


def _orgao(link):
    return {"uf": "AM", "municipio": "Teste", "orgao": "prefeitura", "ibge": "1300000", "link": link,
            "empresa": aam.EMPRESAS[0]}


class TestAam(unittest.TestCase):
    def setUp(self):
        p = _hoje(ANO, 12, 5)
        p.start()
        self.addCleanup(p.stop)

    def test_codigo_do_orgao(self):
        self.assertEqual(aam.codigo_do_orgao("https://transparenciamunicipalaam.org.br/p/anori/t/servidores-publicos"),
                         "anori")
        self.assertEqual(aam.codigo_do_orgao("http://transparenciamunicipalaam.org.br/p/tapaua/t/x#content"), "tapaua")
        self.assertEqual(aam.codigo_do_orgao("https://transparenciamunicipalaam.org.br/p/careiro-camara"),
                         "careiro-camara")
        with self.assertRaises(SemConsulta):
            aam.codigo_do_orgao("https://transparenciamunicipalaam.org.br/download/pdf/eyJpdiI6")

    def test_pastas_da_folha(self):
        pag = _pagina({ANO - 1: {"pasta": "solta"},
                       ANO: {"meses": {"01 Janeiro": "jan", "03 Marco": "mar", "12 Dezembro": "dez"}}})
        p = aam.pastas_da_folha(aam.arvore(pag))
        self.assertEqual([(a, m, c) for a, m, c in p if m],
                         [(ANO, 12, "dez"), (ANO, 3, "mar"), (ANO, 1, "jan")])
        self.assertIn((ANO - 1, 0, "solta"), p)
        self.assertNotIn("diarias" + str(ANO), [c for *_, c in p])

    def test_ultimo_mes_com_pdf(self):
        pag = _pagina({ANO: {"meses": {"01 Janeiro": "jan", "02 Fevereiro": "fev", "03 Marco": "mar"}}})
        f = Falso({"anori": pag}, {"jan": ["FOLHA JANEIRO.pdf"], "fev": ["FOLHA FEVEREIRO.pdf"], "mar": []})
        with self.assertRaises(SemConsulta) as e:
            aam.coletar(_orgao("https://transparenciamunicipalaam.org.br/p/anori/t/servidores-publicos"), 12,
                        aam.Aam(f))
        self.assertIn(f"último mês publicado {ANO}-02", str(e.exception))
        self.assertIn("só PDF", str(e.exception))
        # nenhum PDF é baixado: só a página e a lista de arquivos
        self.assertFalse([u for u, _ in f.pedidos if "/download/" in u])

    def test_em_janeiro_acha_o_ultimo_mes_do_ano_anterior(self):
        pag = _pagina({ANO: {"meses": {"11 Novembro": "nov", "12 Dezembro": "dez"}},
                       ANO + 1: {"meses": {"01 Janeiro": "jan", "02 Fevereiro": "fev"}}})
        f = Falso({"anori": pag}, {"nov": ["FOLHA NOVEMBRO.pdf"], "dez": [], "jan": []})
        with _hoje(ANO + 1, 1, 10), self.assertRaises(SemConsulta) as e:
            aam.coletar(_orgao("https://transparenciamunicipalaam.org.br/p/anori"), 12, aam.Aam(f))
        self.assertIn(f"último mês publicado {ANO}-11", str(e.exception))
        self.assertNotIn("fev", [x["path"] for _, x in f.pedidos if x])   # fevereiro ainda não chegou

    def test_pdf_solto_na_pasta_do_ano(self):
        pag = _pagina({ANO - 1: {"pasta": "solta"}})
        f = Falso({"x": pag}, {"solta": ["09. FOLHA ANALITICA MENSAL - SETEMBRO.pdf"]})
        with self.assertRaises(SemConsulta) as e:
            aam.coletar(_orgao("https://transparenciamunicipalaam.org.br/p/x"), 12, aam.Aam(f))
        self.assertIn(f"{ANO - 1} (PDFs soltos", str(e.exception))

    def test_sem_pdf_e_orgao_inexistente(self):
        f = Falso({"vazio": _pagina({ANO: {"meses": {"01 Janeiro": "jan"}}})}, {})
        with self.assertRaises(SemConsulta) as e:
            aam.coletar(_orgao("https://transparenciamunicipalaam.org.br/p/vazio/t/servidores-publicos"), 12,
                        aam.Aam(f))
        self.assertIn("nenhum PDF", str(e.exception))
        with self.assertRaises(SemConsulta) as e:
            aam.coletar(_orgao("https://transparenciamunicipalaam.org.br/p/ipixun"), 12, aam.Aam(f))
        self.assertIn("404", str(e.exception))


if __name__ == "__main__":
    unittest.main()
