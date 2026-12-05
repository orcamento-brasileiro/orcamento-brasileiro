"""Robô da IData sem rede: respostas falsas do portal (páginas com `var mydata = [...]`)."""

import json
import unittest
import unittest.mock
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import idata

INDICE = ('<a href="/transparencia/servidores/folha-pagamentos/servidoresAtivos?ug-codigo=7&amp;ano=2026">'
          'Servidores ativos</a>')


def pagina(linhas, total=None):
    total = len(linhas) if total is None else total
    contador = f'<span class="text-counter">Exibindo 1–{len(linhas)} de {total:,} registros</span>'.replace(",", ".")
    return f"<html>{contador if total else ''}<script>var $table = $('#table');\n" \
           f"    var mydata = {json.dumps(linhas)};\n</script></html>"


def linha(nome, cargo, comp, bruto, liquido, tipo="Folha Mensal", matricula="1", chaves=("provento", "liquido")):
    return {"matricula": matricula, "servidor": nome, "cargo": cargo, "competencia": comp, "tipo": tipo,
            "vinculo": "ELETIVO", chaves[0]: bruto, "desconto": "R$ 1,00", chaves[1]: liquido}


class Falso:
    """Responde como a Http do comum: (status, bytes)."""

    def __init__(self, anos=None, cargos=None, tabelas=None, indice=INDICE):
        self.anos = {2026: 25377, 2025: 30000} if anos is None else anos
        self.cargos = cargos or {}
        self.tabelas = tabelas or {}
        self.indice = indice
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        p = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(p.query, keep_blank_values=True).items()}
        if p.path.endswith("/folha-pagamentos"):
            return 200, self.indice.encode()
        if "/cargo/" in p.path:
            ano = int(p.path.rsplit("/", 1)[1])
            achados = [c for c in self.cargos.get(ano, []) if q["term"].upper() in c.upper()]
            return 200, json.dumps([{"label": c, "value": c} for c in achados]).encode()
        if p.path.endswith("/servidoresAtivos"):
            assert q["ug-codigo"] == "7"
            ano = int(q["ano"])
            if "cargo" not in q:
                total = self.anos.get(ano, 0)
                amostra = [linha("ALGUEM", "AUX", f"{ano}/Out", "R$ 1,00", "R$ 1,00")] if total else []
                return 200, pagina(amostra, total).encode()
            return 200, pagina(self.tabelas.get((ano, q["cargo"]), [])).encode()
        return 404, b""


ORGAO = {"uf": "PE", "municipio": "Cidade Teste", "orgao": "prefeitura", "ibge": "2600000", "empresa": "idata",
         "link": "https://cidadeteste.pe.gov.br/transparencia/servidores/folha-pagamentos/servidoresAtivos"
                 "?ug-codigo=1&ano=2026", "site": "https://cidadeteste.pe.gov.br/"}


def cliente(falso):
    return idata.IData("https://cidadeteste.pe.gov.br", http=falso)


