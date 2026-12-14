"""Robô do portal próprio da Prefeitura de Maricá (Laravel/e-cidade), sem rede: respostas falsas do portal."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import marica

ORGAO = {"uf": "RJ", "municipio": "Maricá", "orgao": "prefeitura", "ibge": "3302700",
         "empresa": "marica", "link": marica.BASE}

PAGINA = ('<meta name="csrf-token" content="tok">'
          '<select name="institution"><option value="">Selecione</option>'
          '<option value="17">PREFEITURA MUNICIPAL DE MARICA</option>'
          '<option value="18">COMPANHIA DE CULTURA E TURISMO DE MARICA</option></select>')
CFG = ('<select name="year"><option value="2026">2026</option><option value="2025">2025</option></select>'
       '<select name="bond"><option value="">TODOS</option>'
       '<option value="EXERCENTE DE MANDATO ELETIVO">EXERCENTE DE MANDATO ELETIVO</option></select>'
       '<select name="office"><option value="">TODOS</option><option value="PREFEITO">PREFEITO</option>'
       '<option value="VICE-PREFEITO">VICE-PREFEITO</option></select>')

# (ano, mês) -> (nome, cargo, vencimento, descontos)
FOLHA = {
    (2026, 11): [("WASHINGTON LUIZ CARDOSO SIQUEIRA", "PREFEITO", "R$28.474,30", "R$7.585,92"),
                 ("JOAO MAURICIO DE FREITAS", "VICE-PREFEITO", "R$18.982,87", "R$5.027,91")],
    (2026, 10): [("WASHINGTON LUIZ CARDOSO SIQUEIRA", "PREFEITO", "R$28.474,30", "R$7.585,92"),
                 ("JOAO MAURICIO DE FREITAS", "VICE-PREFEITO", "R$18.982,87", "R$5.027,91")],
    (2025, 12): [("WASHINGTON LUIZ CARDOSO SIQUEIRA", "PREFEITO", "R$28.474,30", "R$7.559,49")],
}


def _tabela(linhas, ano, mes):
    ths = ["Matrícula", "Nome", "Cargo", "Lotação", "Admissão", "Exoneração/Inativação", "Competência",
           "CH Mensal", "Vencimento", "Descontos", "Detalhar"]
    h = "<table><thead><tr>" + "".join(f"<th>{t}</th>" for t in ths) + "</tr></thead><tbody>"
    for nome, cargo, bruto, desc in linhas:
        cel = ["1", nome, cargo, "GABINETE", "01/01/2025", "N/A", f"{mes:02d}/{ano}", "200", bruto, desc, ""]
        h += "<tr>" + "".join(f"<td>{c}</td>" for c in cel) + "</tr>"
    return h + "</tbody></table>"


class SessaoFalsa:
    def __init__(self, folha=FOLHA):
        self.folha, self.csrf, self.ano, self.pedidos = folha, "", None, []

    def pedir(self, url, dados=None, metodo=None):
        self.pedidos.append((metodo, url, dados))
        if url == marica.BASE and metodo is None:
            return 200, PAGINA
        if url.endswith("/configurar-pesquisa"):
            if dados and dados.get("whatHasChanged") == "year":
                self.ano = int(dados["year"])
            return 200, CFG
        if url.endswith("/pesquisar"):
            ano, mes = self.ano, int(dados["month"])
            regs = self.folha.get((ano, mes), [])
            if dados.get("bond"):
                regs = [r for r in regs if r[1] in ("PREFEITO", "VICE-PREFEITO")]
            return 200, _tabela([(r[0], r[1], r[2], r[3]) for r in regs], ano, mes)
        raise AssertionError(url)


class TestMarica(unittest.TestCase):
    def test_coleta_prefeito_e_vice(self):
        s = SessaoFalsa()
        linhas, resumo = marica.coletar(ORGAO, 2, s)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        por = {(l.competencia, l.cargo): l for l in linhas}
        prefeito = por[("2026-11", "PREFEITO")]
        self.assertEqual((prefeito.mandato, prefeito.nome, prefeito.bruto, prefeito.liquido),
                         ("prefeito", "WASHINGTON LUIZ CARDOSO SIQUEIRA", 28474.30, 20888.38))
        vice = por[("2026-11", "VICE-PREFEITO")]
        self.assertEqual((vice.mandato, vice.bruto, vice.liquido), ("vice-prefeito", 18982.87, 13954.96))
        self.assertEqual(prefeito.fonte, marica.BASE)
        # a instituição é a Prefeitura (17), não a companhia (18), e o ano foi configurado antes da pesquisa
        self.assertTrue(any(d and d.get("institutionId") == "17" for _, _, d in s.pedidos))
        self.assertTrue(any(d and d.get("whatHasChanged") == "year" for _, _, d in s.pedidos))

    def test_sem_folha_vira_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            marica.coletar(ORGAO, 2, SessaoFalsa(folha={}))

    def test_le_valores_em_reais(self):
        self.assertEqual(marica._num("R$28.474,30"), 28474.30)
        self.assertIsNone(marica._num("N/A"))


if __name__ == "__main__":
    unittest.main()
