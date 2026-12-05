"""Robô da Damsete, sem rede: páginas e CSV falsos no formato do portal (JSF/RichFaces).

    uv run python -m unittest tests.test_folha_municipal_damsete
"""

from __future__ import annotations

import unittest
from dataclasses import asdict

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import damsete as dm

F = dm.F
CPF = "***.123.456-**"
LINK = "http://www.damsete.com.br/portal_transparencia/empresa/08161614000167"
URL = "https://damsete.com.br/portal_transparencia/empresa/08161614000167"
ORGAO = {"ibge": "2401800", "uf": "RN", "municipio": "Brejinho", "orgao": "prefeitura",
         "empresa": "outra:damsete.com.br", "link": LINK}
COMPETENCIAS = [("0", "--Selecione--"), ("1", "10/2026"), ("2", "09/2026"), ("3", "09/2026"), ("4", "13/2025"),
                ("5", "12/2025")]


def _pagina(vs="VS-1", csv=True, tipo_sel="1") -> str:
    tipos = "".join(f'<option value="{v}"{" selected=\"selected\"" if v == tipo_sel else ""}>{t}</option>'
                    for v, t in [("", "--Selecione--"), ("1", "1 - NORMAL"), ("2", "2 - PENSÃO")])
    comps = "".join(f'<option value="{v}"{" selected=\"selected\"" if v == "1" else ""}>{t}</option>'
                    for v, t in COMPETENCIAS)
    botao = ('<input type="submit" name="formConsultaPortalTransparencia:formExport:j_idt54" '
             'value="Baixar Excel (CSV)" class="submitButton" />') if csv else ""
    return (f'<html><form id="mainForm" name="mainForm" method="post" action="/x"><input type="hidden" '
            f'name="mainForm" value="mainForm" /></form>'
            f'<form id="{F}" name="{F}" method="post" action="/portal_transparencia/empresa/08161614000167;'
            f'jsessionid=ABC.sistemas1" enctype="application/x-www-form-urlencoded">'
            f'<input type="hidden" name="{F}" value="{F}" />'
            f'<input id="{F}:carregaCompetenciasFolhaNormal" type="hidden" name="{F}:carregaCompetenciasFolhaNormal" '
            f'value="1" />'
            f'<select id="{F}:tipoFolha" name="{F}:tipoFolha" size="1">{tipos}</select>'
            f'<select id="{F}:competencia" name="{F}:competencia" size="1">{comps}</select>'
            f'<input id="{F}:nomeServidor" type="text" name="{F}:nomeServidor" class="estilo_input" />'
            f'<input id="{F}:consultar" type="submit" name="{F}:consultar" value="Consultar" />'
            f'<form id="{F}:formExport" name="{F}:formExport" method="post" action="/y">'
            f'<input type="hidden" name="{F}:formExport" value="{F}:formExport" />{botao}'
            f'<input type="submit" name="{F}:formExport:j_idt55" value="Baixar Relatório PDF" />'
            f'<input type="hidden" name="javax.faces.ViewState" id="javax.faces.ViewState" value="{vs}" /></form>'
            f'<table><tr><td>FULANO</td><td>{CPF}</td></tr></table>'
            f'<select id="{F}:pag" name="{F}:paginacaoTabelaExibeDadosPortalTransparenciaSelecionaPagina" size="1" '
            f'onchange="submit();"><option value="0" selected="selected">Pag. 1</option></select>'
            f'<input id="{F}:av" type="image" src="/a.gif" name="{F}:paginacaoTabelaExibeDadosPortalTransparenciaAcaoAvancar" />'
            f'<input type="hidden" name="javax.faces.ViewState" id="javax.faces.ViewState" value="{vs}" /></form>'
            f'<div id="popupConsultaDetalhes"><form id="z" action="/z"><input type="hidden" name="outro" value="1" />'
            f'</form></div></html>')


