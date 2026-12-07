"""Testes do robô do gestaofiscal.org (folha_municipal/robos/gestaofiscal.py), sem rede: páginas falsas no formato
do portal (nomes inventados; os códigos do Detalhe são inventados, não são CPF).

    uv run -q python -m unittest tests.test_folha_municipal_gestaofiscal
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gestaofiscal, sts

INICIO = """<html><form class="form" action="/cidadeteste/servidores" id="form_servidores" method="post">
<input type="hidden" name="_token" value="TOKEN9" />
<input type="hidden" name="mes_referencia" id="mes_referencia" value="12/2026" />
<select name="ano" class="form-control" id="ano"><option value="2026" selected>2026</option>
<option value="2025">2025</option></select>
<select id='tipo_vinculo' class="form-control" name="tipo_vinculo"><option value="Todos">Todos</option>
<option value='Efetivos' >Efetivos</option><option value='Eletivos' >Eletivos</option></select>
<select id="cargo" class="form-control select2-filtro" name="cargo"><option value="Todos">Todos</option>
<option value="VEREADOR" >VEREADOR</option></select>
</form></html>"""

CODIGOS = {"JOANA TESTE": "Q09ESUdPMQ==", "PEDRO EXEMPLO": "Q09ESUdPMg==", "ANA DIGITADORA": "Q09ESUdPMw=="}


def _lista(pessoas, mes, ano):
    trs = "".join(f"""<tr><td>***.123.456-**</td><td>{nome}</td><td>{cargo}</td><td>VEREADORES</td><td>30</td>
        <td>01/01/2025</td><td></td><td class="th-c"><input type="button" name="detalhe" value="Detalhe"
        onclick="detalheServidor('{CODIGOS[nome]}', 'TUFUUklDVUxB', '{mes:02d}', '{ano}')"></td></tr>"""
                  for nome, cargo in pessoas)
    return f"""<table class="table table-sm"><thead><tr class="bg-info"><th>CPF</th><th>Nome</th><th>Cargo</th>
        <th>Lotação</th><th>Jornada Semanal</th><th>Data Admissão</th><th>Data Demissão</th>
        <th class="th-c">Funções</th></tr></thead><tbody>{trs}</tbody></table>
        <div class="pg-total">Total: <b>{len(pessoas)}</b> - Mostrando <b>50</b> por página</div>"""


def _detalhe(bruto, liquido, decimo=False):
    extra = ("<tr><td>13&ordm; Sal&aacute;rio</td><td class=\"col-valor\">RS 6.600,00</td>"
             "<td class=\"col-valor\">RS 0,00</td><td class=\"col-valor\">RS 6.600,00</td></tr>") if decimo else ""
    return f"""<table class="table table-sm"><tbody><tr><th>Cpf</th><td>***.123.456-**</td></tr>
        <tr><th>Tipo de Vínculo</th><td>Eletivos</td></tr></tbody></table>
        <table class="table table-sm table-striped tabela-folha tabela-folha-detalhada sem-detalhamento"><tbody>
        <tr><td><b>Tipo folha</b></td><td><b>Remuneração</b></td><td><b>Descontos</b></td><td><b>Valor líquido</b></td></tr>
        <tr><td>Normal</td><td class="col-valor">RS {bruto}</td><td class="col-valor">RS 1.000,00</td>
            <td class="col-valor">RS {liquido}</td></tr>{extra}</tbody></table>"""


class PortalFalso(sts.Http):
    """A Câmara de Cidade Teste no gestaofiscal.org: folha até 09/2026, dois vereadores e uma digitadora."""

    def __init__(self):
        super().__init__(pausa=0)
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        assert url.startswith("https://gestaofiscal.org/cidadeteste/"), url
        if url.endswith("/servidores?situacao_status=A"):
            return 200, INICIO.encode()
        if url.endswith("/servidores") and corpo:
            assert corpo["_token"] == "TOKEN9" and corpo["tipo_vinculo"] == "Eletivos"
            ano, mes = int(corpo["ano"]), int(corpo["mes"])
            if (ano, mes) > (2026, 9):
                return 200, _lista([], mes, ano).encode()
            return 200, _lista([("JOANA TESTE", "VEREADOR PRESIDENTE"), ("PEDRO EXEMPLO", "VEREADOR"),
                                ("ANA DIGITADORA", "Digitador")], mes, ano).encode()
        if "/servidores/detalhe?" in url:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            assert q["cpf"][0] != CODIGOS["ANA DIGITADORA"], "abriu o Detalhe de quem não é eleito"
            if q["cpf"][0] == CODIGOS["JOANA TESTE"]:
                return 200, _detalhe("8.100,00", "3.958,93", decimo=q["mes"][0] == "12").encode()
            return 200, _detalhe("5.400,00", "4.692,85").encode()
        return 404, b""


ORGAO = {"ibge": "2200000", "uf": "PI", "municipio": "Cidade Teste", "orgao": "camara",
         "empresa": "outra:gestaofiscal.org", "link": "https://gestaofiscal.org/cidadeteste/servidores",
         "site": "https://cidadeteste.pi.leg.br/"}


class GestaoFiscal(unittest.TestCase):
    def test_coleta(self):
        p = PortalFalso()
        linhas, resumo = gestaofiscal.coletar(ORGAO, 12, s=sts.Sts("https://gestaofiscal.org/cidadeteste", p),
                                              hoje=date(2026, 12, 7))
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR PRESIDENTE")
        self.assertEqual(len(linhas), 24)
        self.assertEqual(sorted({l.competencia for l in linhas})[0], "2025-10")
        joana = [l for l in linhas if l.nome == "JOANA TESTE" and l.competencia == "2025-12"][0]
        self.assertEqual((joana.mandato, joana.bruto, joana.liquido), ("vereador", 8100.0, 3958.93))
        self.assertIn("13", joana.situacao)   # o 13º fica de fora do valor e só é anotado
        self.assertEqual(joana.fonte, "https://gestaofiscal.org/cidadeteste/servidores")
        # os códigos do Detalhe (CPF em base64 no portal de verdade) não vão para nenhuma linha nem para o resumo
        for cod in CODIGOS.values():
            self.assertFalse(any(cod in str(v) for l in linhas for v in vars(l).values()))
            self.assertNotIn(cod, str(resumo))
        detalhes = [u for u, _ in p.pedidos if "/detalhe?" in u]
        self.assertEqual(len(detalhes), 24)   # só para os dois vereadores, nunca para a digitadora

    def test_link_de_outro_portal(self):
        with self.assertRaises(SemConsulta):
            gestaofiscal.coletar(dict(ORGAO, link="https://outro.pi.gov.br/cidadeteste/servidores"), 12)

    def test_sem_formulario(self):
        class SemForm(PortalFalso):
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, b"<html>pagina sem a consulta</html>"
        with self.assertRaises(SemConsulta):
            gestaofiscal.coletar(ORGAO, 12, s=sts.Sts("https://gestaofiscal.org/cidadeteste", SemForm()),
                                 hoje=date(2026, 12, 7))

    def test_base(self):
        self.assertEqual(gestaofiscal.base_do_link("https://gestaofiscal.org/fronteiras/servidores"),
                         "https://gestaofiscal.org/fronteiras")


if __name__ == "__main__":
    unittest.main()
