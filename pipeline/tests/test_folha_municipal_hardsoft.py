"""Testes do robô da Hardsoft (folha_municipal/robos/hardsoft.py), sem rede: páginas falsas no formato do portal,
com nomes inventados.

    uv run -q python -m unittest tests.test_folha_municipal_hardsoft
"""

from __future__ import annotations

import re
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import hardsoft

BASE = "https://transparencia-cidadetestepm.hardsoftsistemas.com"


def _funcoes(ano, mes, linhas):
    """A "Folha Por Função", com o mesmo id repetido com descrições de outras entidades, como no portal."""
    trs = "".join(f"""<tr><td class="text-center">{cod}</td><td><span class="fw-bold">{desc}</span></td>
        <td class="text-center">1</td><td class="text-end">R$ 1.802.110,74</td><td class="text-end">R$ 1,00</td>
        <td class="text-end fw-bold">R$ 1,00</td><td class="text-center">
        <a href="{BASE}/pessoal/folha/detalhes/funcao/{ano}/{mes}/{i}" class="btn">Detalhar</a></td></tr>"""
                  for i, cod, desc in linhas)
    return f"<table><thead><tr><th>Código</th><th>Descrição</th></tr></thead><tbody>{trs}</tbody></table>"


FUNCOES = [("1", "0001", "AGENTE DE PORTARIA"), ("1", "0001", "PREFEITO"), ("1", "0001", "VEREADOR"),
           ("2", "0002", "VICE PREFEITO"), ("2", "0002", "VEREADORES"), ("3", "0001", "PREFEITO"),
           ("11", "0011", "VICE PREFEITO"), ("40", "0040", "MOTORISTA")]

PESSOAS = {"1": [("FULANA PREFEITA", 501)], "2": [("CICRANO VICE", 502)], "3": [("BELTRANA SECRETARIA", 503)],
           "11": [], "40": [("MOTORISTA TESTE", 504)]}

CARGOS = {501: "PREFEITO", 502: "VICE PREFEITO", 503: "SECRETARIO MUNICIPAL", 504: "MOTORISTA"}


def _detalhes(ano, mes, gente):
    trs = "".join(f"""<tr><td>12</td><td>000{n}</td><td>{nome}</td><td>01/01/2025</td><td>R$ 35.296,06</td>
        <td>R$ 24.553,70</td><td>R$ 10.742,36</td><td><a href="{BASE}/pessoal/folha/contracheque/{ano}/{mes}/{n}">
        Contracheque</a></td></tr>""" for nome, n in gente)
    return f"""<h5>Período: {mes:02d}/{ano}</h5><table><thead><tr><th>Inscrição</th><th>Matrícula</th>
        <th>Nome do Servidor</th><th>Admissão</th><th>Proventos</th><th>Descontos</th><th>Líquido</th><th>Ação</th>
        </tr></thead><tbody>{trs}</tbody></table>"""


def _contracheque(n, mes, ano=2026):
    if (ano, mes) == (2026, 12):   # dezembro em andamento: só o 13º
        eventos = [("0003", "13º SALARIO", "12,00", "17.648,03", "-")]
        mes = 0
    else:
        eventos = [("0001", "VENCIMENTO BÁSICO", "30,00", "17.648,03", "-")]
    if mes == 7:
        eventos.append(("0038", "13º PRIMEIRA PARC.", "6,00", "8.824,02", "-"))
    if mes == 11:
        eventos.append(("0037", "13º SALÁRIO", "12,00", "17.648,03", "-"))
    if mes == 10:
        eventos.append(("0070", "ADIANTAMENTO SALARIAL", "0,00", "500,00", "-"))
    eventos += [("0619", "IRRF ATIVOS", "55,00", "-", "7.137,62"), ("***", "Informações Privadas", "-", "-", "15,00")]
    trs = "".join(f"""<tr><td class="text-center">{a}</td><td>{b}</td><td class="text-center">{c}</td>
        <td class="text-end">{d}</td><td class="text-end text-danger">{e}</td></tr>""" for a, b, c, d, e in eventos)
    return f"""<div class="small">Cargo / Função</div>
        <div class="fw-bold">{CARGOS[n]}</div>
        <table class="table"><thead><tr><th>CÓD</th><th>DESCRIÇÃO DO EVENTO</th><th>REF.</th><th>VENCIMENTOS</th>
        <th>DESCONTOS</th></tr></thead><tbody>{trs}</tbody>
        <tfoot><tr class="fw-bold"><td colspan="3" class="text-end">TOTAIS</td><td class="text-end">R$ 35.296,06</td>
        <td class="text-end text-danger">R$ 24.553,70</td></tr></tfoot></table>"""


