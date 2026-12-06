"""Testes do robô do ePortal, sem rede: um portal falso que responde como a página e o Txt exportado de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_eportal
"""

from __future__ import annotations

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import eportal as ep

BASE_PREF = "http://transparencia.teste.eportal.net.br"
BASE_CAM = "https://transparencia.testecamara.eportal.net.br"


def _pagina(meses, cargos=None, exportar=True):
    ops = "".join(f'<option {"selected=\"selected\" " if i == len(meses) - 1 else ""}value="{m}">{m}</option>'
                  for i, m in enumerate(meses))
    sel_cargo = ""
    if cargos is not None:
        sel_cargo = ('<select class="form-control" id="carg" name="carg"><option>Selecione</option><option>TODOS</option>'
                     + "".join(f"<option>{c}</option>" for c in cargos) + "</select>")
    exp = "<a href='ExportarColaboradores?nome=&exercicio=2026-12&formato=Txt'>Txt</a>" if exportar else ""
    return (f'<form><select class="form-control" id="exercicioComMes" name="exercicioComMes">{ops}</select>'
            f"{sel_cargo}</form>{exp}")


def _txt(linhas, matricula=False):
    cab = "Nome; Cargo; DataAdmissao; Depto; " + ("Matricula; " if matricula else "") + "Vinculo; Situacao; Bruto; Liquido"
    corpo = []
    for nome, cargo, vinc, bruto, liq in linhas:
        meio = "000150;" if matricula else ""
        corpo.append(f"{nome};{cargo};01/01/2025 00:00:00;GABINETE;{meio}{vinc};NORMAL;{bruto};{liq};")
    return ("\r\n".join([cab] + corpo) + "\r\n").encode("cp1252")


class HttpFalso:
    """Responde à página e ao Txt; o filtro de cargo é por trecho e diferencia maiúsculas, como o portal."""

    def __init__(self, base, pagina, folhas, matricula=False):
        self.base, self.pag, self.folhas, self.matricula = base, pagina, folhas, matricula
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        assert url.startswith(self.base), url
        u = urllib.parse.urlsplit(url)
        if u.path.endswith("/Colaboradores"):
            return 200, self.pag.encode()
        assert u.path.endswith("/ExportarColaboradores"), u.path
        q = urllib.parse.parse_qs(u.query, keep_blank_values=True)
        assert q["formato"] == ["Txt"]
        cargo = q["cargo"][0]
        linhas = [r for r in self.folhas.get(q["exercicio"][0], []) if cargo in r[1]]
        return 200, _txt(linhas, self.matricula)


PREF = {"ibge": "3513702", "uf": "SP", "municipio": "Teste", "orgao": "prefeitura",
        "link": BASE_PREF + "/transparencia/Colaborador/Colaboradores"}
CAM = PREF | {"orgao": "camara", "link": BASE_CAM + "/transparencia/Colaborador/Colaboradores"}

FOLHA_PREF = {
    "2026-11": [("ANA", "Prefeito                          ", "Agente Politico", "25.000,00", "0,00"),
                ("BETO", "Vice-Prefeito                     ", "Agente Politico", "12.500,00", "9.254,88"),
                ("CAIO", "Subprefeito Distrito de Lagoa", "Comissionado", "5.000,00", "4.000,00"),
                ("DIA", "Zelador", "Celetista", "2.000,00", "1.800,00")],
    "2026-10": [("ANA", "Prefeito                          ", "Agente Politico", "25.000,00", "15.591,71"),
                ("BETO", "Vice-Prefeito                     ", "Agente Politico", "12.500,00", "9.254,88")],
    "2026-09": [("ANA", "Prefeito                          ", "Agente Politico", "25.000,00", "15.591,71")],
}
CARGOS_PREF = ["Prefeito                          ", "Subprefeito Distrito de Lagoa", "Vice-Prefeito                     ", "Zelador"]

FOLHA_CAM = {
    "2026-11": [("JOÃO DA SILVA", "VEREADOR", "Agente Politico - Vereador", "5.200,00", "3.038,88"),
                ("MARIA", "PRESIDENTE", "Agente Politico - Vereador", "7.000,00", "5.000,00"),
                ("PEDRO", "ASSESSOR PARLAMENTAR", "Trabalhador Urbano", "8.453,12", "3.419,20"),
                ("LUIZ", "VIGIA CAMARA DOS VEREADORES", "Trabalhador Urbano", "1.621,00", "1.500,00")],
    "2026-10": [("JOÃO DA SILVA", "VEREADOR", "Agente Politico - Vereador", "5.200,00", "3.038,88")],
}


