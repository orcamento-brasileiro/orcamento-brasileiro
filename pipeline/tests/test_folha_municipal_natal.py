"""Robô do portal da Prefeitura do Natal, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import natal

ORGAO = {"uf": "RN", "municipio": "Natal", "orgao": "prefeitura", "ibge": "2408102",
         "link": "https://transparencia.natal.rn.gov.br/servidores"}
HOJE = date(2026, 12, 5)
ACAO = "7f" + "0" * 40
PAGINA = '<html><script src="/_next/static/chunks/a.js"></script><script src="/_next/static/chunks/b.js"></script>'
CHUNK_B = ('let e=(0,d.createServerReference)("%s",d.callServer,void 0,d.findSourceMapURL,"fetchServidoresAmplaBusca"),'
           'f=(0,d.createServerReference)("009d",d.callServer,void 0,d.findSourceMapURL,"fecthInstituicoes");' % ACAO)


def reg(nome, cargo, vinculo, ano, mes, proventos, descontos):
    return {"matricula": 1, "nome": nome, "cargo": cargo, "funcao": cargo, "vinculo": vinculo,
            "situacao_funcional": "ATIVO", "total_proventos": proventos, "total_descontos": descontos,
            "ano": ano, "mes": mes}


DADOS = {(2026, 11): [reg("PAULO EDUARDO DA COSTA FREIRE", "PREFEITO MUNICIPAL DO NATAL", "ELETIVO", 2026, 11, 41600,
                          6957.62),
                      reg("JOANNA DE OLIVEIRA GUERRA", "VICE PREFEITO", "ELETIVO", 2026, 11, 30160, 5527.62),
                      reg("ASSESSOR", "ASSIST GAB PREFEITO IV", "COMISSIONADO SEM VINCULO", 2026, 11, 3200, 272.58)],
         (2026, 10): [reg("PAULO EDUARDO DA COSTA FREIRE", "PREFEITO MUNICIPAL DO NATAL", "ELETIVO", 2026, 10, 41600,
                          6957.62)]}


class SessaoFalsa:
    def __init__(self):
        self.acoes = []

    def texto(self, url, form=None, **kw):
        if url == natal.URL:
            return PAGINA
        return CHUNK_B if url.endswith("b.js") else "nada aqui"

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.acoes.append(cabecalhos["next-action"])
        q = json_corpo[0]
        if (int(q["ano"]), q["mes"]) == (2026, 12):         # mês não publicado: a action dá erro
            return 500, "text/x-component", b'0:{"a":"$@1"}\n1:E{"digest":"2315068113"}\n'
        d = DADOS.get((int(q["ano"]), q["mes"]), [])
        corpo = '0:{"a":"$@1"}\n1:' + json.dumps({"paginacao": {"total_paginas": 1, "total_registros": len(d)},
                                                    "dados": d}) + "\n"
        return 200, "text/x-component", corpo.encode()


class TestNatal(unittest.TestCase):
    def test_coleta_so_os_eleitos(self):
        s = SessaoFalsa()
        linhas, resumo = natal.coletar(ORGAO, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "prefeito", "PAULO EDUARDO DA COSTA FREIRE", 41600.0, 34642.38),
                          ("2026-11", "vice-prefeito", "JOANNA DE OLIVEIRA GUERRA", 30160.0, 24632.38),
                          ("2026-10", "prefeito", "PAULO EDUARDO DA COSTA FREIRE", 41600.0, 34642.38)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual(set(s.acoes), {ACAO})        # o id da action veio dos scripts da página

    def test_sem_o_id_nos_scripts_usa_o_conhecido(self):
        class Sem(SessaoFalsa):
            def texto(self, url, form=None, **kw):
                return PAGINA if url == natal.URL else ""
        s = Sem()
        natal.coletar(ORGAO, 1, s, hoje=HOJE)
        self.assertEqual(set(s.acoes), {natal.ACAO_CONHECIDA})

    def test_outro_erro_do_portal_nao_vira_mes_vazio(self):
        class Quebrado(SessaoFalsa):
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                return 502, "text/html", b"<html>Bad Gateway</html>"
        with self.assertRaises(ConnectionError):
            natal.coletar(ORGAO, 12, Quebrado(), hoje=HOJE)

    def test_camara_nao_esta_no_portal(self):
        with self.assertRaises(SemConsulta):
            natal.coletar({**ORGAO, "orgao": "camara"}, 12, SessaoFalsa(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
