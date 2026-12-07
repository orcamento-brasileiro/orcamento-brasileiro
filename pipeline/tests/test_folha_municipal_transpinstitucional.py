"""Robô do Transparência Institucional sem rede: a página do portal com o iframe e a folha do gestaotransparente.com."""

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transpinstitucional as ti

CAB = ["Folha", "Nome", "Cpf", "Matrícula", "Status", "Data de Admissão", "Data de Demissão", "Cargo",
       "Lotação - Vinculo", "Lotação - Local de Trabalho", "Regime de Trabalho", "Natureza", "Tipo de Vínculo",
       "Remuneração Total", "Descontos", "Remuneração Líquida", "Carga Horária", "Data de Nomeação",
       "Data de Exercício", "Data de Posse", "Número do Edital", "Ano do Edital"]

PORTAL = ('<div class="css-meio-coluna-2"><p><iframe src="https://gestaotransparente.com/servidor_cm.php?id=7" '
          'title="Servidores"></iframe></p></div>')


def _linha(folha, nome, cargo, bruto, liquido, status="ATIVO"):
    return [folha, nome, "XXX.123.456-XX", "000000000000001", status, "2025-01-01", " - ", cargo, "VEREADORES",
            "SEDE", "ESTATUTÁRIO", "CARGO ELETIVO", "ELETIVOS", bruto, "0.00", liquido, "40", "2025-01-01",
            "2025-01-01", "2025-01-01", "000000", "2026"]


def _folha(ano: int, linhas: list, anos=(2026, 2025, 2024)) -> str:
    opcoes = "".join(f'<option value="{a}" {"selected" if a == ano else ""}>{a}</option>' for a in anos)
    th = "".join(f"<th>{c}</th>" for c in CAB)
    return (f'<h5> Última Atualização dos Dados: 31-10-2026</h5><form method="post"><select name="ano">{opcoes}'
            f'</select></form><table id="example"><thead><tr>{th}</tr></thead></table>'
            f"<script>\n const dataSet = {json.dumps(linhas)};\n $(document).ready(function(){{}});</script>")


class Falso(ti.Http):
    def __init__(self, paginas: dict):
        super().__init__(pausa=0, esperas=())
        self.paginas, self.pedidos = paginas, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        k = (url, (form or {}).get("ano"))
        return (200, self.paginas[k]) if k in self.paginas else (404, "")


def _orgao():
    return {"uf": "PI", "municipio": "Pavussu", "orgao": "camara", "ibge": "2207850",
            "empresa": ti.EMPRESAS[0], "link": "https://pavussu.transparenciainstitucional.com.br/servidores.php"}


FONTE = "https://gestaotransparente.com/servidor_cm.php?id=7"
BASE = "https://pavussu.transparenciainstitucional.com.br/servidores.php"


