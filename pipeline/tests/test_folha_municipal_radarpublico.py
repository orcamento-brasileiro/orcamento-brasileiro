"""Testes do robô do Radar Público, sem rede: a grade do Scriptcase (com a quebra por tipo de folha, sem ler o CPF), o
caminho da sessão e os casos sem consulta. Nomes inventados; o CPF é sempre mascarado.

    uv run -q python -m unittest tests.test_folha_municipal_radarpublico
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import radarpublico as rp

LINK = "https://lc131.radarpublico.com/portal.php?nomeentidade=pm_teste&modulo=pagamentoservidor"
ORGAO = {"ibge": "2900000", "uf": "BA", "municipio": "Cidade Teste", "orgao": "prefeitura",
         "empresa": rp.EMPRESAS[0], "link": LINK, "site": ""}
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]

REDIR = ('<form name="Fredir" method="post" target="_self">'
         '<input type="hidden" name="nmgp_parms" value=""/>'
         '<input type="hidden" name="nmgp_url_saida" value="/contabilidade/blank_modulo/">'
         '<input type="hidden" name="script_case_init" value="111"/></form>'
         '<script>document.Fredir.action = "/contabilidade/grid_PORTAL_CONTRACHEQUE/grid_PORTAL_CONTRACHEQUE.php";'
         '</script>')


def filtro(grupos=(("GRPC01##@@PREFEITURA MUNICIPAL DE CIDADE TESTE", "PREFEITURA MUNICIPAL DE CIDADE TESTE"),),
           cargos=("PREFEITO", "VICE PREFEITO", "SECRETARIA  GABINETE PREFEITO", "PROFESSOR")):
    g = "".join(f'<OPTION value="{v}">{r}</OPTION>' for v, r in grupos)
    m = "".join(f'<OPTION value="{i}##@@{n}">{n}</OPTION>' for i, n in enumerate(MESES, 1))
    c = "".join(f'<OPTION value="{n}##@@{n}">{n}</OPTION>' for n in cargos)
    return (f'<FORM name="F1" action="./"><INPUT type="hidden" name="script_case_init" value="222">'
            f'<SELECT id="SC_codigogrpc" name="codigogrpc" size="1">{g}</SELECT>'
            f'<SELECT id="SC_mes" name="mes" size="1"><OPTION value="">Selecione...</OPTION>{m}</SELECT>'
            f'<SELECT id="SC_cargo" name="cargo" size="1"><OPTION value="">Selecione...</OPTION>{c}</SELECT></FORM>')


def quebra(rotulo, valor):
    return (f'<td class="scGridBlockFont"><table><tr><td>{rotulo}</td><td> => </td><td>{valor}</td></tr></table>'
            '</td>')


def grade(mes, blocos):
    """blocos: [(tipo de folha, [(nome, cargo, proventos, líquido)])]."""
    out, i = [quebra("Ano", "2.026"), quebra("Mês", MESES[mes - 1])], 0
    for tipo, linhas in blocos:
        out.append(quebra("Tipo de Folha", tipo))
        for nome, cargo, prov, liq in linhas:
            i += 1
            out += [f'<span id="id_sc_field_matricula_{i}">1.234</span>', f'<span id="id_sc_field_nome_{i}">{nome}</span>',
                    f'<span id="id_sc_field_cargo_{i}">{cargo}</span>',
                    f'<span id="id_sc_field_cpf_{i}">XXX111222XX</span>',
                    f'<span id="id_sc_field_totalproventos_{i}">{prov}</span>',
                    f'<span id="id_sc_field_totaldescontos_{i}">1,00</span>',
                    f'<span id="id_sc_field_totalliquido_{i}">{liq}</span>']
    return "".join(out)


class Sessao:
    def __init__(self, folha, filtro_html=None):
        self.folha, self.filtro_html, self.pedidos, self.ultima = folha, filtro_html or filtro(), [], None

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form, cabecalhos or {}))
        if "portal.php" in url:
            return 200, "text/html", b"<frameset></frameset>"
        if "blank_modulo" in url:
            return 200, "text/html", REDIR.encode()
        if url.endswith("grid_PORTAL_CONTRACHEQUE.php"):
            assert form["script_case_init"] == "111"
            return 200, "text/html", self.filtro_html.encode()
        if form and form.get("nmgp_opcao") == "busca":
            self.ultima = (int(form["ano"]), int(form["mes"].split("##")[0]), form["cargo"].split("##")[0])
            return 200, "text/html", b"<script>parent.NM_apaga_erro()</script>"
        if "nmgp_opcao=pesq" in url:
            assert cabecalhos["Referer"].endswith("grid_PORTAL_CONTRACHEQUE.php")
            ano, mes, cargo = self.ultima
            return 200, "text/html", grade(mes, self.folha.get((ano, mes, cargo), [])).encode("utf-8")
        return 404, "", b""


class TesteRadarPublico(unittest.TestCase):
    def test_ler_grade_com_quebra_e_sem_cpf(self):
        h = grade(11, [("01 - Mensal", [("FULANO DE TAL", "PREFEITO", "19.000,00", "10.000,00")]),
                       ("04 - 13º Salário", [("FULANO DE TAL", "PREFEITO", "19.000,00", "14.000,00")])])
        linhas = rp.ler_grade(h)
        self.assertEqual([(x["nome"], x["tipo"], x["totalliquido"]) for x in linhas],
                         [("FULANO DE TAL", "01 - Mensal", "10.000,00"), ("FULANO DE TAL", "04 - 13º Salário",
                                                                           "14.000,00")])
        self.assertNotIn("cpf", linhas[0])
        self.assertEqual(rp.mes_da_grade(h), 11)

    def test_coletar(self):
        folha = {(2026, 10, "PREFEITO"): [("01 - Mensal", [("FULANO DE TAL", "PREFEITO", "19.000,00", "10.593,58")])],
                 (2026, 10, "VICE PREFEITO"): [("01 - Mensal", [("BELTRANA SOUZA", "VICE PREFEITO", "9.500,00",
                                                                 "2.911,74")])],
                 (2026, 9, "PREFEITO"): [("01 - Mensal", [("FULANO DE TAL", "PREFEITO", "19.000,00", "10.593,58")]),
                                         ("04 - 13º Salário", [("FULANO DE TAL", "PREFEITO", "9.500,00",
                                                                "8.000,00")])]}
        s = Sessao(folha)
        linhas, resumo = rp.coletar(ORGAO, 2, rp.Portal(LINK, s), hoje=date(2026, 12, 7))
        self.assertEqual([(x.mandato, x.nome, x.competencia, x.bruto, x.liquido) for x in linhas], [
            ("prefeito", "FULANO DE TAL", "2026-10", 19000.0, 10593.58),
            ("vice-prefeito", "BELTRANA SOUZA", "2026-10", 9500.0, 2911.74),
            ("prefeito", "FULANO DE TAL", "2026-09", 19000.0, 10593.58)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        buscas = {f["cargo"] for _, f, _ in s.pedidos if f and f.get("nmgp_opcao") == "busca"}
        self.assertEqual(buscas, {"PREFEITO##@@PREFEITO", "VICE PREFEITO##@@VICE PREFEITO"})
        self.assertNotIn("XXX111222XX", repr(linhas))

    def test_grade_de_outro_mes_nao_entra(self):
        class Errada(Sessao):
            def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
                st, ct, corpo = super().pedir(url, form, json_corpo, cabecalhos)
                if "nmgp_opcao=pesq" in url:   # a grade devolve sempre outubro
                    corpo = grade(10, [("01 - Mensal", [("FULANO DE TAL", "PREFEITO", "1,00", "1,00")])]).encode()
                return st, ct, corpo
        linhas, resumo = rp.coletar(ORGAO, 1, rp.Portal(LINK, Errada({})), hoje=date(2026, 12, 7))
        self.assertEqual([x.competencia for x in linhas], ["2026-10"])

    def test_link_errado(self):
        with self.assertRaises(SemConsulta):
            rp.Portal("https://lc131.radarpublico.com/portal.php?modulo=pagamentoservidor")
        with self.assertRaises(SemConsulta):
            rp.Portal("https://outro.com.br/portal.php?nomeentidade=x")

    def test_sem_prefeito(self):
        s = Sessao({}, filtro(cargos=("PROFESSOR", "SECRETARIA  GABINETE PREFEITO")))
        with self.assertRaises(SemConsulta):
            rp.coletar(ORGAO, 12, rp.Portal(LINK, s), hoje=date(2026, 12, 7))

    def test_orgao_fora_do_filtro(self):
        camara = dict(ORGAO, orgao="camara")
        with self.assertRaises(SemConsulta):
            rp.coletar(camara, 12, rp.Portal(LINK, Sessao({})), hoje=date(2026, 12, 7))

    def test_nada_publicado(self):
        with self.assertRaises(SemConsulta):
            rp.coletar(ORGAO, 12, rp.Portal(LINK, Sessao({})), hoje=date(2026, 12, 7))


if __name__ == "__main__":
    unittest.main()
