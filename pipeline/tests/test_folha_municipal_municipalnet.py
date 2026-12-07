"""Testes do robô do MunicipalNet, sem rede: a escolha da cidade, a grade do Scriptcase e os casos sem consulta.
Nomes inventados.

    uv run -q python -m unittest tests.test_folha_municipal_municipalnet
"""

from __future__ import annotations

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import municipalnet as mn

ORGAO = {"ibge": "2800000", "uf": "SE", "municipio": "Vila d'Água", "orgao": "prefeitura",
         "empresa": mn.EMPRESAS[0], "link": "https://www.municipalnet.com.br/folhadepagamento/", "site": ""}


def filtro(cargos=("PREFEITO", "VICE PREFEITO", "ASSESSOR DO PREFEITO", "MOTORISTA")):
    o = ('<OPTION value="">Consolidado</OPTION><OPTION value="01##@@Prefeitura  Municipal">Prefeitura  Municipal'
         '</OPTION><OPTION value="10##@@Fundo Municipal de Sa\xfade">Fundo Municipal de Sa\xfade</OPTION>')
    c = "".join(f'<OPTION value="{n}##@@{n}">{n}</OPTION>' for n in cargos)
    return (f'<FORM name="F1" action="./"><INPUT type="hidden" name="script_case_init" value="333">'
            f'<SELECT id="SC_codorgao" name="codorgao" size="1">{o}</SELECT>'
            f'<SELECT id="SC_cargo" name="cargo" size="1"><OPTION value="">Selecione</OPTION>{c}</SELECT></FORM>')


def grade(linhas):
    """linhas: [(competência, 'matrícula-nome', cargo, cálculo, proventos, líquido)]."""
    out = []
    for i, (comp, nome, cargo, calc, prov, liq) in enumerate(linhas, 1):
        out += [f'<span id="id_sc_field_competencia_{i}">{comp}</span>',
                f'<span id="id_sc_field_nomeservidor_{i}">{nome} </span>',
                f'<span id="id_sc_field_setor_{i}">GABINETE DO PREFEITO</span>',
                f'<span id="id_sc_field_cargo_{i}">{cargo}</span>',
                f'<span id="id_sc_field_dataadmissao_{i}">01/01/2025</span>',
                f'<span id="id_sc_field_calculo_{i}">{calc}</span>',
                f'<span id="id_sc_field_proventos_{i}">R${prov}</span>',
                f'<span id="id_sc_field_descontos_{i}">R$1,00</span>',
                f'<span id="id_sc_field_liquido_{i}">R${liq}</span>']
    return "".join(out)


class Sessao:
    def __init__(self, folha, cidade="Vila D'\xc1gua", filtro_html=None):
        self.folha, self.cidade, self.filtro_html = folha, cidade, filtro_html or filtro()
        self.pedidos, self.ultima = [], None

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form, cabecalhos or {}))
        if "/index/?uid=" in url:
            return 200, "text/html", b"<html></html>"
        if "ajax_municipio" in url:
            assert url.endswith("uid=vila-dagua")
            return 200, "application/json", json.dumps({"municipio": self.cidade, "reload": "true"}).encode()
        if form and form.get("nmgp_opcao") == "busca":
            assert form["codorgao"] == b"01##@@Prefeitura  Municipal" and form["cargo"]
            self.ultima = (int(form["dtacompetencia_ano"]), int(form["dtacompetencia_mes"]),
                           form["cargo"].decode("latin-1").split("##")[0])
            return 200, "text/html", b"<script>parent.NM_apaga_erro()</script>"
        if "nmgp_opcao=pesq" in url:
            assert cabecalhos["Referer"] == mn.FOLHA
            return 200, "text/html", grade(self.folha.get(self.ultima, [])).encode("latin-1")
        if url == mn.FOLHA:
            return 200, "text/html", self.filtro_html.encode("latin-1")
        return 404, "", b""


class TesteMunicipalNet(unittest.TestCase):
    def test_uid(self):
        self.assertEqual(mn.uid({"municipio": "Itaporanga d'Ajuda", "link": mn.FOLHA}), "itaporanga-dajuda")
        self.assertEqual(mn.uid({"municipio": "São Cristóvão", "link": ""}), "sao-cristovao")
        self.assertEqual(mn.uid({"municipio": "X", "link": mn.FOLHA + "?uid=outra"}), "outra")

    def test_coletar_folha_parada(self):
        # a folha parou em 08/2025: o robô volta até achar os meses publicados
        folha = {(2025, 8, "PREFEITO"): [("08/2025", "975-FULANO DE TAL", "PREFEITO", "Cálculo Mensal",
                                          "39.607,68", "28.934,39")],
                 (2025, 8, "VICE PREFEITO"): [("08/2025", "976-BELTRANA SOUZA", "VICE PREFEITO", "Cálculo Mensal",
                                               "15.000,00", "11.000,00"),
                                              ("08/2025", "976-BELTRANA SOUZA", "VICE PREFEITO", "Cálculo de Férias",
                                               "5.000,00", "4.000,00")],
                 (2025, 7, "PREFEITO"): [("07/2025", "975-FULANO DE TAL", "PREFEITO", "Cálculo Mensal",
                                          "30.000,00", "22.000,00")]}
        s = Sessao(folha)
        linhas, resumo = mn.coletar(ORGAO, 2, mn.Portal(s), hoje=date(2026, 12, 7))
        self.assertEqual([(x.mandato, x.nome, x.competencia, x.bruto, x.liquido) for x in linhas], [
            ("prefeito", "FULANO DE TAL", "2025-08", 39607.68, 28934.39),
            ("vice-prefeito", "BELTRANA SOUZA", "2025-08", 15000.0, 11000.0),
            ("prefeito", "FULANO DE TAL", "2025-07", 30000.0, 22000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2025-08", 2))
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        # só os cargos de mandato são pedidos, sempre com órgão e cargo
        cargos = {f["cargo"] for _, f, _ in s.pedidos if f and f.get("nmgp_opcao") == "busca"}
        self.assertEqual(cargos, {b"PREFEITO##@@PREFEITO", b"VICE PREFEITO##@@VICE PREFEITO"})

    def test_outra_cidade_na_sessao(self):
        with self.assertRaises(SemConsulta):
            mn.coletar(ORGAO, 12, mn.Portal(Sessao({}, cidade="")), hoje=date(2026, 12, 7))

    def test_sem_prefeito(self):
        s = Sessao({}, filtro_html=filtro(cargos=("MOTORISTA", "ASSESSOR DO PREFEITO")))
        with self.assertRaises(SemConsulta):
            mn.coletar(ORGAO, 12, mn.Portal(s), hoje=date(2026, 12, 7))

    def test_nada_publicado(self):
        with self.assertRaises(SemConsulta):
            mn.coletar(ORGAO, 12, mn.Portal(Sessao({})), hoje=date(2026, 12, 7))


if __name__ == "__main__":
    unittest.main()