class TestTranspInstitucional(unittest.TestCase):
    def test_id_e_base(self):
        self.assertEqual(ti.id_do_orgao(PORTAL), "7")
        self.assertEqual(ti.base_do_portal("https://pavussu.transparenciainstitucional.com.br/servidores.php"),
                         "https://pavussu.transparenciainstitucional.com.br")
        with self.assertRaises(SemConsulta):
            ti.base_do_portal("https://www.pavussu.pi.leg.br/")

    def test_linhas_descartam_cpf(self):
        ls = ti.linhas_da_pagina(_folha(2026, [_linha("01/2026", "ANA", "VEREADOR", "4400.00", "3982.50")]))
        self.assertEqual(ls, [{"folha": "01/2026", "nome": "ANA", "status": "ATIVO", "cargo": "VEREADOR",
                               "bruto": "4400.00", "liquido": "3982.50"}])
        self.assertNotIn("XXX", json.dumps(ls))

    def test_competencia(self):
        self.assertEqual(ti._competencia("01/2026"), "2026-01")
        self.assertIsNone(ti._competencia("13/2025"))

    def test_coleta_dois_anos(self):
        l26 = []
        for m in range(1, 11):
            l26.append(_linha(f"{m:02d}/2026", "ANA", "VEREADOR PRESIDENTE", "6000.00", "5000.00"))
            l26.append(_linha(f"{m:02d}/2026", "JOSE", "VEREADOR(A)", "4400.00", "3982.50"))
            l26.append(_linha(f"{m:02d}/2026", "MARIA", "ASSESSOR(A) PARLAMENTAR", "1621.00", "1499.43"))
        # outubro: a 1ª parcela do 13º sem desconto vem junto; e a mesma linha repetida com status EXONERADO
        l26.append(_linha("10/2026", "ANA", "VEREADOR PRESIDENTE", "3000.00", "3000.00"))
        l26.append(_linha("10/2026", "JOSE", "VEREADOR(A)", "4400.00", "3982.50", status="EXONERADO"))
        l25 = [_linha(f"{m:02d}/2025", "ANA", "VEREADOR PRESIDENTE", "6000.00", "5000.00") for m in range(1, 13)]
        l25.append(_linha("13/2025", "ANA", "VEREADOR PRESIDENTE", "6000.00", "6000.00"))
        f = Falso({(BASE, None): PORTAL, (FONTE, None): _folha(None, l26), (FONTE, "2026"): _folha(2026, l26),
                   (FONTE, "2025"): _folha(2025, l25)})
        linhas, resumo = ti.coletar(_orgao(), 12, f)
        self.assertEqual([p[1] for p in f.pedidos], [None, None, {"ano": "2026"}, {"ano": "2025"}])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertIn("1 pagamento(s) a mais", resumo["consulta"])
        self.assertEqual(resumo["cargos"], "VEREADOR PRESIDENTE; VEREADOR(A)")
        ana = sorted((x.competencia, x.bruto) for x in linhas if x.nome == "ANA")
        self.assertEqual(len(ana), 12)
        self.assertEqual(ana[0], ("2025-11", 6000.0))
        self.assertIn(("2026-10", 6000.0), ana)
        jose = [x for x in linhas if x.nome == "JOSE"]
        self.assertEqual(len(jose), 10)
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertFalse(any(x.nome == "MARIA" for x in linhas))
        self.assertTrue(all(x.fonte == FONTE and x.orgao == "camara" for x in linhas))

    def test_escolher_pagamento_de_sempre(self):
        def r(c, b, l):
            return {"nome": "X", "competencia": c, "cargo": "VEREADOR", "bruto": b, "liquido": l, "status": "ATIVO"}
        brutas = [r("2026-01", 4300.0, 1970.28), r("2026-01", 4300.0, 3895.42), r("2026-02", 4300.0, 3895.42),
                  r("2026-03", 0.0, 0.0), r("2026-03", 4300.0, 3895.42)]
        esc, fora = ti.escolher(brutas)
        self.assertEqual(fora, 2)
        self.assertEqual([(x["competencia"], x["liquido"]) for x in esc],
                         [("2026-01", 3895.42), ("2026-02", 3895.42), ("2026-03", 3895.42)])

    def test_sem_iframe(self):
        f = Falso({(BASE, None): "<p>nada</p>"})
        with self.assertRaises(SemConsulta):
            ti.coletar(_orgao(), 12, f)

    def test_pagina_cortada_vira_erro(self):
        # com o site instável chega 200 com a página pela metade: não pode virar "ano sem folha"
        cortada = '<select name="ano"><option value="2026">2026</option></select><script> const dataSet = [["01/'
        f = Falso({(BASE, None): PORTAL, (FONTE, None): _folha(None, []), (FONTE, "2026"): cortada})
        with self.assertRaises(ConnectionError):
            ti.coletar(_orgao(), 12, f)

    def test_ano_errado_vira_erro(self):
        l = [_linha("01/2026", "ANA", "VEREADOR", "4400.00", "3982.50")]
        f = Falso({(BASE, None): PORTAL, (FONTE, None): _folha(None, l), (FONTE, "2026"): _folha(2026, l),
                   (FONTE, "2025"): _folha(2026, l)})
        with self.assertRaises(ConnectionError):
            ti.coletar(_orgao(), 12, f)

    def test_ano_corrente_vazio_pede_de_novo(self):
        l25 = [_linha(f"{m:02d}/2025", "ANA", "VEREADOR", "4400.00", "3982.50") for m in range(1, 13)]
        f = Falso({(BASE, None): PORTAL, (FONTE, None): _folha(None, []), (FONTE, "2026"): _folha(2026, []),
                   (FONTE, "2025"): _folha(2025, l25)})
        f.esperas = (0,)
        linhas, resumo = ti.coletar(_orgao(), 12, f)
        self.assertEqual([p[1] for p in f.pedidos].count({"ano": "2026"}), 2)
        self.assertEqual((resumo["ultimo_mes"], len(linhas)), ("2025-12", 12))

    def test_503_vira_erro(self):
        class Fora(ti.Http):
            def pedir(self, url, form=None):
                return 503, "Service Unavailable"
        with self.assertRaises(ConnectionError):
            ti.coletar(_orgao(), 12, Fora(pausa=0, esperas=()))


if __name__ == "__main__":
    unittest.main()
