"""Testes do robô do portal Web_SFUNCIONARIOS (Câmaras paulistas em 200.98.169.8), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_sfuncionarios
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sfuncionarios as sf

CAMARA = {"ibge": "3540101", "uf": "SP", "municipio": "Porto Feliz", "orgao": "camara", "empresa": "sfuncionarios",
          "link": "http://200.98.169.8/transparencia/HOME.aspx?id=7"}
SESSAO = "http://200.98.169.8/transparencia/(S(abc123))/"
HOJE = date.today()
FORM = """<form action="./Web_SFUNCIONARIOS.aspx"><input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="vs{n}" />
<select name="ctl00$ContentPlaceHolder1$DDL_Cargo"><option value="Sem Filtro">Sem Filtro</option>
<option value="ASSESSOR PARLAMENTAR GAB PRESID">x</option><option value="PRESIDENTE DA CAMARA">x</option>
<option value="VEREADOR">VEREADOR</option></select>{tabela}</form>"""
CAB = "<tr><th>Matrícula</th><th>Nome</th><th>Cargo</th><th>Total Bruto</th><th>Total Liquido</th><th>Detalhes</th></tr>"
SEM_NOME = "<tr><th>Matrícula</th><th>Cargo</th><th>Proventos</th><th>Descontos</th><th>Liquido</th><th>Detalhes</th></tr>"


def tab(linhas, cab=CAB):
    corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "<td></td></tr>" for l in linhas)
    return f'<table id="ctl00_ContentPlaceHolder1_GV_Salario">{cab}{corpo}</table>'


class SessaoFalsa:
    def __init__(self, folhas, cab=CAB):
        self.folhas, self.cab, self.posts = folhas, cab, []

    def texto(self, url, form=None, **kw):
        assert url == SESSAO + "Web_SFUNCIONARIOS.aspx", url
        if form is None:
            return FORM.format(n=0, tabela="")
        self.posts.append(form)
        mes, ano = form[sf.P + "TB_Dat_ini"].split("/")
        linhas = [l for l in self.folhas.get((int(ano), int(mes)), []) if l[2] == form[sf.P + "DDL_Cargo"]]
        corpo = tab(linhas, self.cab) if linhas else \
            '<table id="ctl00_ContentPlaceHolder1_GV_Salario"><tr><td colspan="12">Nenhum Registro Encontrado</td></tr></table>'
        return FORM.format(n=len(self.posts), tabela=corpo)


def abrir(nome="Câmara Municipal de Porto Feliz"):
    return lambda url: (SESSAO + "HOME.aspx?id=7", f"<span>{nome}</span>")


class TestSfuncionarios(unittest.TestCase):
    def test_entrada(self):
        self.assertEqual(sf.entrada("http://200.98.169.8/transparencia_v1/HOME.aspx?id=2"),
                         ("http://200.98.169.8/transparencia_v1", "2"))
        with self.assertRaises(SemConsulta):
            sf.entrada("http://200.98.169.8/transparencia/Web_SFUNCIONARIOS.aspx")

    def test_coletar_so_cargos_de_mandato(self):
        folhas = {(HOJE.year, HOJE.month): [["262", "ADILSON", "VEREADOR", "5.066,78", "4.532,02"],
                                            ["1", "HELIO", "PRESIDENTE DA CAMARA", "10.400,00", "7.686,00"]]}
        s = SessaoFalsa(folhas)
        linhas, resumo = sf.coletar(CAMARA, 1, s, abrir_=abrir())
        self.assertEqual(sorted((x.nome, x.cargo, x.bruto, x.liquido) for x in linhas),
                         [("ADILSON", "VEREADOR", 5066.78, 4532.02), ("HELIO", "PRESIDENTE DA CAMARA", 10400.0, 7686.0)])
        self.assertEqual({p[sf.P + "DDL_Cargo"] for p in s.posts}, {"PRESIDENTE DA CAMARA", "VEREADOR"})
        self.assertEqual(s.posts[1]["__VIEWSTATE"], "vs1")   # o formulário seguinte usa o estado da última resposta
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")

    def test_sem_nome(self):
        folhas = {(HOJE.year, HOJE.month): [["107", "VEREADOR", "VEREADOR", "3.429,35", "3.129,24"]]}
        with self.assertRaises(SemConsulta):
            sf.coletar(CAMARA, 1, SessaoFalsa(folhas, cab=SEM_NOME), abrir_=abrir())

    def test_outro_orgao(self):
        with self.assertRaises(SemConsulta):
            sf.coletar(CAMARA, 1, SessaoFalsa({}), abrir_=abrir("Câmara Municipal de Piracaia"))


if __name__ == "__main__":
    unittest.main()
