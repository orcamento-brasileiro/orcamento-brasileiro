"""Robô da Prefeitura de Americana, sem rede."""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import americana

ORGAO = {"uf": "SP", "municipio": "Americana", "orgao": "prefeitura", "ibge": "3501608"}
HOJE = date(2026, 12, 5)
CARGOS = ('<?xml version="1.0" encoding="UTF-8"?><ajaxResponse id=""><resultado id="">'
          '<item id=""><idCargo id="">R425</idCargo><descricaoCargo id="">CHEFE DE GABINETE DO PREFEITO (5130)'
          '</descricaoCargo></item><item id=""><idCargo id="">O999</idCargo><descricaoCargo id="">PREFEITO'
          '</descricaoCargo></item><item id=""><idCargo id="">O998</idCargo><descricaoCargo id="">VICE-PREFEITO'
          '</descricaoCargo></item></resultado></ajaxResponse>')


def pagina(linhas):
    corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in x) + "</tr>" for x in linhas)
    return ("<form name='formRemuneracaoPessoal'></form><table><tr><th>Matrícula</th><th>Nome</th></tr>"
            "<tr><th>Previdência</th><th>I.R.</th><th>FGTS</th></tr>" + corpo + "</table>").encode("latin-1")


PREF = ["916971/1", "FRANCISCO ANTONIO SARDELLI", "PREFEITO", "GABINETE DO PREFEITO", "01/01/2025",
        "AGENTE POLÍTICO ELET", "200h", "23.874,56", "0,00", "0,00", "1.127,00", "988,07", "5.385,05", "0,00",
        "17.501,44"]
VICE = ["916972/1", "ODIR JOAO DEMARCHI", "VICE-PREFEITO", "GABINETE DO PREFEITO", "01/01/2025",
        "AGENTE POLÍTICO ELET", "200h", "11.937,28", "994,77", "0,00", "0,00", "800,00", "2.564,00", "0,00",
        "9.568,05"]


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, **kw):
        form = dict(form) if isinstance(form, dict) else form
        self.pedidos.append((url, form))
        if url.endswith("ajaxMovDiarioDespesa.php"):
            args = [v for k, v in form if k == "cpaint_argument[]"]
            return 200, "text/xml", (CARGOS if args[1:] == [2026, 10] else "<ajaxResponse/>").encode()
        linhas = {"O999": [PREF], "O998": [VICE]}.get(form["cboCargo"], [])
        return 200, "text/html", pagina(linhas)


class TestAmericana(unittest.TestCase):
    def test_prefeito_e_vice_com_bruto_da_conta_do_liquido(self):
        s = SessaoFalsa()
        linhas, resumo = americana.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "FRANCISCO ANTONIO SARDELLI", 23874.56, 17501.44),
                          ("2026-10", "vice-prefeito", "ODIR JOAO DEMARCHI", 12932.05, 9568.05)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        busca = [f for u, f in s.pedidos if not u.endswith("ajaxMovDiarioDespesa.php")]
        self.assertEqual({(f["cboEmpresa"], f["cboMes"], f["cboAno"], f["cboCargo"]) for f in busca},
                         {("1", 10, 2026, "O999"), ("1", 10, 2026, "O998")})

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            americana.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