def _csv(competencia: str, pessoas, tipo="NORMAL") -> str:
    """pessoas: (nome, função, vínculo, vantagens, descontos, líquido)."""
    cab = ("PREF MUN DE BREJINHO\nPRACA PRESIDENTE CASTELO BRANCO, 207\nCEP. 59219-000 - CNPJ: 08.161.614/0001-67\n"
           "------------------------------------------------------------\n"
           f"RELATÓRIO DE SERVIDORES - FOLHA {tipo} - COMPETÊNCIA: {competencia}\n\n"
           "Nome;CPF;Secretaria;Função;Carga Horária;Lotação;Vínculo;Vantagens;Descontos;Líquido\n")
    return cab + "".join(f"{n};{CPF};GABINETE;{c};40;GABINETE DO PREFEITO;{v};{b};{d};{l}\n"
                         for n, c, v, b, d, l in pessoas)


PREFEITO = ("JOAO DA SILVA", "PREFEITO(A)", "MANDATO ELETIVO", "18000.00", "4757.62", "13242.38")
VICE = ("MARIA SOUZA", "VICE-PREFEITO(A)", "MANDATO ELETIVO", "9000.00", "2282.62", "6717.38")
CHEFE = ("JOSE LIMA", "CHEFE DE GABINETE DO PREFEITO", "COMISSIONADO(CARGO)", "5500.00", "719.65", "4780.35")
GUARDA = ("ANA COSTA", "GUARDA MUNICIPAL", "CONCURSO(EFETIVO)", "4197.07", "424.65", "3772.42")

FOLHAS = {"1": _csv("10/2026", [PREFEITO, VICE, CHEFE, GUARDA]),
          "2": _csv("09/2026", [PREFEITO, CHEFE, GUARDA]),                 # a mensal de 09/2026
          "3": _csv("09/2026", [VICE, ("JOAO DA SILVA", "PREFEITO(A)", "MANDATO ELETIVO", "500.00", "0", "500.00")]),
          "4": _csv("13/2025", [PREFEITO]),
          "5": _csv("12/2025", [])}


class Falsa:
    """Uma sessão falsa: GET devolve a página; o POST 'Consultar' guarda a competência e o POST do CSV a devolve."""

    def __init__(self, folhas=None, **pagina):
        self.folhas = folhas or FOLHAS
        self.pagina = pagina
        self.chamadas: list[tuple[str, dict | None]] = []
        self.escolhida = None

    def chamar(self, url, campos=None):
        self.chamadas.append((url, campos))
        if campos is None:
            return _pagina(**self.pagina)
        if f"{F}:consultar" in campos:
            for k in (f"{F}:formExport", f"{F}:paginacaoTabelaExibeDadosPortalTransparenciaSelecionaPagina"):
                if k not in campos:
                    raise ConnectionError("500")   # como o portal, sem os campos do formulário aninhado
            self.escolhida = campos[f"{F}:competencia"]
            return _pagina(vs="VS-" + self.escolhida, **self.pagina)
        assert campos[f"{F}:formExport:j_idt54"] == "Baixar Excel (CSV)"
        assert campos["javax.faces.ViewState"] == "VS-" + self.escolhida
        return self.folhas[self.escolhida]


