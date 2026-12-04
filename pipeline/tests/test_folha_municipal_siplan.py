"""Testes do robô da Siplan, sem rede: um portal falso que responde como o publicacao.siplanweb.com.br.

    uv run -q python -m unittest tests.test_folha_municipal_siplan
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import siplan

PAGINA = """<html><head><meta name="csrf-token" content="tok123"></head><body>
<select name="exercicio" id="exercicio"><option value="2026" selected>2026</option><option value="2025">2025</option>
<option value="2024">2024</option></select>
Informações Atualizadas em: <strong style="color: #63999c;">03/12/2026</strong>
<script>var u = 'https://pm-x.publicacao.siplanweb.com.br/pessoal/servidores/grid-pessoal';</script></body></html>"""


def _linha(mes, nome, funcao, bruto, liquido, seq, tipo="Folha Pagamento", demis=None):
    return {"codi_contr_sequ": seq, "codi_contr": 1, "mes": mes, "nom_pes": nome, "nom_funcao": funcao,
            "tot_venc": bruto, "val_a_receber": liquido, "tipo_vinculo": "Agente Político", "tipo_calc": tipo,
            "data_demis_contr": demis}


class HttpFalso:
    """Responde como o portal: 2026 com meses 1 a 3, 2025 com meses 10 a 12; o grid pagina de 2 em 2."""

    def __init__(self, pagina=PAGINA, status=200, funcoes=None):
        self.pagina, self.status, self.pedidos = pagina, status, []
        self.funcoes = funcoes if funcoes is not None else {
            "2026": {"PREFEITO MUNICIPAL": "PREFEITO MUNICIPAL", "Vice Presidente da Câmara": "x",
                     "VICE PREFEITO ": "x",
                     "Secretário do Prefeito": "x", "Motorista": "x"},
            "2025": {"PREFEITO MUNICIPAL": "PREFEITO MUNICIPAL"}}

    def chamar(self, url, corpo=None, cabecalhos=None):
        caminho = url.split(".com.br", 1)[1]
        self.pedidos.append((caminho, corpo, cabecalhos))
        if corpo is None and "/detalhamentos/" in caminho:
            assert caminho == "/pessoal/servidores/detalhamentos/516_2?exercicio=2026&mes=2&tipoCalc=2", caminho
            return 200, DETALHE.encode()
        if corpo is None:
            return self.status, self.pagina.encode()
        assert cabecalhos["X-CSRF-TOKEN"] == "tok123"
        ano = corpo.get("ano") or corpo.get("exercicio")
        if caminho.endswith("combo-funcao"):
            return 200, json.dumps({"registros": self.funcoes.get(ano, [])}).encode()
        if caminho.endswith("combo-tipo-contrato"):
            return 200, json.dumps({"registros": {"1": "Efetivo", "6": "Agente Político"}}).encode()
        if caminho.endswith("combo-tipo-calc"):
            return 200, json.dumps({"registros": {"5": "13º Salário", "2": "Folha Pagamento"}}).encode()
        if caminho.endswith("grid-pessoal"):
            assert corpo["tipoCalc"] == "2" and corpo["mes"] == ""
            todas = []
            meses = [1, 2, 3] if ano == "2026" else [10, 11, 12]
            if corpo["funcao"] == "" and corpo["tipoContrato"] == "6":  # o vice tem espaço no fim do nome
                todas = [_linha(m, "SICRANO", "VICE PREFEITO ", "8000.00", "6000.00", "88_2") for m in meses]
                todas.append(_linha(1, "SECRETARIA", "SECRETARIO DE SAUDE", "9000.00", "7000.00", "99_2"))
            elif corpo["funcao"].strip() != corpo["funcao"]:
                todas = []  # como o portal: o espaço do fim some e o filtro não acha ninguém
            elif corpo["funcao"] == "PREFEITO MUNICIPAL":
                todas = [_linha(m, "FULANO", "PREFEITO MUNICIPAL", "19733.73", "14603.61", "516_2") for m in meses]
                if ano == "2026":  # fevereiro fora do padrão, com o desconto errado no grid
                    todas[1] = _linha(2, "FULANO", "PREFEITO MUNICIPAL", "32354.46", "26615.19", "516_2")
            elif corpo["funcao"].startswith("Vice Presidente"):
                todas = [_linha(m, "BELTRANA", "Vice Presidente da Câmara", "5000.00", "4100.5", "77_2",
                                demis="2026-03-31") for m in meses]
            else:
                raise AssertionError(f"pediu um cargo que não é de mandato: {corpo['funcao']}")
            pagina = todas[corpo["start"]:corpo["start"] + 2]
            return 200, json.dumps({"recordsTotal": len(todas), "recordsFiltered": len(todas),
                                    "rows": pagina}).encode()
        return 404, b""


DETALHE = """<table><tr><td colspan="2">Totais:</td>
<td style="text-align: right;"><strong>32.354,46</strong></td><td><strong>11.952,39</strong></td></tr>
<tr><td style="width: 70%; text-align: right;" colspan="2">Líquido:</td>
<td colspan="2" style="text-align: right;"><strong>20.402,07</strong></td></tr></table>"""

ORGAO = {"ibge": "3100104", "uf": "MG", "municipio": "Xis", "orgao": "prefeitura", "empresa": "siplan",
         "link": "ttps://pm-x.publicacao.siplanweb.com.br/pessoal/detalhamentos/1_2?exercicio=2026&mes=4"}


class Siplan(unittest.TestCase):
    def coletar(self, http, meses=12):
        return siplan.coletar(ORGAO, meses, siplan.Siplan(siplan.ler_link(ORGAO["link"]), http))

    def test_coleta_dois_anos_e_so_cargos_de_mandato(self):
        http = HttpFalso()
        linhas, resumo = self.coletar(http)
        self.assertEqual(resumo["ultimo_mes"], "2026-03")
        self.assertEqual(resumo["meses_publicados"], 6)
        self.assertEqual(resumo["cargos"], "PREFEITO MUNICIPAL; VICE PREFEITO; Vice Presidente da Câmara")
        self.assertEqual(len(linhas), 12)  # prefeito em 6 meses, vice e vice-presidente em 3; a secretária fica fora
        self.assertEqual({x.mandato for x in linhas if x.nome == "SICRANO"}, {"vice-prefeito"})
        self.assertNotIn("SECRETARIA", {x.nome for x in linhas})
        p = next(x for x in linhas if x.nome == "FULANO" and x.competencia == "2026-01")
        self.assertEqual((p.mandato, p.bruto, p.liquido, p.uf, p.ibge), ("prefeito", 19733.73, 14603.61, "MG", 3100104))
        self.assertEqual(p.fonte, "https://pm-x.publicacao.siplanweb.com.br/pessoal/servidores/detalhamentos/516_2"
                                  "?exercicio=2026&mes=1")
        fev = next(x for x in linhas if x.nome == "FULANO" and x.competencia == "2026-02")
        self.assertEqual((fev.bruto, fev.liquido), (32354.46, 20402.07))  # do detalhamento, não do grid
        self.assertEqual(sum("/detalhamentos/" in c for c, _, _ in http.pedidos), 1)
        v = next(x for x in linhas if x.nome == "BELTRANA")
        self.assertEqual((v.mandato, v.cargo, v.situacao), ("vereador", "Vice Presidente da Câmara",
                                                            "Agente Político; desligado em 2026-03-31"))
        # 2026 e 2025 somam só 6 meses, então o robô ainda olha 2024 (que não tem ninguém) e para no 3º ano
        anos = {c.get("ano") or c.get("exercicio") for _, c, _ in http.pedidos if c}
        self.assertEqual(anos, {"2026", "2025", "2024"})

    def test_poucos_meses_para_no_primeiro_ano(self):
        http = HttpFalso()
        linhas, resumo = self.coletar(http, meses=2)
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-02", "2026-03"])
        anos = {c.get("ano") or c.get("exercicio") for _, c, _ in http.pedidos if c}
        self.assertEqual(anos, {"2026"})

    def test_sem_eleitos(self):
        linhas, resumo = self.coletar(HttpFalso(funcoes={"2026": {"Motorista": "Motorista"}}))
        self.assertEqual((linhas, resumo["ultimo_mes"]), ([], ""))

    def test_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            self.coletar(HttpFalso(funcoes={}))
        with self.assertRaises(SemConsulta):
            self.coletar(HttpFalso(status=404))
        with self.assertRaises(SemConsulta):
            siplan.ler_link("https://www.camara.mg.gov.br/transparencia")

    def test_mandato(self):
        self.assertEqual(siplan.mandato_siplan("VICE-PRESIDENTE DA CÂMARA"), "vereador")
        self.assertEqual(siplan.mandato_siplan("Prefeito Muncipal"), "prefeito")
        self.assertIsNone(siplan.mandato_siplan("Vice Diretor Escolar"))
        self.assertEqual(siplan.mandato_siplan("Presidente Substituto", camara=True), "vereador")
        self.assertIsNone(siplan.mandato_siplan("Presidente Substituto"))
        self.assertIsNone(siplan.mandato_siplan("PRESIDENTE DA COMISSÃO DE LICITAÇÃO", camara=True))
        self.assertEqual(siplan.mandato_siplan("Agente Politico", camara=True), "vereador")
        self.assertIsNone(siplan.mandato_siplan("Agente Politico"))
        self.assertEqual(siplan.ler_link("pm-sfirmino.publicacao.siplanweb.com.br/pessoal/servidores"),
                         "pm-sfirmino.publicacao.siplanweb.com.br")


if __name__ == "__main__":
    unittest.main()
