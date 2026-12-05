"""Testes do robô da Portal Fácil (folha_municipal/robos/portalfacil.py), sem rede: um portal falso que responde
como o ASP.NET do Portal Fácil (latin-1, páginas de 25, busca por trecho do cargo).

    uv run -q python -m unittest tests.test_folha_municipal_portalfacil
"""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portalfacil as pf

BASE = "https://www.exemplo.mg.gov.br"


def _l1(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("latin-1")


class HttpFalso:
    """Faz o papel da `Sessao`: guarda os pedidos e responde pelo caminho."""

    def __init__(self, entidades=None, pagina=200, corpo_pagina=b"<html>tpc_serv_nome_lis</html>", cargos=None,
                 pessoas=None):
        self.tempo, self.tentativas = 20, 2
        self.pedidos = []
        self.entidades = entidades or []
        self.pagina, self.corpo_pagina = pagina, corpo_pagina
        self.cargos = cargos if cargos is not None else [
            "Agente Administrativo", "Prefeito Municipal", "Vice Prefeito", "Chefe Gabinete Prefeito",
            "Presidente da Câmara", "Vereador", "Agente Politico (Prefeito)"] + [f"Cargo {i}" for i in range(40)]
        self.pessoas = pessoas or {
            "Prefeito Municipal": [{"cdContraCheque": "11", "nmServidor": "Fulano De Tal", "nmCargo": "Prefeito Municipal",
                                    "nmTipo": "Folha Pagamento", "vldefault": "R$ 11.547,53"},
                                   {"cdContraCheque": "12", "nmServidor": "Fulano De Tal", "nmCargo": "Prefeito Municipal",
                                    "nmTipo": "13º Salário", "vldefault": "R$ 9.000,00"}],
            "Vice Prefeito": [{"cdContraCheque": "21", "nmServidor": "Beltrana Conceição", "nmCargo": "Vice Prefeito",
                               "nmTipo": "Folha Do Mês", "vldefault": "R$ 4.722,14"}],
            "Vereador": [{"cdContraCheque": "31", "nmServidor": "Vereador Um", "nmCargo": "Vereador",
                          "nmTipo": "Folha Pagamento", "vldefault": "R$ 5.000,00"}],
        }

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/servidores-por-cargos":
            return self.pagina, self.corpo_pagina
        metodo = (q.get("metodo") or [""])[0]
        if metodo == "GetEntidade":
            return 200, _l1(self.entidades)
        if metodo == "ServidorGetVinculo":
            return 200, _l1([{"id": v, "nome": v} for v in ["", "Efetivo", "Eletivo", "AGENTES POLÍTICOS SECRETÁRIOS"]])
        if metodo == "ServidorGetCompetencia":
            meses = ["13/2026", "11/2026", "10/2026", "09/2026", "00/0000"]
            return 200, _l1([{"id": m, "nome": m} for m in meses])
        if metodo in ("ServidorGetCargoGrid", "ServidorGetNomeGrid"):
            par = corpo["parameters"]
            if par["length"] > 25:
                return 200, b'{"draw":1,"recordsTotal":0,"recordsFiltered":0,"data":0}'
            if metodo == "ServidorGetCargoGrid":
                busca = pf.sem_acento(par["search"]["value"])
                todos = [{"nmCargo": c, "qtdeCargo": "1"} for c in self.cargos if busca in pf.sem_acento(c)]
            else:
                todos = self.pessoas.get(corpo["cargo"] or "vinculo:" + corpo["vinculo"], [])
            pag = todos[par["start"]:par["start"] + par["length"]]
            # o portal troca os dois totais: recordsTotal é o tamanho da página
            return 200, _l1({"draw": 1, "recordsTotal": len(pag), "recordsFiltered": len(todos), "data": pag})
        if metodo == "ServidorDetalhes":
            cd = q["cdContraCheque"][0]
            valores = {"11": ("R$ 16.394,36", "R$ 11.547,53"), "21": ("R$ 5.464,79", "R$ 4.722,14"),
                       "31": ("R$ 6.000,00", "R$ 5.000,00")}[cd]
            nome = {"11": "Fulano De Tal", "21": "Beltrana Conceição", "31": "Vereador Um"}[cd]
            return 200, _l1({"cdContraCheque": cd, "nmServidor": nome, "nuCPF": "***.723.616-**",
                             "nuProventos": valores[0], "nuValorLiquido": valores[1]})
        return 404, b"nao achei"


ORGAO = {"uf": "MG", "municipio": "Exemplo", "orgao": "prefeitura", "ibge": "3100000", "empresa": "portal-facil",
         "link": BASE + "/servidores-por-nomes"}


class Coletar(unittest.TestCase):
    def test_prefeitura(self):
        h = HttpFalso()
        linhas, resumo = pf.coletar(ORGAO, 2, pf.PortalFacil(BASE, h))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("fora: 13º Salário 2", resumo["consulta"])
        # só os mandatos da prefeitura; o vereador e o chefe de gabinete ficam de fora
        self.assertEqual(resumo["cargos"], "Agente Politico (Prefeito); Prefeito Municipal; Vice Prefeito")
        self.assertEqual(len(linhas), 4)
        pref = [x for x in linhas if x.mandato == "prefeito"]
        self.assertEqual({x.competencia for x in pref}, {"2026-11", "2026-10"})
        x = pref[0]
        self.assertEqual((x.nome, x.bruto, x.liquido, x.empresa), ("Fulano De Tal", 16394.36, 11547.53, "portal-facil"))
        self.assertEqual(x.fonte, BASE + "/tpc_serv_vis.aspx?cd=11&competencia=11%2F2026")
        vice = [x for x in linhas if x.mandato == "vice-prefeito"][0]
        self.assertEqual(vice.nome, "Beltrana Conceição")   # latin-1 lido certo
        # nunca pede mais de 25 por página e nunca guarda o CPF
        self.assertTrue(all((c or {}).get("parameters", {}).get("length", 25) <= 25 for _, c in h.pedidos))
        self.assertFalse(any("723.616" in str(v) for x in linhas for v in vars(x).values()))

    def test_paginas_de_cargos(self):
        h = HttpFalso(cargos=[f"Vereador {i}" for i in range(30)])
        p = pf.PortalFacil(BASE, h)
        self.assertEqual(len(p.cargos("", "11/2026")), 30)

    def test_camara_dentro_do_portal_da_prefeitura(self):
        h = HttpFalso(entidades=[{"id": 1, "nome": "PREFEITURA MUNICIPAL DE EXEMPLO"},
                                 {"id": 2, "nome": "CAMARA MUNICIPAL DE EXEMPLO"}])
        o = ORGAO | {"orgao": "camara", "link": BASE + "/servidores-por-nomes?idEntidade=2"}
        linhas, resumo = pf.coletar(o, 1, pf.PortalFacil(BASE, h))
        self.assertTrue(resumo["consulta"].endswith("?idEntidade=2"))
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertTrue(any("entidade=2" in u for u, _ in h.pedidos))

    def test_sem_a_entidade(self):
        h = HttpFalso(entidades=[{"id": 1, "nome": "PREFEITURA MUNICIPAL DE EXEMPLO"}])
        with self.assertRaises(SemConsulta):
            pf.coletar(ORGAO | {"orgao": "camara"}, 1, pf.PortalFacil(BASE, h))

    def test_cloudflare(self):
        h = HttpFalso(pagina=403, corpo_pagina=b"<title>Just a moment...</title>")
        with self.assertRaisesRegex(SemConsulta, "Cloudflare"):
            pf.coletar(ORGAO, 1, pf.PortalFacil(BASE, h))
        self.assertEqual(len(h.pedidos), 1)

    def test_versao_nova(self):
        h = HttpFalso(pagina=200, corpo_pagina=b'<script src="/_next/static/chunks/a.js"></script> serv_nome_lis')
        with self.assertRaisesRegex(SemConsulta, "versão nova"):
            pf.coletar(ORGAO, 1, pf.PortalFacil(BASE, h))


class PeloVinculo(unittest.TestCase):
    def test_prefeito_com_cargo_do_concurso(self):
        # Peçanha: o prefeito é "Odontologo (Prefeito)", vínculo "Eletivo"; o vice tem o cargo certo
        h = HttpFalso(cargos=["Odontologo (Prefeito)", "Vice-Prefeito"], pessoas={
            "Vice-Prefeito": [{"cdContraCheque": "21", "nmServidor": "Beltrana", "nmCargo": "Vice-Prefeito",
                               "nmTipo": "Folha Do Mês"}],
            "vinculo:Eletivo": [{"cdContraCheque": "11", "nmServidor": "Fulano", "nmCargo": "Odontologo (Prefeito)",
                                 "nmTipo": "Folha Do Mês"},
                                {"cdContraCheque": "21", "nmServidor": "Beltrana", "nmCargo": "Vice-Prefeito",
                                 "nmTipo": "Folha Do Mês"}]})
        linhas, resumo = pf.coletar(ORGAO, 2, pf.PortalFacil(BASE, h))
        self.assertEqual(sorted((x.competencia, x.mandato) for x in linhas),
                         [("2026-10", "prefeito"), ("2026-10", "vice-prefeito"),
                          ("2026-11", "prefeito"), ("2026-11", "vice-prefeito")])
        self.assertIn("Odontologo (Prefeito) (vínculo Eletivo)", resumo["cargos"])
        # o vínculo dos secretários não é pedido
        self.assertFalse(any("SECRET" in str((c or {}).get("vinculo", "")) for _, c in h.pedidos))

    def test_eleito_pelo_vinculo(self):
        self.assertEqual(pf.eleito_pelo_vinculo("Agente Administrativo (Agente Pólítico)",
                                                "AGENTES POLÍTICOS PREFEITO"), "prefeito")
        self.assertEqual(pf.eleito_pelo_vinculo("Odontologo (Prefeito)", "Eletivo"), "prefeito")
        self.assertIsNone(pf.eleito_pelo_vinculo("Motorista (Gabinete)", "Eletivo"))


class Partes(unittest.TestCase):
    def test_eleito(self):
        self.assertEqual(pf.eleito("AGENTE POLITICO (PREFEITO)"), "prefeito")
        self.assertEqual(pf.eleito("51-VEREADOR"), "vereador")
        self.assertEqual(pf.eleito("Vice Prefeito"), "vice-prefeito")
        self.assertIsNone(pf.eleito("Chefe Gabinete Prefeito"))
        self.assertIsNone(pf.eleito("Assessor (Vereador)"))
        self.assertEqual(pf.eleito("Odontologo (Prefeito)"), "prefeito")
        self.assertEqual(pf.eleito("Medico (Vice-Prefeito)"), "vice-prefeito")
        self.assertIsNone(pf.eleito("Motorista (Gabinete do Prefeito)"))
        self.assertEqual(pf.eleito("Agente Político I (Vice-Prefeito)"), "vice-prefeito")

    def test_mes_e_numero(self):
        self.assertEqual(pf._mes("11/2026"), (2026, 11))
        self.assertIsNone(pf._mes("13/2026"))
        self.assertIsNone(pf._mes("00/0000"))
        self.assertEqual(pf._num("R$ 16.394,36"), 16394.36)
        self.assertIsNone(pf._num(""))

    def test_texto(self):
        self.assertEqual(pf._texto("Conceição".encode("latin-1")), "Conceição")
        self.assertEqual(pf._texto("Conceição".encode("utf-8")), "Conceição")
        self.assertEqual(pf._conserta("SALÃ\x81RIO"), "SALÁRIO")
        self.assertEqual(pf._conserta("Salã\x81Rio"), "Salário")

    def test_base(self):
        self.assertEqual(pf.base_do_link("https://transparencia.uba.mg.gov.br/servidores?x=1"),
                         "https://transparencia.uba.mg.gov.br")
        with self.assertRaises(SemConsulta):
            pf.base_do_link("")


if __name__ == "__main__":
    unittest.main()
