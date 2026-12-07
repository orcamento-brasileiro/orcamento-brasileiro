"""Robô da Multi24h, sem rede: páginas falsas no formato do portal (HTML em latin-1).

    uv run python -m unittest tests.test_folha_municipal_multi24h
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import multi24h

BASE = "https://cidade.multi24h.com.br/multi24/sistemas/transparencia/index"


def _select(campo, opcoes, vazio="Todas"):
    ops = f'<option value="">{vazio}</option>' + "".join(
        f'<option value="{v}">\n    {t}   </option>' for v, t in opcoes)
    return f'<select id="{campo}" name="{campo}" class="form-control">{ops}</select>'


def _form(anos, folhas):
    return ("<html><body><form id='form_salarios_servidores'>"
            + _select("ano", [(a, a) for a in anos], "Selecione")
            + _select("mes", [(m, m) for m in range(1, 14)], "Selecione")
            + _select("id_entidade_salario", folhas)
            + '<select id="cargo_servidor" name="cargo_servidor"><option value="">Todos</option></select>'
            + "</form></body></html>")


def _tabela(grupos):
    """grupos: {nome da folha: [(nome, cargo, tipo, bruto, liquido)]}"""
    trs = []
    for folha, pessoas in grupos.items():
        trs.append(f'<tr class="entidade"><td colspan="2"><strong>{folha}</strong></td><td><strong>Tipo</strong></td>'
                   '<td><strong>Valor bruto</strong></td><td><strong>Valor líquido</strong></td></tr>')
        for i, (nome, cargo, tipo, bruto, liq) in enumerate(pessoas):
            trs.append(f"<tr><td>{nome}</td><td>{cargo}</td><td>{tipo}</td><td>{bruto}</td><td>{liq}</td>"
                       f'<td><a href="?entidade=1&secao=servidores_salarios&action=visualizar&codigo={i}">'
                       '<img src="imgs/busca.png"></a></td></tr>')
    return ('<html><body><table class="table-servidores-salarios-list table"><tbody>'
            + "".join(trs) + "</tbody></table></body></html>")


class PortalFalso(multi24h.Portal):
    """Um portal com duas entidades: 1 (prefeitura, com a Câmara dentro) e 2 (a Câmara, só até 2024)."""

    def __init__(self, formularios=None, meses=((2026, 10), (2026, 9), (2026, 8)), pessoas=None, vazios=()):
        self.formularios = formularios if formularios is not None else {
            "1": _form([2026, 2025], [("1", "Município de Cidade"), ("2", "Câmara Municipal de Vereadores"),
                                      ("3", "Inativos")]),
            "2": _form([2024], [("4", "Câmara")]),
        }
        self.meses = set(meses)
        self.vazios = set(vazios)  # meses publicados só para outra folha: a consulta volta vazia
        self.pessoas = pessoas or {
            "Município de Cidade": [("JOSÉ DA SILVA", "PREFEITO MUNICIPAL", "Cálculo Mensal", "18.802,80", "9.559,50"),
                                    ("MARIA SOUZA", "VICE-PREFEITO", "Cálculo Mensal", "7.521,12", "4.575,83"),
                                    ("JOSÉ DA SILVA", "PREFEITO MUNICIPAL", "13º Integral", "18.802,80", "15.000,00")],
            "Câmara Municipal de Vereadores": [("ANA LIMA", "VEREADOR", "Cálculo Mensal", "3.342,72", "2.143,15"),
                                               ("JOÃO PIRES", "VEREADOR PRESIDENTE", "Cálculo Mensal", "4.387,32",
                                                "3.971,60")],
            "Inativos": [("PEDRO VELHO", "PREFEITO MUNICIPAL", "Cálculo Mensal", "1.000,00", "900,00")],
        }
        self.pedidos = []

    def pagina(self, url, form=None):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query,
                                                        keep_blank_values=True, encoding="latin-1").items()}
        self.pedidos.append((q, form))
        if q.get("action") == "get_cargos":
            if (int(form["ano"]), int(form["mes"])) not in self.meses:
                return "", "utf-8"
            cargos = {c for g in self.pessoas.values() for _, c, *_ in g} | {"ASSESSOR LEGISLATIVO", "ATEND. SANITÁRIA"}
            return "".join(f'<option value="{c}">{c}</option>' for c in sorted(cargos)), "latin-1"
        if q.get("action") == "consultar":
            nomes = {"1": "Município de Cidade", "2": "Câmara Municipal de Vereadores", "3": "Inativos"}
            grupos = {}
            if (int(q["ano"]), int(q["mes"])) in self.vazios:
                return _tabela({}), "latin-1"
            for g, ps in self.pessoas.items():
                if q.get("id_entidade_salario") and nomes.get(q["id_entidade_salario"]) != g:
                    continue
                sel = [p for p in ps if p[1] == q.get("cargo_servidor")]
                if sel:
                    grupos[g] = sel
            return _tabela(grupos), "latin-1"
        return self.formularios.get(q.get("entidade"), "<html>sem consulta</html>"), "latin-1"


def _orgao(orgao, link):
    return {"ibge": "4300703", "uf": "RS", "municipio": "Cidade", "orgao": orgao, "link": link}


HOJE = date(2026, 12, 5)


class Partes(unittest.TestCase):
    def test_classe_das_folhas(self):
        self.assertEqual(multi24h.classe("Município de Anta Gorda"), "prefeitura")
        self.assertEqual(multi24h.classe("ATIVOS - PREFEITURA"), "prefeitura")
        self.assertEqual(multi24h.classe("Remuneração Poder Executivo"), "prefeitura")
        self.assertEqual(multi24h.classe("CAMARA MUNICIPAL DE VEREADORES DE MUÇUM"), "camara")
        self.assertEqual(multi24h.classe("REMUNERAÇÃO DOS VEREADORES E SERVIDORES DO LEGISLATIVO"), "camara")
        for fora in ("Inativos", "FUPREV - INATIVOS", "INATIVOS - INSS", "13º Salário Legislativo Municipal",
                     "FAPS-FUNDO DE PREVIDENCIA DE ENCANTADO", "IPRAM", "Estagiários", "AUTARQUIA AGUA DE IVOTI"):
            self.assertEqual(multi24h.classe(fora), "fora", fora)
        self.assertIsNone(multi24h.classe("2026"))
        self.assertIsNone(multi24h.classe("Julho"))

    def test_cargo_eletivo_so_na_camara(self):
        self.assertEqual(multi24h.mandato_local("Cargo Eletivo", "camara"), "vereador")
        self.assertIsNone(multi24h.mandato_local("Cargo Eletivo", "prefeitura"))
        self.assertIsNone(multi24h.mandato_local("ASSESSOR DE CARGO ELETIVO", "camara"))
        self.assertEqual(multi24h.mandato_local("VICE-PREFEITO", "prefeitura"), "vice-prefeito")

    def test_ler_link(self):
        self.assertEqual(multi24h.ler_link("https://antagorda.multi24h.com.br/multi24/sistemas/portal/"),
                         ("https://antagorda.multi24h.com.br/multi24/sistemas/transparencia/index", None, ""))
        self.assertEqual(multi24h.ler_link(
            "https://terradeareia.multi24h.com.br/multi24/sistemas//transparencia/?entidade=3&secao=dinamico&id=4437"),
            ("https://terradeareia.multi24h.com.br/multi24/sistemas/transparencia/index", "3", "dinamico"))
        self.assertEqual(multi24h.ler_link("https://nuvem.multi24h.com.br/pmivora/sistemas/transparencia/?secao=x")[0],
                         "https://nuvem.multi24h.com.br/pmivora/sistemas/transparencia/index")
        self.assertEqual(multi24h.ler_link(
            "https://transparencia.capitao.rs.gov.br/?secao=servidores_salarios&action=consultar&entidade=1&ano=2026"),
            ("https://transparencia.capitao.rs.gov.br/index", "1", "servidores_salarios"))
        with self.assertRaises(SemConsulta):
            multi24h.ler_link("https://capeladesantana.rs.leg.br/")

    def test_ler_tabela(self):
        t = multi24h.ler_tabela(_tabela({"Câmara": [("ANA", "VEREADOR", "Cálculo Mensal", "3.342,72", "2.143,15")]}))
        self.assertEqual(t, [{"folha": "Câmara", "nome": "ANA", "cargo": "VEREADOR", "tipo": "Cálculo Mensal",
                              "bruto": 3342.72, "liquido": 2143.15}])

    def test_decodifica_latin1(self):
        self.assertEqual(multi24h.decodificar("Câmara".encode("latin-1")), ("Câmara", "latin-1"))
        self.assertEqual(multi24h.decodificar("Câmara".encode()), ("Câmara", "utf-8"))

    def test_get_cargos_que_devolve_pagina_e_erro(self):
        with self.assertRaises(ConnectionError):
            multi24h.cargos_do_mes("<!DOCTYPE html><html><body>portal</body></html>")
        self.assertEqual(multi24h.cargos_do_mes(""), [])


class Coletar(unittest.TestCase):
    def test_prefeitura_so_mensal_e_so_prefeito_e_vice(self):
        p = PortalFalso()
        linhas, resumo = multi24h.coletar(_orgao("prefeitura", BASE + "?entidade=1&secao=servidores_salarios"), 2,
                                          p, date(2026, 11, 20))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("13º Integral", resumo["consulta"])
        self.assertEqual(sorted((l.competencia, l.mandato, l.nome, l.bruto) for l in linhas), [
            ("2026-09", "prefeito", "JOSÉ DA SILVA", 18802.8), ("2026-09", "vice-prefeito", "MARIA SOUZA", 7521.12),
            ("2026-10", "prefeito", "JOSÉ DA SILVA", 18802.8), ("2026-10", "vice-prefeito", "MARIA SOUZA", 7521.12)])
        # só os cargos de mandato da prefeitura são pedidos, com a folha da prefeitura
        consultas = [q for q, _ in p.pedidos if q.get("action") == "consultar"]
        self.assertEqual({q["cargo_servidor"] for q in consultas}, {"PREFEITO MUNICIPAL", "VICE-PREFEITO"})
        self.assertEqual({q["id_entidade_salario"] for q in consultas}, {"1"})
        # não pede meses depois de hoje (o mês de hoje, sim)
        self.assertFalse([f for q, f in p.pedidos if f and int(f["ano"]) == 2026 and int(f["mes"]) == 12])

    def test_camara_escolhe_o_portal_com_ano_mais_recente(self):
        p = PortalFalso()
        linhas, resumo = multi24h.coletar(_orgao("camara", BASE + "?secao=servidores_salarios"), 12, p, HOJE)
        self.assertTrue(resumo["consulta"].startswith("entidade=1; folha: Câmara Municipal de Vereadores"))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual({l.mandato for l in linhas}, {"vereador"})
        self.assertEqual(len(linhas), 6)
        self.assertIn("id_entidade_salario=2", linhas[0].fonte)

    def test_camara_com_portal_proprio(self):
        forms = {"1": _form([2026], [("1", "Executivo"), ("5", "Legislativo")]),
                 "2": _form([2026], [("7", "CÂMARA MUNICIPAL DE ARROIO")])}
        _, resumo = multi24h.coletar(_orgao("camara", BASE + "?secao=servidores_salarios"), 1,
                                     PortalFalso(forms), HOJE)
        self.assertTrue(resumo["consulta"].startswith("entidade=2;"))

    def test_folhas_sem_nome_usa_todas(self):
        forms = {"1": _form([2026], [("10", "2025"), ("12", "2026"), ("28", "RPPS")])}
        pessoas = {"2026": [("JOSÉ", "PREFEITO", "Cálculo Mensal", "20.000,00", "15.000,00")],
                   "RPPS": [("VELHO", "PREFEITO", "Cálculo Mensal", "1,00", "1,00")]}
        linhas, resumo = multi24h.coletar(_orgao("prefeitura", BASE + "?entidade=1&secao=servidores_salarios"), 1,
                                          PortalFalso(forms, pessoas=pessoas), HOJE)
        self.assertEqual([(l.nome, l.bruto) for l in linhas], [("JOSÉ", 20000.0)])
        self.assertTrue(linhas[0].fonte.endswith("id_entidade_salario="))

    def test_mes_publicado_so_para_outra_folha_nao_conta(self):
        p = PortalFalso(meses=((2026, 11), (2026, 10), (2026, 9)), vazios={(2026, 11)})
        linhas, resumo = multi24h.coletar(_orgao("prefeitura", BASE + "?entidade=1&secao=servidores_salarios"), 2,
                                          p, HOJE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual({l.competencia for l in linhas}, {"2026-10", "2026-09"})

    def test_sem_consulta(self):
        with self.assertRaises(SemConsulta) as e:
            multi24h.coletar(_orgao("prefeitura", BASE + "?entidade=1&secao=dinamico&id=10230"), 12,
                             PortalFalso({}), HOJE)
        self.assertIn("arquivos", str(e.exception))

    def test_folha_da_camara_sem_ano_e_sem_consulta(self):
        forms = {"1": _form([2026], [("2", "Executivo")]), "3": _form([], [("3", "Câmara Municipal de Terra")])}
        with self.assertRaises(SemConsulta) as e:
            multi24h.coletar(_orgao("camara", BASE + "?entidade=3&secao=dinamico&id=4437"), 12,
                             PortalFalso(forms), HOJE)
        self.assertIn("sem nenhum ano", str(e.exception))

    def test_folha_com_nome_do_orgao_vazia_usa_o_portal_do_link(self):
        # Sapucaia do Sul: o portal 3 tem a folha "Câmara Municipal" vazia; a Câmara é o portal 1 (uma folha por mês)
        forms = {"1": _form([2026], [("99", "SETEMBRO 2026"), ("100", "OUTUBRO 2026")]),
                 "3": _form([2026], [("81", "Prefeitura Municipal"), ("82", "Câmara Municipal"), ("83", "FAPS")])}
        pessoas = {"OUTUBRO 2026": [("ANA LIMA", "Vereador", "Cálculo Mensal", "13.455,17", "1.941,38")]}
        linhas, resumo = multi24h.coletar(
            _orgao("camara", BASE + "?entidade=1&secao=servidores_salarios"), 1,
            PortalFalso(forms, pessoas=pessoas), HOJE)
        self.assertEqual([(l.nome, l.mandato, l.bruto, l.liquido) for l in linhas],
                         [("ANA LIMA", "vereador", 13455.17, 1941.38)])
        self.assertTrue(resumo["consulta"].startswith("entidade=1;"))

    def test_cargo_com_acento_vai_em_latin1(self):
        pessoas = {"Município de Cidade": [("JOSÉ", "PREFEITO MUNICIPAL - GESTÃO", "Cálculo Mensal", "1,00", "1,00")]}
        p = PortalFalso(pessoas=pessoas)
        multi24h.coletar(_orgao("prefeitura", BASE + "?entidade=1&secao=servidores_salarios"), 1, p, HOJE)
        url_q = [q for q, _ in p.pedidos if q.get("action") == "consultar"]
        self.assertEqual(url_q[0]["cargo_servidor"], "PREFEITO MUNICIPAL - GESTÃO")


if __name__ == "__main__":
    unittest.main()
