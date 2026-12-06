"""Robô dos sites da Digitaliza Tecnologia (MG), sem rede."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import digitaliza as dg

BASE = "https://www.ataleia.mg.gov.br"
ORGAO = {"uf": "MG", "municipio": "Ataléia", "orgao": "prefeitura", "ibge": "3104700",
         "link": BASE + "/transparencia/folhas-de-pagamento/filtradas"}
CAMARA = {**ORGAO, "orgao": "camara", "link": "https://camaraataleia.mg.gov.br/transparencia/folhas-de-pagamento"}


def lista(base, meses):
    linhas = "".join(f'<tr><td> {a} </td> <td> {m} </td> <td class="text-center notexport"> <a class="btn_table" '
                     f'href="{base}/transparencia/folhas-de-pagamento/detalhes?sglCargo=APO&amp;IDE_FLPGO_id={i}'
                     f'&amp;ano={a}"> <i></i> </a> </td></tr>' for i, (a, m) in meses)
    return f"<table><tr><th>Competência</th><th>Mês</th><th>Detalhes</th></tr>{linhas}</table>"


def detalhe(base, i):
    return ('$("table.dttable").DataTable({"ajax": "' + base + '/transparencia/folhas-de-pagamento/detalhes/'
            'get-detalhes?_params%5B_params%5D%5BsglCargo%5D=APO&amp;_params%5B_params%5D%5BIDE_FLPGO_id%5D='
            + str(i) + '", "columns": []})')


def reg(nome, cargo, bruto, liq, tipo="Mensal.", mat="1", sgl="APO"):
    return {"id": 1, "cpf": "12345678901", "nome": nome, "dscCargo": cargo, "sglCargo": sgl, "indTipoPagamento": tipo,
            "vlrRemuneracaoBruta": bruto, "vlrRemuneracaoLiquida": liq, "codMatriculaPessoa": mat}


class SessaoFalsa:
    def __init__(self, base, meses, dados):
        self.base, self.meses, self.dados, self.pedidos = base, meses, dados, []

    def pedir(self, url, ajax=False):
        self.pedidos.append(url)
        if "/filtradas" in url:
            return lista(self.base, self.meses) if url.endswith("sglCargo=APO") else ""
        if "get-detalhes" in url:
            i = int(url.rsplit("%5D=", 1)[1])
            d = self.dados.get(i, [])
            return json.dumps({"draw": 1, "recordsTotal": len(d), "recordsFiltered": len(d), "data": d})
        if "/detalhes?" in url:
            return detalhe(self.base, int(url.split("IDE_FLPGO_id=")[1].split("&")[0]))
        raise AssertionError(url)


class TestDigitaliza(unittest.TestCase):
    def test_prefeitura_so_mensal_de_prefeito_e_vice(self):
        s = SessaoFalsa(BASE, [(311, ("2026", "Outubro")), (310, ("2026", "Setembro"))], {
            311: [reg("GILSON BASTOS", "PREFEITO", 19000, 13967.4, mat="1"),
                  reg("EDSON ALMEIDA", "VICE PREFEITO", 9500, 7079.88, mat="2"),
                  reg("FULANO", "SECRETÁRIO MUNICIPAL", 8000, 6000, mat="3")],
            310: [reg("GILSON BASTOS", "PREFEITO", 19000, 13967.4, mat="1"),
                  reg("GILSON BASTOS", "PREFEITO", 9500, 9500, tipo="Décimo Terceiro.", mat="1")]})
        with mock.patch.object(dg, "eleitos_2024", return_value=[]):
            linhas, resumo = dg.coletar(ORGAO, 12, s)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-10", "prefeito", "GILSON BASTOS", 19000.0, 13967.4),
                          ("2026-10", "vice-prefeito", "EDSON ALMEIDA", 9500.0, 7079.88),
                          ("2026-09", "prefeito", "GILSON BASTOS", 19000.0, 13967.4)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertFalse(any("12345678901" in str(vars(x)) for x in linhas))   # o CPF do JSON não passa

    def test_camara_sem_nome_e_vice_presidente(self):
        base = "https://camaraataleia.mg.gov.br"
        s = SessaoFalsa(base, [(50, ("2026", "Maio"))], {
            50: [reg("Nome não encontrado", "VEREADOR", 9730.93, 4695.31, mat="55"),
                 reg("Nome não encontrado", "VEREADOR", 9730.93, 4695.49, mat="56"),
                 reg("ANA SOUZA", "VICE PRESIDENTE DA CAMARA", 9730.93, 5000, mat="57"),
                 reg("JOSE", "CHEFE DE GABINETE - PRESIDENCIA", 5000, 4000, mat="58", sgl="CRR")]})
        with mock.patch.object(dg, "eleitos_2024", return_value=[]):
            linhas, _ = dg.coletar(CAMARA, 12, s)
        self.assertEqual([(x.nome, x.mandato) for x in linhas],
                         [("(sem nome no portal, matrícula 55)", "vereador"),
                          ("(sem nome no portal, matrícula 56)", "vereador"), ("ANA SOUZA", "vereador")])

    def test_vice_fora_da_lista_apo_vem_da_lista_completa(self):
        s = SessaoFalsa(BASE, [(311, ("2026", "Outubro"))], {
            311: [reg("NORMANDES JARDIM", "PREFEITO", 15117.7, 11000, mat="1")],
            900: [reg("NORMANDES JARDIM", "PREFEITO", 15117.7, 11000, mat="1"),
                  reg("EDIVALDO SOUZA", "VICE PREFEITO", 7558.85, 6000, mat="2", sgl="CEF"),
                  reg("BELTRANO", "PROFESSOR", 3000, 2500, mat="3", sgl="CEF")]})
        pedir = s.pedir
        s.pedir = lambda url, ajax=False: (lista(BASE, [(900, ("2026", "Outubro"))]) if url.endswith("/filtradas")
                                           else pedir(url, ajax))
        with mock.patch.object(dg, "eleitos_2024", return_value=[]):
            linhas, _ = dg.coletar(ORGAO, 12, s)
        self.assertEqual([(x.nome, x.mandato) for x in linhas],
                         [("NORMANDES JARDIM", "prefeito"), ("EDIVALDO SOUZA", "vice-prefeito")])

    def test_sem_lista_vira_sem_consulta(self):
        s = SessaoFalsa(BASE, [], {})
        with mock.patch.object(dg, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            dg.coletar(ORGAO, 12, s)


if __name__ == "__main__":
    unittest.main()
