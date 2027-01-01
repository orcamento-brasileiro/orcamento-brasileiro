"""Testes do robô da GPE Cloud, sem rede: uma sessão falsa que responde como o Inertia do portal.

    uv run -q python -m unittest tests.test_folha_municipal_gpecloud
"""

from __future__ import annotations

import html
import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import gpecloud

RAIZ = "https://cmteste-transparencia.gpecloud.com.br"


def _pessoa(ident, nome, cargo, admissao, mes, ano=2026, calc="Vencimento", liquido=1000.0):
    return {"id": ident, "nome": nome, "cpf": "***.000.000-**", "matricula": "77413-9", "mes": mes, "ano": ano,
            "tipo_calc": calc, "situacao": "Ativo", "cargo": cargo, "lotacao": "GABINETE",
            "tipo_admissao": admissao, "valor_liquido": liquido}


class Falsa:
    """Responde `props(url)` a partir de {(ano, mês): [pessoas]} e {id: itens}, 15 por página, como o portal."""

    def __init__(self, folha: dict, itens: dict, anos=(2026, 2025)):
        self.folha, self.itens, self.anos, self.urls = folha, itens, list(anos), []

    def props(self, url: str) -> dict:
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path != gpecloud.ROTA:
            ident = int(u.path.rsplit("/", 1)[1])
            calc = next(p for ps in self.folha.values() for p in ps if p["id"] == ident)
            return {"calculo": calc, "itens": self.itens.get(ident, [])}
        ano, mes = int(q.get("ano", 2026)), int(q.get("mes", 0))
        gente = [p for (a, m), ps in self.folha.items() for p in ps if a == ano and (not mes or m == mes)]
        if q.get("q"):
            gente = [p for p in gente if q["q"].upper() in (p["cargo"] + " " + p["nome"]).upper()]
        pg = int(q.get("page", 1))
        ultima = max(1, -(-len(gente) // 15))
        return {"anos": self.anos, "filtros": {"ano": str(ano), "mes": q.get("mes"), "q": q.get("q")},
                "registros": {"current_page": pg, "last_page": ultima, "per_page": 15, "total": len(gente),
                              "data": gente[(pg - 1) * 15: pg * 15]}}


def _itens(prov, desc=0.0):
    return [{"codigo_item": "103", "descricao": "Subsidio", "tipo": "Provento", "valor": f"{prov:.2f}"},
            {"codigo_item": "173", "descricao": "Vale", "tipo": "Provento", "valor": "100.00"},
            {"codigo_item": "500", "descricao": "INSS", "tipo": "Desconto", "valor": f"{desc:.2f}"}]


CAMARA = {
    # dezembro aberto só com o 13º: entra nas linhas, mas não conta como mês publicado
    (2026, 12): [_pessoa(6, "ANA", "VEREADOR", "Vereador", 12, calc="Pagamento 13º", liquido=2500.0),
                 _pessoa(7, "DECIO", "MOTORISTA", "Concursado Efetivo", 12)],
    (2026, 11): [_pessoa(1, "ANA", "VEREADOR", "Vereador", 11, liquido=4100.0),
                 _pessoa(2, "BIA", "PRESIDENTE", "Vereador", 11, liquido=6000.0),
                 _pessoa(3, "CAIO", "ASSESSOR DE VEREADOR", "Comissionado", 11)]
                + [_pessoa(100 + i, f"SERV{i:02d}", "AUXILIAR", "Concursado Efetivo", 11) for i in range(20)],
    # outubro sem folha; setembro com o 13º à parte
    (2026, 9): [_pessoa(4, "ANA", "VEREADOR", "Vereador", 9, liquido=4100.0),
                _pessoa(5, "ANA", "VEREADOR", "Vereador", 9, calc="Adiantamento 13º", liquido=2500.0)],
}
ITENS = {6: _itens(2400), 1: _itens(5000, 1000), 2: _itens(7000, 1100), 4: _itens(5000, 1000), 5: _itens(2400)}

PREFEITURA = {
    (2026, 11): [_pessoa(10, "EVA", "PREFEITO(a) MUNICIPAL", "Prefeito Municipal", 11),
                 _pessoa(11, "FABIO", "VICE-PREFEITO - NIVEL I", "Vice-Prefeito", 11),
                 _pessoa(12, "GIL", "SECRETARIO DO PREFEITO - NIVEL I", "Comissionado", 11)]
                + [_pessoa(200 + i, f"S{i:03d}", "PROFESSOR", "Concursado Efetivo", 11) for i in range(50)],
}

ORG_CAMARA = {"ibge": "3104502", "uf": "MG", "municipio": "Arinos", "orgao": "camara",
              "link": RAIZ + "/Servidores/Remuneracao/Detalhamento/960"}
ORG_PREF = ORG_CAMARA | {"orgao": "prefeitura", "municipio": "Paraguaçu", "ibge": "3147204"}
HOJE = date(2026, 12, 5)


class TestGpecloud(unittest.TestCase):
    def test_camara_le_o_mes_inteiro_e_reconhece_o_presidente(self):
        f = Falsa(CAMARA, ITENS)
        linhas, resumo = gpecloud.coletar(ORG_CAMARA, 2, gpecloud.Portal(RAIZ, f), HOJE)
        nov = [x for x in linhas if x.competencia == "2026-11"]
        self.assertEqual({(x.nome, x.cargo, x.mandato) for x in nov},
                         {("ANA", "VEREADOR", "vereador"), ("BIA", "PRESIDENTE", "vereador")})
        bia = next(x for x in nov if x.nome == "BIA")
        self.assertEqual((bia.bruto, bia.liquido, bia.situacao, bia.empresa), (7100.0, 6000.0, "Vencimento", "gpecloud"))
        set_ = sorted((x.situacao, x.bruto, x.liquido) for x in linhas if x.competencia == "2026-09")
        self.assertEqual(set_, [("Adiantamento 13º", 2500.0, 2500.0), ("Vencimento", 5100.0, 4100.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        # 23 pessoas em novembro: duas páginas, e o detalhe só dos eleitos
        self.assertTrue(any("page=2" in u for u in f.urls))
        detalhes = [u for u in f.urls if "/remuneracao/" in u]
        self.assertEqual(len(detalhes), 5)
        dez = [(x.nome, x.situacao) for x in linhas if x.competencia == "2026-12"]
        self.assertEqual(dez, [("ANA", "Pagamento 13º")])

    def test_nada_do_que_nao_e_guardado_vai_para_a_linha(self):
        f = Falsa(CAMARA, ITENS)
        linhas, _ = gpecloud.coletar(ORG_CAMARA, 1, gpecloud.Portal(RAIZ, f), HOJE)
        texto = json.dumps([x.__dict__ for x in linhas])
        self.assertNotIn("***.000", texto)
        self.assertNotIn("77413", texto)
        self.assertNotIn("GABINETE", texto)

    def test_prefeitura_busca_so_os_cargos(self):
        f = Falsa(PREFEITURA, {10: _itens(18000, 4000), 11: _itens(8000, 2000)})
        linhas, resumo = gpecloud.coletar(ORG_PREF, 1, gpecloud.Portal(RAIZ, f), HOJE)
        self.assertEqual(sorted((x.nome, x.mandato, x.bruto) for x in linhas),
                         [("EVA", "prefeito", 18100.0), ("FABIO", "vice-prefeito", 8100.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertFalse(any("page=2" in u for u in f.urls))   # não leu a lista inteira (53 pessoas)
        self.assertTrue(any("q=PREFEIT" in u for u in f.urls))

    def test_folha_vazia_e_sem_consulta(self):
        f = Falsa({}, {}, anos=(2026,))
        with self.assertRaises(SemConsulta):
            gpecloud.coletar(ORG_CAMARA, 3, gpecloud.Portal(RAIZ, f), HOJE)

    def test_link_fora_da_gpe(self):
        with self.assertRaises(SemConsulta):
            gpecloud.base("https://www.arinos.mg.leg.br/")
        self.assertEqual(gpecloud.base("https://pmtaquaracu-transparencia.gpecloud.com.br/"),
                         "https://pmtaquaracu-transparencia.gpecloud.com.br")

    def test_eleito_e_bruto(self):
        self.assertEqual(gpecloud.eleito({"cargo": "PRESIDENTE", "tipo_admissao": "Vereador"}), "vereador")
        self.assertEqual(gpecloud.eleito({"cargo": "VICE PREFEITO MUNICIPAL", "tipo_admissao": "Vice-Prefeito"}),
                         "vice-prefeito")
        self.assertIsNone(gpecloud.eleito({"cargo": "SECRETARIO DO PREFEITO", "tipo_admissao": "Comissionado"}))
        self.assertIsNone(gpecloud.eleito({"cargo": "MOTORISTA", "tipo_admissao": "Conselho Tutelar"}))
        self.assertIsNone(gpecloud.bruto([{"tipo": "Desconto", "valor": "10.00"}]))
        self.assertEqual(gpecloud.bruto(_itens(9351)), 9451.0)

    def test_ler_pagina_html_e_json(self):
        pag = {"component": "portal/servidores/remuneracao", "version": "abc", "props": {"anos": [2026]}}
        h = f'<div id="app" data-page="{html.escape(json.dumps(pag))}"></div>'
        self.assertEqual(gpecloud.ler_pagina(h)["version"], "abc")
        self.assertEqual(gpecloud.ler_pagina(json.dumps(pag))["props"], {"anos": [2026]})
        with self.assertRaises(ConnectionError):
            gpecloud.ler_pagina("<html>Not Found</html>")


if __name__ == "__main__":
    unittest.main()