class TestPartes(unittest.TestCase):
    def test_endereco(self):
        self.assertEqual(dm.endereco(LINK), URL)
        self.assertEqual(dm.endereco("https://damsete.com.br/portal_transparencia/empresa/08162869000144"),
                         "https://damsete.com.br/portal_transparencia/empresa/08162869000144")
        with self.assertRaises(SemConsulta):
            dm.endereco("http://www.damsete.com.br/")

    def test_formulario_como_o_navegador(self):
        f = dm.ler_formulario(_pagina(), URL)
        self.assertEqual(f["action"], "https://damsete.com.br/portal_transparencia/empresa/08161614000167;"
                                      "jsessionid=ABC.sistemas1")
        c = f["campos"]
        self.assertEqual(c[f"{F}:tipoFolha"], "1")
        self.assertEqual(c[f"{F}:competencia"], "1")
        self.assertEqual(c[f"{F}:formExport"], f"{F}:formExport")
        self.assertEqual(c[f"{F}:paginacaoTabelaExibeDadosPortalTransparenciaSelecionaPagina"], "0")
        self.assertEqual(c["javax.faces.ViewState"], "VS-1")
        for fora in (f"{F}:consultar", f"{F}:formExport:j_idt55", "mainForm", "outro",
                     f"{F}:paginacaoTabelaExibeDadosPortalTransparenciaAcaoAvancar"):
            self.assertNotIn(fora, c)
        self.assertEqual(f["csv"], (f"{F}:formExport:j_idt54", "Baixar Excel (CSV)"))
        self.assertEqual([t for _, t, _ in f["competencias"]][1:3], ["10/2026", "09/2026"])

    def test_csv_sem_cpf(self):
        comp, linhas = dm.ler_csv_folha(FOLHAS["1"])
        self.assertEqual(comp, "10/2026")
        self.assertEqual(linhas[0], {"nome": "JOAO DA SILVA", "cargo": "PREFEITO(A)", "vinculo": "MANDATO ELETIVO",
                                     "bruto": 18000.0, "liquido": 13242.38})
        self.assertNotIn(CPF, repr(linhas))
        self.assertIsNone(dm.ler_csv_folha(_csv("10/2026", [PREFEITO], tipo="PENSÃO"))[0])

    def test_num(self):
        self.assertEqual(dm._num("18000.00"), 18000.0)
        self.assertEqual(dm._num("1.234,56"), 1234.56)
        self.assertIsNone(dm._num(""))

    def test_meses_sem_13(self):
        lista = [(v, t, False) for v, t in COMPETENCIAS]
        self.assertEqual(dm.meses_da_lista(lista, 12), [("10/2026", ["1"]), ("09/2026", ["2", "3"]),
                                                       ("12/2025", ["5"])])
        self.assertEqual(dm.meses_da_lista(lista, 1), [("10/2026", ["1"])])


class TestColetar(unittest.TestCase):
    def test_coletar(self):
        s = Falsa()
        linhas, resumo = dm.coletar(ORGAO, 12, dm.Portal(URL, s))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)   # 12/2025 vazia; 13/2025 fora
        self.assertEqual(resumo["cargos"], "PREFEITO(A); VICE-PREFEITO(A)")
        got = sorted((l.competencia, l.mandato, l.nome, l.bruto, l.liquido, l.situacao) for l in linhas)
        self.assertEqual(got, [
            ("2026-09", "prefeito", "JOAO DA SILVA", 18000.0, 13242.38, "MANDATO ELETIVO"),
            ("2026-09", "vice-prefeito", "MARIA SOUZA", 9000.0, 6717.38, "MANDATO ELETIVO (outra folha do mês)"),
            ("2026-10", "prefeito", "JOAO DA SILVA", 18000.0, 13242.38, "MANDATO ELETIVO"),
            ("2026-10", "vice-prefeito", "MARIA SOUZA", 9000.0, 6717.38, "MANDATO ELETIVO"),
        ])
        self.assertTrue(all(l.fonte == URL and l.empresa == "damsete" and l.ibge == 2401800 for l in linhas))
        self.assertNotIn(CPF, repr([asdict(l) for l in linhas]))
        pedidas = [c[f"{F}:competencia"] for _, c in s.chamadas if c and f"{F}:consultar" in c]
        self.assertEqual(pedidas, ["1", "2", "3", "5"])

    def test_competencia_errada_vira_erro(self):
        folhas = dict(FOLHAS) | {"1": _csv("09/2026", [PREFEITO])}
        with self.assertRaises(ValueError):
            dm.coletar(ORGAO, 1, dm.Portal(URL, Falsa(folhas)))

    def test_sem_csv(self):
        with self.assertRaises(SemConsulta):
            dm.coletar(ORGAO, 12, dm.Portal(URL, Falsa(csv=False)))

    def test_pagina_abre_em_outro_tipo(self):
        with self.assertRaises(SemConsulta):
            dm.coletar(ORGAO, 12, dm.Portal(URL, Falsa(tipo_sel="2")))


if __name__ == "__main__":
    unittest.main()
