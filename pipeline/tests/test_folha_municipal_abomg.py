"""Robô do portal da ABO-MG (ConectBR), sem rede."""

from __future__ import annotations

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import abomg

PAGINA = """<form id="formDados" name="formDados" method="post">
<select name="NUM_EXERCICIO"><option value="2026">2026</option><option value="2025">2025</option></select>
<select name="IND_TIPO_PAGAMENTO"><option value="">Selecione...</option><option value="125">13&#186; (D&#233;cimo
Terceiro) </option><option value="124">Mensal</option></select>
<select name="COD_IND_SGL_CARGO"><option value="">Selecione...</option><option value="135">Agente pol&#237;tico</option>
<option value="131">Efetivo</option></select></form>
<script>$.ajax({type: "POST", url: caminhoFuncao + "FolhaPagamento/IndexLista"});</script>"""


def linha(nome, mes, cargo, liq, cod):
    return (f'<tr> <td align="left"><a href="/FolhaPagamento/ContraCheque/{cod}"><img src="x.png" /> {nome}</a></td>'
            f"<td>1</td><td>{mes} / 2026</td><td>Mensal</td><td>Agente pol&#237;tico</td><td>{cargo}</td>"
            f'<td>Ativo</td><td></td><td align="right">R$ {liq}</td> </tr>')


def contracheque(bruto, desc, liq):
    return (f"<td>CPF</td><td>***.409.636-**</td><th>TOTAL DE VENCIMENTOS</th><th>TOTAL DE DESCONTOS</th>"
            f"<th>LÍQUIDO A RECEBER</th></tr><tr><td>R$  {bruto}</td><td>R$  {desc}</td><td>R$  {liq}</td>")


class SessaoFalsa:
    def __init__(self, lista):
        self.lista, self.pedidos = lista, []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if url.endswith("/FolhaPagamento"):
            return PAGINA
        if url.endswith("/IndexLista"):
            assert form["IND_TIPO_PAGAMENTO"] == "124" and form["COD_IND_SGL_CARGO"] == "135"
            return "<th>Favorecido</th>" + (self.lista if form["NUM_EXERCICIO"] == "2026" else "")
        if "/ContraCheque/" in url:
            return {"A1": contracheque("18.285,35", "4.836,09", "13.449,26"),
                    "B1": contracheque("9.000,00", "1.000,00", "8.000,00")}.get(url.rsplit("/", 1)[1], "")
        raise AssertionError(url)


PREF = {"uf": "MG", "municipio": "São Lourenço", "orgao": "prefeitura", "ibge": "3163706",
        "link": "https://transparencia.saolourenco.mg.gov.br/FolhaPagamento"}


class TestAbomg(unittest.TestCase):
    def test_prefeito_com_bruto_do_contracheque(self):
        s = SessaoFalsa(linha("ANA", 10, "VICE PREFEITO", "13.449,26", "A1")
                        + linha("JOSE", 10, "SECRETARIO MUN.DE SAUDE", "5.329,39", "X")
                        + linha("PEDRO", 9, "PREFEITO", "8.000,00", "B1"))
        linhas, resumo = abomg.coletar(PREF, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "vice-prefeito", 18285.35, 13449.26), ("2026-09", "prefeito", 9000.0, 8000.0)])
        self.assertTrue(all(u.startswith("http://") for u, _ in s.pedidos))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")

    def test_camara_presidente_e_vereador(self):
        s = SessaoFalsa(linha("ANA", 10, "VEREADOR", "1,00", "A1") + linha("BIA", 10, "PRESIDENTE", "1,00", "B1"))
        linhas, _ = abomg.coletar({**PREF, "orgao": "camara"}, 12, s)
        self.assertEqual([(x.nome, x.mandato) for x in linhas], [("ANA", "vereador"), ("BIA", "vereador")])

    def test_sem_politico(self):
        with self.assertRaises(SemConsulta):
            abomg.coletar(PREF, 12, SessaoFalsa(linha("JOSE", 10, "SECRETARIO", "1,00", "X")))


if __name__ == "__main__":
    unittest.main()
