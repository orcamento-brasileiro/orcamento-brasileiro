"""Robô do e-cidade (DBSeller) em endereço próprio, sem rede."""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.robos import ecidade

BASE = "https://transparenciarh.camaranh.rs.gov.br/api"
ORGAO = {"uf": "RS", "municipio": "Novo Hamburgo", "orgao": "camara", "ibge": "4313409",
         "link": BASE + "/folha_pagamentos"}


def pagina_pessoa(bruto, obrig, total):
    return f"""<div class="tipo-folha adiantamento"><table><tr><td><strong> Total Bruto </strong></td><td></td>
<td><strong> 5.124,73 </strong></td></tr></table></div>
<div class="tipo-folha salario"><table><tr><td> SUBSIDIOS </td><td>30,00</td><td>{bruto}</td></tr>
<tr><td> <strong> Total Bruto </strong> </td> <td align="right"> </td> <td align="right"> <strong> {bruto} </strong> </td></tr>
<tr><td> Descontos ObrigatÃ³rios </td> <td align="right"> </td> <td align="right"> {obrig} </td></tr>
<tr><td> <strong> Total Descontos </strong> </td> <td align="right"> </td> <td align="right"> <strong> {total} </strong>
</td></tr></table></div>"""


class SessaoFalsa:
    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        c = url[len(BASE) + 1:]
        if c == "folha_pagamentos":
            corpo = ('<select id="FiltroInstituicao"><option value="1">CAMARA MUNICIPAL DE NOVO HAMBURGO</option>'
                     "</select>")
        elif c == "folha_pagamentos/getAnos/1":
            corpo = json.dumps({"2026": "2026"})
        elif c == "folha_pagamentos/getMeses/2026/1":
            corpo = json.dumps({"10": "10", "11": "11"})
        elif c == "folha_pagamentos/pesquisar":
            linhas = [{"id": "50439", "cell": ["1955", "AGENOR", "VEREADOR", "VEREADORES"]},
                      {"id": "1", "cell": ["1956", "BELTRANO", "PRESIDENTE", "VEREADORES"]},
                      {"id": "2", "cell": ["1971", "ASSESSOR", "COORDENADOR DE GABINETE", "CARGOS EM COMISSAO"]}]
            corpo = json.dumps({"page": "1", "total": "1", "records": "3", "rows": linhas})
        elif c.startswith("folha_pagamentos/view/"):
            corpo = pagina_pessoa("13.665,94", "3.565,75", "12.570,48")
        else:
            return 404, "", b""
        return 200, "text/html", corpo.encode()


class TestEcidade(unittest.TestCase):
    def test_base(self):
        self.assertEqual(ecidade.base(ORGAO["link"]), BASE)
        self.assertEqual(ecidade.base(BASE + "/folha_pagamentos/view/1"), BASE)

    def test_valores_do_bloco_salario(self):
        self.assertEqual(ecidade.valores(pagina_pessoa("13.665,94", "3.565,75", "12.570,48")), (13665.94, 3565.75))
        self.assertEqual(ecidade.valores("<html></html>"), (None, None))

    def test_pessoas_nos_dois_formatos(self):
        r = {"rows": [{"id": 7, "cell": ["1", "A", "VEREADOR", "VEREADORES"]},
                      {"id": 8, "nome": "B", "cargo": "PREFEITO", "lotacao": "GAB", "vinculo": "X", "totalBruto": "1,00"}]}
        p = ecidade.pessoas(r)
        self.assertEqual([(x["id"], x["nome"], x["cargo"]) for x in p], [("7", "A", "VEREADOR"), ("8", "B", "PREFEITO")])

    def test_coleta(self):
        s = SessaoFalsa()
        linhas, resumo = ecidade.coletar(ORGAO, 12, s)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas if x.competencia == "2026-11"],
                         [("2026-11", "AGENOR", "VEREADOR", 13665.94, 10100.19),
                          ("2026-11", "BELTRANO", "VEREADOR (PRESIDENTE)", 13665.94, 10100.19)])
        # só a página dos vereadores é aberta
        self.assertFalse(any(u.endswith("/view/2") for u, _ in s.pedidos))


if __name__ == "__main__":
    unittest.main()
