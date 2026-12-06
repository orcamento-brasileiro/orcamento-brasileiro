"""Testes do robô das tabelas wpDataTables da folha (Câmara de Serra dos Aimorés), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_wpdatatables
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import wpdatatables as wd

HOJE = date.today()
CAM = {"ibge": "3166709", "uf": "MG", "municipio": "Serra dos Aimorés", "orgao": "camara",
       "empresa": "wpdatatables-folha", "link": f"https://cmsa.mg.gov.br/folha-de-pagamento-{HOJE.year}/"}


def tabela(mes, ano, linhas):
    corpo = "".join(f"<tr><td>{m}</td><td>1</td><td>01/11/2026</td><td>{n}</td><td>***.123.456-**</td><td>{c}</td>"
                    f"<td>{v}</td></tr>" for m, n, c, v in linhas)
    return (f'<h2 class="wpdt-c" id="wdt-table-title-76">Salários Servidores {mes:02d}/{ano}</h2><table><thead><tr>'
            "<th>Matricula</th><th>wdt_ID</th><th>Mês/ano</th><th>Nome</th><th>CPF</th><th>Cargo</th><th>Valor</th>"
            f"</tr></thead><tbody>{corpo}</tbody></table>")


PAGINA = tabela(HOJE.month, HOJE.year, [("18-0", "JOSE", "Vereador", "2.642,10"),
                                        ("15-0", "MARCELO", "Presidente da Câmara", "3.753,15"),
                                        ("5-3", "ANA", "Assessor Especial", "6.038,47"),
                                        ("9-0", "PEDRO", "Vereador", "45.947.000,00")])


class SessaoFalsa:
    def pedir(self, url, **kw):
        if url.endswith(f"-{HOJE.year}/"):
            return 200, "text/html", PAGINA.encode()
        return 404, "text/html", b""


class TestWpDataTables(unittest.TestCase):
    def test_tabelas_sem_cpf(self):
        t = wd.tabelas(PAGINA)[(HOJE.year, HOJE.month)]
        self.assertEqual([(x["nome"], x["liquido"]) for x in t],
                         [("JOSE", 2642.10), ("MARCELO", 3753.15), ("ANA", 6038.47), ("PEDRO", None)])
        self.assertNotIn("123", repr(t))

    def test_coletar(self):
        linhas, resumo = wd.coletar(CAM, 1, SessaoFalsa())
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto, x.liquido) for x in linhas),
                         [("JOSE", "vereador", None, 2642.10), ("MARCELO", "vereador", None, 3753.15),
                          ("PEDRO", "vereador", None, None)])
        self.assertEqual(resumo["ultimo_mes"], f"{HOJE.year}-{HOJE.month:02d}")


if __name__ == "__main__":
    unittest.main()