class PortalFalso:
    """Prefeitura de Cidade Teste: folha publicada até 11/2026; dezembro/2026 só com o 13º; depois, ninguém."""

    def __init__(self):
        self.pedidos = []

    def texto(self, url, form=None, **kw):
        self.pedidos.append(url)
        m = re.search(r"exercicio=(\d+)&mes=(\d+)", url)
        if m:
            return _funcoes(m.group(1), m.group(2), FUNCOES)
        m = re.search(r"/detalhes/funcao/(\d+)/(\d+)/(\d+)$", url)
        if m:
            ano, mes, i = int(m.group(1)), int(m.group(2)), m.group(3)
            return _detalhes(ano, mes, [] if (ano, mes) > (2026, 12) else PESSOAS[i])
        m = re.search(r"/contracheque/(\d+)/(\d+)/(\d+)$", url)
        if m:
            return _contracheque(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        raise AssertionError(url)


ORGAO = {"ibge": "4300000", "uf": "RS", "municipio": "Cidade Teste", "orgao": "prefeitura",
         "empresa": "outra:hardsoftsistemas.com", "link": BASE + "/pessoal/folha/funcao/", "site": ""}


class Hardsoft(unittest.TestCase):
    def test_coleta(self):
        p = PortalFalso()
        linhas, resumo = hardsoft.coletar(ORGAO, 12, s=p, hoje=date(2026, 12, 7))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        self.assertEqual(len(linhas), 24)
        pref = {l.competencia: l for l in linhas if l.mandato == "prefeito"}
        self.assertEqual(pref["2026-09"].bruto, 17648.03)
        self.assertEqual(pref["2026-09"].liquido, 10742.36)
        # novembro: o 13º sai do bruto e o líquido fica vazio (os descontos vêm somados)
        self.assertEqual((pref["2026-11"].bruto, pref["2026-11"].liquido), (17648.03, None))
        # outubro: o adiantamento sai do bruto, o líquido fica
        self.assertEqual((pref["2026-10"].bruto, pref["2026-10"].liquido), (17648.03, 10742.36))
        # julho: a primeira parcela do 13º também sai
        self.assertEqual((pref["2026-07"].bruto, pref["2026-07"].liquido), (17648.03, None))
        self.assertEqual(pref["2026-11"].empresa, "hardsoft")
        self.assertEqual(pref["2026-11"].fonte, BASE + "/pessoal/folha/funcao")
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito"})
        # a função 3 (descrição "PREFEITO", contracheque de secretário) só é aberta no primeiro mês com gente;
        # a do motorista nunca é aberta
        self.assertEqual(sum(1 for u in p.pedidos if re.search(r"/detalhes/funcao/\d+/\d+/3$", u)), 1)
        self.assertFalse(any(u.endswith("/40") for u in p.pedidos))
        self.assertFalse(any(u.endswith("/contracheque/2026/10/503") for u in p.pedidos))

    def test_camara_nao_pega_prefeito(self):
        # a lista da prefeitura tem descrições "VEREADOR" (de outra entidade), mas ninguém é vereador
        with self.assertRaises(SemConsulta):
            hardsoft.coletar(dict(ORGAO, orgao="camara"), 3, s=PortalFalso(), hoje=date(2026, 12, 7))

    def test_sem_folha(self):
        class Vazio(PortalFalso):
            def texto(self, url, form=None, **kw):
                return "<html>nada</html>"
        with self.assertRaises(SemConsulta):
            hardsoft.coletar(ORGAO, 12, s=Vazio(), hoje=date(2026, 12, 7))

    def test_link_de_outro_portal(self):
        with self.assertRaises(SemConsulta):
            hardsoft.base_do_link("https://sistemas.hardsoftsfa.com.br/cacequi/")
        self.assertEqual(hardsoft.base_do_link("https://transparencia-cacequicm.hardsoftsistemas.com/pessoal/folha/"),
                         "https://transparencia-cacequicm.hardsoftsistemas.com")

    def test_valores(self):
        cc = hardsoft.contracheque(_contracheque(501, 11))
        self.assertEqual(cc["cargo"], "PREFEITO")
        self.assertEqual(cc["proventos"], 35296.06)
        self.assertEqual(len(cc["eventos"]), 4)
        p = {"proventos": 35296.06, "liquido": 10742.36}
        self.assertEqual(hardsoft.valores(p, cc), (17648.03, None))
        self.assertEqual(hardsoft.valores(p, {"eventos": []}), (35296.06, 10742.36))


if __name__ == "__main__":
    unittest.main()
