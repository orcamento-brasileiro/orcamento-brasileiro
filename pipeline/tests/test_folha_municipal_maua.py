"""Robô da Prefeitura de Mauá, sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import maua

ORGAO = {"uf": "SP", "municipio": "Mauá", "orgao": "prefeitura", "ibge": "3529401"}
HOJE = date(2026, 12, 5)
FORM = ('<form id="formulario_transparencia_servidores"><select name="selectVinculo" id="selectVinculo">'
        '<option value="">Todos</option><option value="1">ESTATUTARIO</option>'
        '<option value="6">CARGO ELETIVO (PREF)</option><option value="24">CARGO ELETIVO (VICE)</option>'
        '</select><select name="selectCargo"><option value="6003">PREFEITO</option></select></form>')


def tabela(linhas):
    corpo = "".join(f"<tr><td>{n}</td><td>{v}</td><td>{c}</td><td>Ativo</td><td>Gabinete</td><td>{b}</td>"
                    f"<td>{lq}</td></tr>" for n, v, c, b, lq in linhas)
    return ("<table><thead><tr><th>Nome</th><th>Vínculo</th><th>Cargo</th><th>Situação</th><th>Secretaria</th>"
            f"<th>Salário Bruto</th><th>Salário Líquido</th></tr></thead><tbody>{corpo}"
            f"<tr><th>{len(linhas)} registros</th><th></th><th></th><th></th><th></th><th>0</th><th>0</th></tr>"
            "</tbody></table>")


FOLHA = {("6", 10): [("MARCELO OLIVEIRA", "CARGO ELETIVO (PREF)", "PREFEITO", "18.576,09", "13.660,04")],
         ("24", 10): [("JOAO VERISSIMO FERNANDES", "CARGO ELETIVO (VICE)", "VICE PREFEITO", "9.288,04", "5.966,48")],
         ("6", 9): [("MARCELO OLIVEIRA", "CARGO ELETIVO (PREF)", "PREFEITO", "18.576,09", "13.660,04")]}


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        if "/Filtrar?" not in url:
            return FORM
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        regs = FOLHA.get((q["selectVinculo"], int(q["selectMes"])), []) if q["selectAno"] == "2026" else []
        return FORM + tabela(regs) if regs else FORM + '<table><tbody><tr><td colspan="9">Nenhum dado encontrado.' \
                                                       '</td></tr></tbody></table>'


class TestMaua(unittest.TestCase):
    def test_prefeito_e_vice_pelos_vinculos_eletivos(self):
        s = SessaoFalsa()
        linhas, resumo = maua.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "MARCELO OLIVEIRA", 18576.09, 13660.04),
                          ("2026-10", "vice-prefeito", "JOAO VERISSIMO FERNANDES", 9288.04, 5966.48),
                          ("2026-09", "prefeito", "MARCELO OLIVEIRA", 18576.09, 13660.04)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        vinculos = {dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query))["selectVinculo"]
                    for u in s.pedidos if "/Filtrar?" in u}
        self.assertEqual(vinculos, {"6", "24"})

    def test_sem_vinculo_eletivo(self):
        s = SessaoFalsa()
        s.texto = lambda url, form=None, **kw: "<select name='selectVinculo'></select>"
        with self.assertRaises(SemConsulta):
            maua.coletar(ORGAO, 12, s, hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
