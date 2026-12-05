"""Testes do robô do GW Transparência, sem rede: um portal falso que responde como a API do DataTables de verdade.

    uv run -q python -m unittest tests.test_folha_municipal_gwtransparencia
"""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gwtransparencia as gw

BASE = "https://cmteste.gwtransparencia.com.br"


def _pagina(cargos, anos=(2026, 2025, 2024), atual=2026, filtro=True):
    ops = "".join(f'<option value="{c}">{c}</option>' for c in cargos)
    ex = "".join(f'<option value="{a}" {"selected" if a == atual else ""}>{a}</option>' for a in anos)
    sel = f'<select name="cargo"><option value="">Todos</option>{ops}</select>' if filtro else ""
    return f'<html><select id="exercicio">{ex}</select><div dt-filtro="flpg">{sel}</div></html>'


def _r(nome, cargo, ref, tipo="M", bruto="6500.00", liq="5322.85", cod="0100"):
    # Como a API: o CPF vem mascarado em pessoa.docTxt (o robô não pode guardar nem esse pedaço).
    return {"DT_RowId": "row_1", "codVinculoPessoa": cod, "dataReferencia": ref, "indTipoPagamento": tipo,
            "txtIndTipoPagamento": {"M": "Mensal", "D": "13º Salário"}[tipo], "dscCargo": cargo,
            "vlrRemuneracaoBruta": bruto, "vlrDescontos": "1.00", "vlrRemuneracaoLiquida": liq,
            "pessoa": {"nome": nome, "docTxt": "***.123.456-**"}}


class SessaoFalsa:
    """Guarda o exercício da sessão; a folha filtra por cargo (por trecho, como LIKE) e tipo e pagina."""

    def __init__(self, folhas, cargos, atual=2026, filtro=True):
        self.folhas, self.cargos, self.ano, self.filtro = folhas, cargos, atual, filtro
        self.pedidos = []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        assert url.startswith(BASE)
        caminho = urllib.parse.urlsplit(url).path
        if form is None:
            assert caminho == "/folha-pagamento"
            return 200, _pagina(self.cargos.get(self.ano, []), atual=self.ano, filtro=self.filtro)
        if caminho == "/api/Orgao":
            assert form == {"ano": form["ano"], "metodo": "SETAR_EXERCICIO"}
            self.ano = int(form["ano"])
            return 200, json.dumps({"status": True, "msg": "ok"})
        assert caminho == "/api/SicomFolhaPagamento" and form["metodo"] == "CRUD_DT"
        if "columns[1][data]" not in form:
            return 500, '{"message": "Server Error"}'
        cargo, tipo = form["filtro[cargo]"], form["filtro[tipo]"]
        linhas = [r for r in self.folhas.get(self.ano, [])
                  if cargo.upper() in (r["dscCargo"] or "").upper() and (not tipo or r["indTipoPagamento"] == tipo)]
        ini, n = int(form["start"]), int(form["length"])
        return 200, json.dumps({"recordsTotal": len(linhas), "recordsFiltered": len(linhas), "data": linhas[ini:ini + n]})


CAMARA = {
    2026: [_r("ANA", "VEREADOR", "2026-10-02"), _r("ANA", "VEREADOR", "2026-09-02"),
           _r("ANA", "VEREADOR", "2026-07-02", tipo="D", bruto="3250.00"),
           _r("BIA", "VEREADOR PRESIDENTE", "2026-10-02", bruto="9000.00", cod="0200"),
           _r("CAIO", "PRESIDENTE DO LEGISLATIVO", "2026-10-02", bruto="8000.00", cod="0300"),
           _r("DUDA", "ASSESSOR PARLAMENTAR", "2026-10-02", bruto="3000.00", cod="0400"),
           _r("EDU", "VIGIA CAMARA DOS VEREADORES", "2026-10-02", bruto="1621.00", cod="0500")],
    2025: [_r("ANA", "VEREADOR", f"2025-{m:02d}-02", cod="0100") for m in range(12, 0, -1)],
}
CARGOS = {2026: ["ASSESSOR PARLAMENTAR", "PRESIDENTE DO LEGISLATIVO", "VEREADOR", "VEREADOR PRESIDENTE",
                 "VIGIA CAMARA DOS VEREADORES"],
          2025: ["VEREADOR"]}
ORGAO = {"ibge": "3102209", "uf": "MG", "municipio": "Teste", "orgao": "camara",
         "link": BASE + "/servidores"}


