"""Robô dos portais da Prefeitura e da Câmara de São Leopoldo, sem rede."""

from __future__ import annotations

import json
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import saoleopoldo as sl

PREF = {"uf": "RS", "municipio": "São Leopoldo", "orgao": "prefeitura", "ibge": "4318705", "link": sl.PREFEITURA}
CAM = {**PREF, "orgao": "camara", "link": sl.CAMARA}
H = date.today()
ANT = (H.year - 1, 12) if H.month == 1 else (H.year, H.month - 1)


def letras(texto: str, x: float, top: float, largura: float = 5.0) -> list[dict]:
    return [{"text": c, "x0": x + i * largura, "x1": x + (i + 1) * largura, "top": top} for i, c in enumerate(texto)]


def linha_pdf(top, cad, nome, cargo, prov, desc, liq) -> list[dict]:
    # a ordem é a do PDF: nome, cargo, cadastro e os valores do fim para o começo (com espaços antes do número)
    return (letras(nome, 54.5, top) + letras(cargo, 169.7, top) + letras(" " + cad, 30.3, top)
            + letras("   " + liq, 453.3, top, 4.3) + letras("   " + desc, 382.9, top, 4.3)
            + letras("   " + prov, 295.5, top, 4.3))


class SessaoPrefeitura:
    def __init__(self):
        self.forms = []

    def texto(self, url, form=None, **kw):
        if "post_ano" in url:
            return json.dumps([{"value": m, "nome_exibicao": "x"} for m in range(1, H.month + 1)])
        if "post_cargo" in url:
            return json.dumps([{"value": v, "nome_exibicao": v} for v in
                               ["CHEFE DE GABINETE I DO PREFEITO", "PREFEITO", "VICE PREFEITO", "PROFESSOR"]])
        if "fetchJson" in url:
            self.forms.append(form)
            if form["filter_cargo"] == "PREFEITO" and form["filter_exercicio"] == H.year:
                return json.dumps({"draw": 1, "recordsFiltered": 1, "data": [[55649, "HELIOMAR ATHAYDES FRANCO",
                                   "PREFEITO", "GAB", "GAB", H.year, "X", "R$ 20890,14", "R$ 5396,00", "R$ 15494,14",
                                   "SEC./PREF./VICE"]]})
            return json.dumps({"draw": 1, "recordsFiltered": 0, "data": []})
        return "<html></html>"


class TestSaoLeopoldo(unittest.TestCase):
    def test_prefeitura(self):
        s = SessaoPrefeitura()
        linhas, resumo = sl.coletar(PREF, 1, s)
        self.assertEqual([(x.mandato, x.nome, x.cargo, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", "HELIOMAR ATHAYDES FRANCO", "PREFEITO", 20890.14, 15494.14)])
        self.assertEqual({f["filter_cargo"] for f in s.forms}, {"PREFEITO", "VICE PREFEITO"})

    def test_arquivos_sem_13(self):
        r = {"arquivos": [
            {"nome": "10-OUTUBRO", "extensao": "pdf", "mes_referencia": 10, "file_url": "u10"},
            {"nome": "06-JUNHO - 13°SALÁRIO", "extensao": "pdf", "mes_referencia": 6, "file_url": "u13"},
            {"nome": "06-JUNHO", "extensao": "pdf", "mes_referencia": 6, "file_url": "u6"}]}
        self.assertEqual(sl.arquivos_do_ano(r), {10: "u10", 6: "u6"})

    def test_pdf_com_nome_encavalado_no_cargo(self):
        pagina = (letras("Cadastro", 14, 90) + letras("Nome", 54.5, 90) + letras("Cargo/Função", 167.5, 90)
                  + linha_pdf(118.4, "1188", "ADAO TELMO RAMBOR", "VEREADOR", "11.055,30", "3.639,21", "7.416,09")
                  # nome comprido: o fim ("VA") passa do x em que o cargo começa
                  + linha_pdf(130.0, "1246", "ALEXANDRE DOS SANTOS SILVA", "VEREADOR", "11.055,30", "2.847,83",
                              "8.207,47")
                  + linha_pdf(145.0, "1095", "ADRIANO PIRES", "CHEFE GAB. PARLAMENTAR", "11.184,83", "2.919,26",
                              "8.265,57"))
        rs = sl.linhas_do_pdf([pagina])
        self.assertEqual([(r["nome"], r["cargo"], r["bruto"], r["liquido"]) for r in rs], [
            ("ADAO TELMO RAMBOR", "VEREADOR", "11.055,30", "7.416,09"),
            ("ALEXANDRE DOS SANTOS SILVA", "VEREADOR", "11.055,30", "8.207,47"),
            ("ADRIANO PIRES", "CHEFE GAB. PARLAMENTAR", "11.184,83", "8.265,57")])

    def test_camara(self):
        class Sessao:
            def texto(self, url, form=None, **kw):
                ano = int(url.split("ano_referencia=")[1].split("&")[0])
                arqs = [{"nome": f"{m:02d}-MES", "extensao": "pdf", "mes_referencia": m, "file_url": f"pdf-{ano}-{m}"}
                        for m in ((ANT[1],) if ano == ANT[0] else ())]
                return json.dumps({"arquivos": arqs})

            def pedir(self, url, *a, **kw):
                return 200, "application/pdf", b"%PDF-1.2 " + url.encode()

        def ler(corpo):
            return [{"nome": "ADAO TELMO RAMBOR", "cargo": "VEREADOR", "bruto": "11.055,30", "liquido": "7.416,09"},
                    {"nome": "ADRIANO PIRES", "cargo": "CHEFE GAB. PARLAMENTAR", "bruto": "1,00", "liquido": "1,00"}]

        with mock.patch.object(sl, "ler_pdf", ler):
            linhas, resumo = sl.coletar(CAM, 12, Sessao())
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("%d-%02d" % ANT, "vereador", "ADAO TELMO RAMBOR", 11055.3, 7416.09)])


if __name__ == "__main__":
    unittest.main()
