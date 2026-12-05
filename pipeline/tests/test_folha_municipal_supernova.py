"""Testes do robô da Supernova ("Contas Públicas"), sem rede: um portal falso que responde como o JSF/PrimeFaces.

    uv run -q python -m unittest tests.test_folha_municipal_supernova
"""

from __future__ import annotations

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import supernova

T = supernova.TABELA
CAB = ["Matricula", "Nome Servidor", "CPF", "Regime", "Secretaria", "Cargo", "Função", "Salário Bruto R$",
       "Salário Líquido R$", "Salário Contratual R$", "Detalhar"]
CARGOS = [("1", "PREFEITO MUNICIPAL"), ("7", "SECRETARIO DO PREFEITO"), ("9", "GUARDA MUNICIPAL"),
          ("110", "VEREADOR")]
FUNCOES = [("1", "PREFEITO MUNICIPAL"), ("2", "VICE-PREFEITO"), ("8", "MOTORISTA DO PREFEITO"), ("3", "VEREADOR")]

# (ano, mês) -> [(matrícula, nome, cargo id, cargo, função id, função, bruto, líquido)]
FOLHA = {
    (2026, 11): [("1", "EVA", "1", "PREFEITO MUNICIPAL", "1", "PREFEITO MUNICIPAL", "25.756,78", "18.000,00"),
                 ("2", "FABIO", "9", "GUARDA MUNICIPAL", "2", "VICE-PREFEITO", "12.878,39", "9.000,00"),
                 ("3", "GIL", "7", "SECRETARIO DO PREFEITO", "8", "MOTORISTA DO PREFEITO", "5.000,00", "4.000,00")]
    + [(str(100 + i), f"VER{i:02d}", "110", "VEREADOR", "3", "VEREADOR", "9.520,86", "7.000,00")
       for i in range(13)],
    (2026, 10): [("1", "EVA", "1", "PREFEITO MUNICIPAL", "1", "PREFEITO MUNICIPAL", "25.756,78", "0,00")],
    # setembro sem folha
    (2025, 12): [("1", "EVA", "1", "PREFEITO MUNICIPAL", "1", "PREFEITO MUNICIPAL", "24.000,00", "17.000,00")],
}


def _select(cid, opcoes):
    ops = "".join(f'<option value="{v}">{t}</option>' for v, t in opcoes)
    return f'<select id="{cid}_input" name="{cid}_input">{ops}</select>'


def _pagina(ano, filtros=True):
    meses = [("", "SELECIONE")] + [(f"{m:02d}", str(m)) for m in range(1, 14)]
    cab = "".join(f'<th id="{T}:j_idt{80 + i}" class="ui-state-default" aria-label="{c}">{c}</th>'
                  for i, c in enumerate(CAB))
    return f"""<html><h3>EXERCÍCIO : {ano}</h3>
<form id="formCenter" name="formCenter" method="post"
action="/contaspublicas/relacao_funcionarios.xhtml;jsessionid=ABC.web-02">
{_select("j_idt50", meses)}{_select("regimeMenu", [("99999999", "SELECIONE"), ("11", "AGENTES POLITICOS")])}
{_select("funcaoMenu", [("", "SELECIONE")] + (FUNCOES if filtros else [("8", "MOTORISTA")]))}
{_select("cargoMenu", [("", "SELECIONE")] + (CARGOS if filtros else [("9", "GUARDA MUNICIPAL")]))}
{_select("nivel1Menu", [("", "SELECIONE"), ("2", "GABINETE DO PREFEITO")])}
<input id="j_idt77" name="j_idt77" type="text" style="min-width:400px;" />
<button id="j_idt79" name="j_idt79" onclick="PrimeFaces.ab({{s:&quot;j_idt79&quot;,u:&quot;{T}&quot;}});return false;"
type="submit"></button>
<div id="{T}" class="ui-datatable"><table><thead id="{T}_head"><tr>{cab}</tr></thead><tbody></tbody></table></div>
<input type="hidden" name="javax.faces.ViewState" id="j_id1:javax.faces.ViewState:0" value="vs-{ano}" />
</form></html>"""


def _linha(i, r):
    mat, nome, _, cargo, _, funcao, bruto, liq = r
    tds = [mat, nome, "***.123.456-**", "ELETIVO", "GABINETE", cargo, funcao, bruto, liq, bruto,
           '<button id="x">Detalhar</button>']
    return f'<tr data-ri="{i}" class="ui-widget-content">' + "".join(f"<td>{t}</td>" for t in tds) + "</tr>"


def _resposta(linhas, primeiro, total, vs):
    corpo = "".join(_linha(primeiro + i, r) for i, r in enumerate(linhas))
    return (f"<?xml version='1.0' encoding='UTF-8'?><partial-response id=\"j_id1\"><changes>"
            f"<update id=\"{T}\"><![CDATA[<div id=\"{T}\"><table><tbody>{corpo}</tbody></table>"
            f"<script>PrimeFaces.cw('DataTable','widget_{T}',{{paginator:{{rows:10,rowCount:{total},page:0}}}});"
            f"</script></div>]]></update><update id=\"j_id1:javax.faces.ViewState:0\"><![CDATA[{vs}]]></update>"
            f"</changes></partial-response>")