class TestGw(unittest.TestCase):
    def coletar(self, folhas=CAMARA, cargos=CARGOS, orgao=ORGAO, meses=3, **kw):
        s = SessaoFalsa(folhas, cargos, **kw)
        p = gw.Portal(gw.raiz(orgao["link"]), s)
        return gw.coletar(orgao, meses, portal=p), s

    def test_raiz(self):
        self.assertEqual(gw.raiz("https://pmnovabelem.gwtransparencia.com.br/"), "https://pmnovabelem.gwtransparencia.com.br")
        self.assertEqual(gw.raiz("https://CMGV.gwtransparencia.com.br/servidores"), "https://cmgv.gwtransparencia.com.br")
        with self.assertRaises(SemConsulta):
            gw.raiz("https://www.camaraalvarenga.mg.gov.br/")

    def test_mandato_do_cargo(self):
        for c in ["PRESIDENTE DO LEGISLATIVO", "VICE PRESIDENTE", "VICE PRESIDENTE DA CAMARA", "PRESIDENTE - VEREADOR",
                  "PRESIDENTE DA CAM", "AGENTE POLITICO", "VEREADOR(A)A", "VEREADOR- PRESIDENTE", "Vereador"]:
            self.assertEqual(gw.mandato_do_cargo(c, camara=True), "vereador", c)
        for c in ["VIGIA CAMARA DOS VEREADORES", "ASSESSOR PARLAMENTAR", "MOTORISTA PREFEITO"]:
            self.assertIsNone(gw.mandato_do_cargo(c, camara=True), c)
        self.assertIsNone(gw.mandato_do_cargo("PRESIDENTE DO CONSELHO", camara=False))
        self.assertEqual(gw.mandato_do_cargo("VICE-PREFEITO", camara=False), "vice-prefeito")
        self.assertEqual(gw.mandato_do_cargo("PREFEITO MUNICIPAL", camara=False), "prefeito")

    def test_coleta_dois_exercicios(self):
        (linhas, resumo), s = self.coletar()
        # 2026 tem out e set; falta um mês, que vem de 2025 (dezembro).
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        comp = sorted({ln.competencia for ln in linhas})
        self.assertEqual(comp, ["2025-12", "2026-09", "2026-10"])
        por = {(ln.nome, ln.competencia): ln for ln in linhas}
        self.assertEqual(por[("ANA", "2026-10")].bruto, 6500.0)
        self.assertEqual(por[("ANA", "2026-10")].liquido, 5322.85)
        self.assertEqual(por[("ANA", "2026-10")].situacao, "Mensal")
        self.assertEqual(por[("BIA", "2026-10")].mandato, "vereador")
        self.assertEqual(por[("CAIO", "2026-10")].mandato, "vereador")
        self.assertNotIn(("DUDA", "2026-10"), por)
        self.assertNotIn(("EDU", "2026-10"), por)
        # o filtro "VEREADOR" também traz "VEREADOR PRESIDENTE": a BIA só uma vez
        self.assertEqual(sum(1 for ln in linhas if ln.nome == "BIA"), 1)
        # 13º (tipo D) fica de fora
        self.assertFalse(any(ln.competencia == "2026-07" for ln in linhas))
        self.assertTrue(all(ln.fonte == BASE + "/folha-pagamento" and ln.empresa == "gwtransparencia" for ln in linhas))
        # trocou o exercício para 2025 e não foi para 2024
        anos = [f["ano"] for u, f in s.pedidos if u.endswith("/api/Orgao")]
        self.assertEqual(anos, ["2025"])

    def test_nao_guarda_cpf(self):
        (linhas, _), _ = self.coletar()
        texto = repr(linhas)
        self.assertNotIn("123.456", texto)
        self.assertNotIn("0100", texto)   # nem a matrícula (só entra quando falta o nome)

    def test_so_pede_cargos_de_mandato(self):
        _, s = self.coletar()
        pedidos = {f["filtro[cargo]"] for u, f in s.pedidos if f and u.endswith("SicomFolhaPagamento")}
        self.assertEqual(pedidos, {"PRESIDENTE DO LEGISLATIVO", "VEREADOR", "VEREADOR PRESIDENTE"})
        self.assertTrue(all(f["filtro[tipo]"] == "M" for u, f in s.pedidos if f and u.endswith("SicomFolhaPagamento")))

    def test_paginacao(self):
        folhas = {2026: [_r(f"V{i:03d}", "VEREADOR", "2026-10-02", cod=str(i)) for i in range(1200)]}
        (linhas, resumo), s = self.coletar(folhas=folhas, cargos={2026: ["VEREADOR"]}, meses=1)
        self.assertEqual(len(linhas), 1200)
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_sem_nome_e_arredonda(self):
        sem = _r("X", "VEREADOR", "2026-10-02", cod="2000004", liq=11881.990000000002)
        sem["pessoa"] = None
        folhas = {2026: [sem, _r("ANA", "VEREADOR", "2026-10-02")]}
        (linhas, _), _ = self.coletar(folhas=folhas, cargos={2026: ["VEREADOR"]}, meses=1)
        por = {ln.nome: ln for ln in linhas}
        self.assertIn("(sem nome no portal, matrícula 2000004)", por)
        self.assertEqual(por["(sem nome no portal, matrícula 2000004)"].liquido, 11881.99)

    def test_sem_eleitos(self):
        folhas = {2026: [_r("DUDA", "ASSESSOR PARLAMENTAR", "2026-10-02")]}
        (linhas, resumo), _ = self.coletar(folhas=folhas, cargos={2026: ["ASSESSOR PARLAMENTAR"]}, meses=2)
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["meses_publicados"], 0)

    def test_sem_filtro_de_cargo(self):
        with self.assertRaises(SemConsulta):
            self.coletar(filtro=False)

    def test_prefeitura_presidente_nao_conta(self):
        folhas = {2026: [_r("EVA", "PREFEITO", "2026-10-01", bruto="20000.00"),
                         _r("FABIO", "VICE PREFEITO", "2026-10-01", bruto="10000.00"),
                         _r("GIL", "PRESIDENTE DO CONSELHO", "2026-10-01")]}
        orgao = ORGAO | {"orgao": "prefeitura"}
        (linhas, _), _ = self.coletar(folhas=folhas, cargos={2026: ["PREFEITO", "VICE PREFEITO", "PRESIDENTE DO CONSELHO"]},
                                      orgao=orgao, meses=1)
        self.assertEqual(sorted((ln.nome, ln.mandato) for ln in linhas), [("EVA", "prefeito"), ("FABIO", "vice-prefeito")])


if __name__ == "__main__":
    unittest.main()
