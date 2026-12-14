"""Testes do robô da Câmara do Rio de Janeiro, sem rede: respostas recortadas do Scriptcase da Câmara (10/2026).

    uv run -q python -m pytest tests/test_folha_municipal_cmrio.py
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.robos import cmrio as c

TELA = '<form name="F1"><input type="hidden" name="script_case_init" value="4464"></form>'

# Resposta do AJAX ao escolher o mês: com folha (o iframe traz o glo_idFolha) e sem folha.
AJAX_COM = (r"""+:var res = '{\"fldList\":[{\"fldName\":\"cmp_resumo\",\"valList\":[{\"value\":\"<iframe src=\'\\/"""
            r"""scriptcase\\/sistemas\\/contracheque\\/Cons_ExportarServidoresFolha\\/?script_case_init=4464&nmgp_"""
            r"""url_saida=\\/scriptcase\\/sistemas\\/contracheque\\/Ctrl_Pesquisa\\/&nmgp_parms=glo_idFolha*scin201"""
            r"""*scoutopcao*scininicio*scoutglo_filtro*scin1*scout\'><\\/iframe>\"}]}]}'; res;""")
AJAX_SEM = (r"""+:var res = '{\"fldList\":[{\"fldName\":\"cmp_resumo\",\"valList\":[{\"value\":\"<h1 style=\'color: """
            r"""#FF0000;\'>Por favor selecione a folha que deseja exibir.<\\/h1>\"}]}]}'; res;""")

GRADE = '<form name="F3"><input type="hidden" name="script_case_init" value="9402"/></form>'
EXPORTACAO = ('<iframe style="width: 1px; height: 1px; border-width: 0;" src="index.php?nmgp_opcao=csv&amp;'
              'nm_delim_line=1&amp;nm_label_csv=S&amp;SC_module_export=grid&amp;script_case_init=9402&amp;'
              'pbmd5=2743229098a24bc6d5a287f759ea0c57">')
PROGRESSO = {"steps": 2246, "count": 2246, "message": "Arquivo gerado com sucesso", "complete": True,
             "link": "/scriptcase/tmp/sc_csv_20261214123325_53_Cons_ExportarServidoresFolha.csv"}

# Exportação CSV de 10/2026 (latin-1), recortada: vereadores e dois servidores.
CSV = """"Nome";"Vinculo";"Simbolo";"Cargo";"Remuneracao Liquida"
"ABRAAO DE SOUZA RAPOSO";"Livre Nomeação e Exoneração";"DAS-6D";"ASSISTENTE I D";"R$ 1.604,40"
"ADEJAIR SANCHES DE AGUIAR";"VEREADOR";"";"";"R$ 16.331,44"
"ADILSON NASCIMENTO ROLIM";"ASSISTENTE TÉCNICO LEGISLATIVO";"";"";"R$ 21.578,78"
"ALANA DE OLIVEIRA PASSOS DE SOUZA";"VEREADOR";"";"";"R$ 19.101,09"
"GILBERTO DE OLIVEIRA LIMA";"VEREADOR";"";"";"R$ 18.470,81"
"PAULO SANTOS MESSINA";"VEREADOR";"";"";"R$ 1.368,12"
"""


class SessaoFalsa:
    """Responde como o Scriptcase: a tela, o AJAX (só 10/2026 tem folha), a grade, a exportação e o CSV."""

    def __init__(self):
        self.pedidos = []

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        if url == c.TELA and form is None:
            return 200, "text/html", TELA.encode("latin-1")
        if url == c.TELA:
            args = [v for k, v in form if k == "rsargs[]"]
            assert args[2:] == ["1", "", "4464"], args
            return 200, "text/html", (AJAX_COM if args[:2] == ["2026", "10"] else AJAX_SEM).encode("latin-1")
        if url.startswith(c.GRADE + "?"):
            assert "glo_idFolha*scin201*" in url
            return 200, "text/html", GRADE.encode("latin-1")
        if url.endswith("_export_ctrl.php"):
            assert form["nmgp_opcao"] == "csv" and form["script_case_init"] == "9402"
            return 200, "text/html", EXPORTACAO.encode("latin-1")
        if url.startswith(c.GRADE + "index.php?"):
            return 200, "text/html", b"<html></html>"
        if url.endswith("sc_pb_2743229098a24bc6d5a287f759ea0c57.txt"):
            return 200, "text/plain", json.dumps(PROGRESSO).encode()
        if url.endswith(PROGRESSO["link"]):
            return 200, "text/csv", CSV.encode("latin-1")
        raise AssertionError(url)


class TestCmRio(unittest.TestCase):
    def test_partes(self):
        self.assertEqual(c.script_case_init(TELA), "4464")
        self.assertEqual(c.id_folha(AJAX_COM), "201")
        self.assertIsNone(c.id_folha(AJAX_SEM))
        src, md5 = c.arquivo_de_progresso(EXPORTACAO)
        self.assertTrue(src.startswith("index.php?nmgp_opcao=csv&nm_delim_line=1&"))
        self.assertEqual(md5, "2743229098a24bc6d5a287f759ea0c57")

    def test_csv_so_vereadores(self):
        regs = c.ler_csv(CSV)
        self.assertEqual([r["nome"] for r in regs], ["ADEJAIR SANCHES DE AGUIAR", "ALANA DE OLIVEIRA PASSOS DE SOUZA",
                                                     "GILBERTO DE OLIVEIRA LIMA", "PAULO SANTOS MESSINA"])
        self.assertEqual(regs[1], {"nome": "ALANA DE OLIVEIRA PASSOS DE SOUZA", "cargo": "VEREADOR", "bruto": None,
                                   "liquido": 19101.09})

    def test_coletar(self):
        orgao = {"uf": "RJ", "municipio": "Rio de Janeiro", "orgao": "camara", "ibge": "3304557"}
        s = SessaoFalsa()
        linhas, resumo = c.coletar(orgao, 1, s=s, hoje=date(2026, 12, 14))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 1)
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertEqual(len(linhas), 4)
        alana = next(x for x in linhas if x.nome.startswith("ALANA"))
        self.assertEqual((alana.mandato, alana.competencia, alana.bruto, alana.liquido, alana.empresa),
                         ("vereador", "2026-10", None, 19101.09, "cmrio"))
        # dez e nov/2026 sem folha na resposta falsa: o robô pula e acha outubro
        self.assertEqual(sum(1 for u, f in s.pedidos if u == c.TELA and f), 3)

    def test_prefeitura_nao(self):
        with self.assertRaises(c.SemConsulta):
            c.coletar({"orgao": "prefeitura"}, 1, s=SessaoFalsa())


if __name__ == "__main__":
    unittest.main()
