"""Testes do robô do GCASP (e da JL Soft, que passa a ele), sem rede: as opções do cliente e os motivos.

    uv run -q python -m unittest tests.test_folha_municipal_gcaspp
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gcaspp

ORGAO = {"ibge": "3526209", "uf": "SP", "municipio": "Juquitiba", "orgao": "prefeitura",
         "link": "https://transparencia.juquitiba.sp.gov.br/home"}


def home(exibe: bool, folha: bool = True) -> str:
    estado = {"ClienteNome": "PREFEITURA DE JUQUITIBA", "ClienteFolhaFlag": folha,
              "ClienteExibeSalarioFlag": exibe, "ClienteExibeSalarioBrutoFlag": exibe}
    return f'<html><title>GCASP</title><input type="hidden" name="GXState" value=\'{json.dumps(estado)}\'></html>'


class Sessao:
    def __init__(self, paginas):
        self.paginas = paginas

    def texto(self, url, form=None, **kw):
        if url not in self.paginas:
            raise ConnectionError(url)
        return self.paginas[url]


class TesteGcaspp(unittest.TestCase):
    def test_ler_cliente(self):
        c = gcaspp.ler_cliente(home(False))
        self.assertEqual(c["ClienteNome"], "PREFEITURA DE JUQUITIBA")
        self.assertIs(c["ClienteExibeSalarioFlag"], False)
        with self.assertRaisesRegex(SemConsulta, "não é um portal GCASP"):
            gcaspp.ler_cliente("<html>outra coisa</html>")

    def test_salario_escondido(self):
        s = Sessao({"https://transparencia.juquitiba.sp.gov.br/home": home(False)})
        with self.assertRaisesRegex(SemConsulta, "sem nenhum valor"):
            gcaspp.coletar(ORGAO, 12, s)

    def test_salario_visivel_sem_leitor(self):
        s = Sessao({"https://transparencia.juquitiba.sp.gov.br/home": home(True)})
        with self.assertRaisesRegex(SemConsulta, "GeneXus"):
            gcaspp.coletar(ORGAO, 12, s)

    def test_sem_folha(self):
        s = Sessao({"https://transparencia.juquitiba.sp.gov.br/home": home(True, folha=False)})
        with self.assertRaisesRegex(SemConsulta, "não publica a folha"):
            gcaspp.coletar(ORGAO, 12, s)


if __name__ == "__main__":
    unittest.main()