class PortalFalso:
    """Uma sessão do portal: guarda o exercício aberto e o último filtro buscado, como o bean do JSF."""

    def __init__(self, filtros=True):
        self.filtros, self.ano, self.busca, self.pedidos = filtros, None, None, []

    def pedir(self, url, form=None, ajax=False):
        self.pedidos.append((url, form))
        if form is None:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            self.ano = int(q["exercicio"][0])
            return 200, _pagina(self.ano, self.filtros)
        assert "jsessionid=ABC" in url and form["javax.faces.ViewState"].startswith(f"vs-{self.ano}")
        assert form["regimeMenu_input"] == "99999999"
        if form.get("javax.faces.source") == "j_idt79":
            mes = int(form["j_idt50_input"])
            cargo, funcao = form["cargoMenu_input"], form["funcaoMenu_input"]
            todas = FOLHA.get((self.ano, mes), [])
            self.busca = [r for r in todas if (cargo and r[2] == cargo) or (funcao and r[4] == funcao)]
            return 200, _resposta(self.busca[:10], 0, len(self.busca), f"vs-{self.ano}-b")
        assert form[T + "_pagination"] == "true"
        primeiro, n = int(form[T + "_first"]), int(form[T + "_rows"])
        return 200, _resposta(self.busca[primeiro:primeiro + n], primeiro, len(self.busca), f"vs-{self.ano}-p")


ORGAO = {"uf": "RJ", "municipio": "Iguaba Grande", "orgao": "prefeitura", "ibge": "3301876",
         "empresa": "outra:supernova.com.br",
         "link": "https://iguaba.supernova.com.br:8443/contaspublicas/pages/relacao_funcionarios.xhtml?faces-redirect=true"}


class TestSupernova(unittest.TestCase):
    def _sn(self, filtros=True):
        self.sessoes = []

        def nova():
            self.sessoes.append(PortalFalso(filtros))
            return self.sessoes[-1]
        return supernova.Supernova(supernova.endereco(ORGAO["link"]), sessao_nova=nova)

    def test_endereco(self):
        self.assertEqual(supernova.endereco(ORGAO["link"]),
                         "https://iguaba.supernova.com.br:8443/contaspublicas/relacao_funcionarios.xhtml")
        self.assertEqual(
            supernova.endereco("https://webtangua.supernova.com.br:8443/contaspublicas/relacao_cargos.xhtml?exercicio=2026"),
            "https://webtangua.supernova.com.br:8443/contaspublicas/relacao_funcionarios.xhtml")
        # o mesmo sistema no servidor da Câmara de Cabo Frio (http, porta própria)
        self.assertEqual(
            supernova.endereco("http://cmcf.ddns.net:8090/contaspublicas/relacao_funcionarios.xhtml?exercicio=2026"),
            "http://cmcf.ddns.net:8090/contaspublicas/relacao_funcionarios.xhtml")
        with self.assertRaises(SemConsulta):
            supernova.endereco("https://outro.com.br/transparencia/")

    def test_formulario_filtros_de_mandato(self):
        f = supernova.formulario(_pagina(2026))
        self.assertEqual((f["mes"], f["botao"], f["nome"]), ("j_idt50", "j_idt79", "j_idt77"))
        self.assertEqual(f["filtros"], [("cargoMenu", "1", "PREFEITO MUNICIPAL"), ("cargoMenu", "110", "VEREADOR"),
                                        ("funcaoMenu", "1", "PREFEITO MUNICIPAL"), ("funcaoMenu", "2", "VICE-PREFEITO"),
                                        ("funcaoMenu", "3", "VEREADOR")])
        with self.assertRaises(SemConsulta):
            supernova.formulario("<html><form id='x'></form></html>")

    def test_coletar(self):
        linhas, resumo = supernova.coletar(ORGAO, 12, sn=self._sn(), hoje=date(2026, 12, 5))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)   # nov e out/2026 e dez/2025; set/2026 vazio
        nov = [l for l in linhas if l.competencia == "2026-11"]
        self.assertEqual(len(nov), 15)                      # prefeito, vice e 13 vereadores (2 páginas)
        eva = next(l for l in nov if l.nome == "EVA")
        self.assertEqual((eva.mandato, eva.cargo, eva.bruto, eva.liquido, eva.situacao),
                         ("prefeito", "PREFEITO MUNICIPAL", 25756.78, 18000.0, "ELETIVO"))
        fabio = next(l for l in nov if l.nome == "FABIO")   # o cargo é outro; a função diz que é o vice
        self.assertEqual((fabio.mandato, fabio.cargo), ("vice-prefeito", "VICE-PREFEITO"))
        self.assertNotIn("GIL", {l.nome for l in linhas})
        self.assertEqual(sum(l.mandato == "vereador" for l in nov), 13)
        self.assertEqual([l.bruto for l in linhas if l.competencia == "2025-12"], [24000.0])
        self.assertEqual([l.liquido for l in linhas if l.competencia == "2026-10"], [0.0])
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VEREADOR; VICE-PREFEITO")
        self.assertTrue(all(l.empresa == "supernova" for l in linhas))
        self.assertEqual(eva.fonte, "https://iguaba.supernova.com.br:8443/contaspublicas/relacao_funcionarios.xhtml"
                                    "?exercicio=2026")
        # uma sessão por exercício; nada de CPF nas linhas
        self.assertEqual(sorted(s.ano for s in self.sessoes), [2025, 2026])
        self.assertFalse(any("123.456" in str(v) for l in linhas for v in vars(l).values()))

    def test_sem_filtros_de_mandato(self):
        with self.assertRaises(SemConsulta):
            supernova.coletar(ORGAO, 12, sn=self._sn(filtros=False), hoje=date(2026, 12, 5))

    def test_ler_tabela_descarta_cpf(self):
        r = supernova.ler_tabela(_resposta([FOLHA[(2026, 10)][0]], 0, 1, "v"), CAB)
        self.assertEqual(len(r), 1)
        self.assertNotIn("CPF", r[0])
        self.assertEqual(r[0]["Nome Servidor"], "EVA")


if __name__ == "__main__":
    unittest.main()