class TestIData(unittest.TestCase):
    def test_coleta_so_mandatos_e_folha_normal(self):
        f = Falso(
            cargos={2026: ["001PREFEITO", "001VICE PREFEITO", "001ASSESSOR DO GABINETE DO PREFEITO", "VEREADOR"],
                    2025: ["001PREFEITO"]},
            tabelas={
                (2026, "001PREFEITO"): [
                    linha("FULANO", "001PREFEITO", "2026/Out", "R$ 20000,00", "R$ 14692,38"),
                    linha("FULANO", "001PREFEITO", "2026/Set", "R$ 20000,00", "R$ 14692,38"),
                    # a mesma linha carregada duas vezes conta uma vez
                    linha("FULANO", "001PREFEITO", "2026/Set", "R$ 20000,00", "R$ 14692,38"),
                    linha("FULANO", "001PREFEITO", "2026/Jun", "R$ 10000,00", "R$ 10000,00", tipo="13º Sal."),
                    linha("FULANO", "001PREFEITO", "2026/Jun", "R$ 20000,00", "R$ 14692,38"),
                ],
                (2026, "001VICE PREFEITO"): [
                    linha("BELTRANA", "001VICE PREFEITO", "2026/Out", "R$ 10.000,00", "R$ 7197,67",
                          tipo="Normal", chaves=("SALARIO_BRUTO", "LIQUIDO")),
                    linha("BELTRANA", "001VICE PREFEITO", "2026/Out", "R$ 500,00", "R$ 500,00", tipo="Rescisão"),
                ],
                (2025, "001PREFEITO"): [linha("FULANO", "001PREFEITO", "2025/Dez", "R$ 18000,00", "R$ 13000,00")],
            })
        linhas, resumo = idata.coletar(ORGAO, 12, cliente(f))
        vistas = {(x.nome, x.mandato, x.competencia, x.bruto, x.liquido) for x in linhas}
        self.assertEqual(vistas, {
            ("FULANO", "prefeito", "2026-10", 20000.0, 14692.38),
            ("FULANO", "prefeito", "2026-09", 20000.0, 14692.38),
            ("FULANO", "prefeito", "2026-06", 20000.0, 14692.38),
            ("FULANO", "prefeito", "2025-12", 18000.0, 13000.0),
            ("BELTRANA", "vice-prefeito", "2026-10", 10000.0, 7197.67),
        })
        self.assertEqual(len(linhas), 5)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["cargos"], "001PREFEITO; 001VICE PREFEITO; VEREADOR")
        self.assertTrue(all(x.empresa == "idata" and x.ibge == 2600000 for x in linhas))
        self.assertIn("ug-codigo=7", linhas[0].fonte)
        # só os cargos de mandato vão à busca
        self.assertFalse(any("ASSESSOR" in urllib.parse.unquote_plus(u) and "servidoresAtivos" in u
                             for u in f.pedidos))

    def test_poucos_meses_nao_le_o_ano_anterior(self):
        f = Falso(cargos={2026: ["PREFEITO"], 2025: ["PREFEITO"]},
                  tabelas={(2026, "PREFEITO"): [linha("A", "PREFEITO", f"2026/{m}", "R$ 1,00", "R$ 1,00")
                                                for m in ("Out", "Set", "Ago")]})
        linhas, resumo = idata.coletar(ORGAO, 2, cliente(f))
        self.assertEqual([x.competencia for x in linhas], ["2026-10", "2026-09"])
        self.assertFalse(any("cargo/2025" in u for u in f.pedidos))

    def test_ano_atual_vazio_usa_o_ultimo_publicado(self):
        f = Falso(anos={2026: 0, 2025: 0, 2024: 100}, cargos={2024: ["VEREADOR (A)"]},
                  tabelas={(2024, "VEREADOR (A)"): [linha("V", "VEREADOR (A)", "2024/Dez", "R$ 5,00", "R$ 4,00")]})
        with unittest.mock.patch.object(idata, "date") as d:
            d.today.return_value = date(2026, 12, 5)
            linhas, resumo = idata.coletar(ORGAO, 12, cliente(f))
        self.assertEqual([(x.mandato, x.competencia) for x in linhas], [("vereador", "2024-12")])
        self.assertEqual(resumo["ultimo_mes"], "2024-12")

    def test_sem_eleitos_guarda_o_ultimo_mes_da_folha(self):
        f = Falso(cargos={2026: ["SECRETARIO DO GABINETE DO PREFEITO"]})
        linhas, resumo = idata.coletar(ORGAO, 12, cliente(f))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_sem_folha_nenhuma(self):
        f = Falso(anos={})
        with self.assertRaises(SemConsulta):
            idata.coletar(ORGAO, 12, cliente(f))

    def test_ug_do_link_quando_o_indice_nao_tem(self):
        f = Falso(indice="<html>sem link</html>")
        self.assertEqual(cliente(f).ug("1"), "1")
        self.assertEqual(cliente(f).ug(None), "")
        self.assertEqual(idata.base_do_link(ORGAO["link"]), ("https://cidadeteste.pe.gov.br", "1"))

    def test_contador_maior_que_a_pagina_nao_pede_outra(self):
        f = Falso()
        f.chamar = lambda url, corpo=None, cabecalhos=None: (
            f.pedidos.append(url) or (404, b"") if "page=" in url else
            (200, pagina([linha("V", "VEREADOR", "2025/Dez", "R$ 1,00", "R$ 1,00")] * 3, total=120).encode()))
        linhas, total = cliente(f).tabela("7", 2025, "VEREADOR")
        self.assertEqual((len(linhas), total), (3, 120))
        self.assertFalse(any("page=" in u for u in f.pedidos))

    def test_competencia_e_cargo(self):
        self.assertEqual(idata._mes("2026/Out"), (2026, 10))
        self.assertEqual(idata._mes("2026/Mar"), (2026, 3))
        self.assertEqual(idata._mes("10/2026"), (2026, 10))
        self.assertEqual(idata.limpar_cargo("001VICE PREFEITO"), "VICE PREFEITO")
        self.assertEqual(idata.limpar_cargo("VEREADOR 2 11"), "VEREADOR 2 11")
        self.assertEqual(idata.ler_total(pagina([], 0)), 0)
        self.assertEqual(idata.ler_total('Exibindo 1–20 de 25.377 registros'), 25377)


if __name__ == "__main__":
    unittest.main()