class TestEportal(unittest.TestCase):
    def test_prefeitura_filtra_por_cargo_exato(self):
        h = HttpFalso(BASE_PREF, _pagina(["2026-09", "2026-10", "2026-11"], CARGOS_PREF), FOLHA_PREF)
        linhas, resumo = ep.coletar(PREF, 2, ep.Portal(ep.raiz(PREF["link"]), h))
        exp = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query) for u in h.pedidos if "Exportar" in u]
        # só os cargos de mandato, com os espaços do fim, e só os 2 últimos meses
        self.assertEqual({(q["exercicio"][0], q["cargo"][0]) for q in exp},
                         {(m, c) for m in ("2026-11", "2026-10") for c in (CARGOS_PREF[0], CARGOS_PREF[2])})
        self.assertTrue(all(u.startswith("http://") for u in h.pedidos))
        got = sorted((l.competencia, l.mandato, l.nome, l.cargo, l.bruto, l.liquido) for l in linhas)
        self.assertEqual(got, [("2026-10", "prefeito", "ANA", "Prefeito", 25000.0, 15591.71),
                               ("2026-10", "vice-prefeito", "BETO", "Vice-Prefeito", 12500.0, 9254.88),
                               ("2026-11", "prefeito", "ANA", "Prefeito", 25000.0, None),   # líquido 0,00
                               ("2026-11", "vice-prefeito", "BETO", "Vice-Prefeito", 12500.0, 9254.88)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(linhas[0].empresa, "eportal")
        self.assertEqual(linhas[0].situacao, "NORMAL")

    def test_camara_sem_filtro_le_a_folha_inteira(self):
        h = HttpFalso(BASE_CAM, _pagina(["2026-10", "2026-11"]), FOLHA_CAM, matricula=True)
        linhas, resumo = ep.coletar(CAM, 12, ep.Portal(ep.raiz(CAM["link"]), h))
        got = sorted((l.competencia, l.nome, l.cargo, l.mandato) for l in linhas)
        self.assertEqual(got, [("2026-10", "JOÃO DA SILVA", "VEREADOR", "vereador"),
                               ("2026-11", "JOÃO DA SILVA", "VEREADOR", "vereador"),
                               ("2026-11", "MARIA", "PRESIDENTE", "vereador")])
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")

    def test_prefeitura_sem_cargo_de_mandato_fica_sem_eleitos(self):
        h = HttpFalso(BASE_PREF, _pagina(["2026-11"], ["Zelador"]), FOLHA_PREF)
        linhas, resumo = ep.coletar(PREF, 12, ep.Portal(ep.raiz(PREF["link"]), h))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "")
        self.assertFalse(any("Exportar" in u for u in h.pedidos))

    def test_sem_exportacao_e_sem_consulta(self):
        h = HttpFalso(BASE_PREF, _pagina(["2026-11"], CARGOS_PREF, exportar=False), FOLHA_PREF)
        with self.assertRaises(SemConsulta):
            ep.coletar(PREF, 12, ep.Portal(ep.raiz(PREF["link"]), h))

    def test_link_de_outra_empresa(self):
        with self.assertRaises(SemConsulta):
            ep.raiz("https://transparencia.exemplo.com.br/Colaborador")

    def test_portal_no_dominio_do_orgao(self):
        self.assertEqual(ep.raiz("https://transparencia.mogimirim.sp.gov.br/transparencia/Colaborador/Colaboradores"),
                         "https://transparencia.mogimirim.sp.gov.br")

    def test_txt_nao_guarda_matricula_nem_admissao(self):
        r = ep.ler_txt(_txt([("ANA", "VEREADOR", "Agente Politico", "1.234,56", "1.000,00")], matricula=True)
                       .decode("cp1252"))
        self.assertEqual(r, [{"nome": "ANA", "cargo": "VEREADOR", "vinculo": "Agente Politico", "situacao": "NORMAL",
                              "bruto": 1234.56, "liquido": 1000.0}])

    def test_txt_com_ponto_e_virgula_no_nome(self):
        t = "Nome; Cargo; Vinculo; Situacao; Bruto; Liquido\r\nANA; BIA;VEREADOR;X;NORMAL;1.000,00;900,00;\r\n"
        r = ep.ler_txt(t)
        self.assertEqual((r[0]["bruto"], r[0]["liquido"]), (1000.0, 900.0))


if __name__ == "__main__":
    unittest.main()
