"""Robô da Lemarq sem rede: respostas falsas do Portal da Folha."""

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import lemarq

LISTA = {"landlord": True, "orgaos": [
    {"nome": "CM - Patu", "dominio": "cmpatu.portalfolha.lemarq.inf.br"},
    {"nome": "CM - São José", "dominio": "cmsjserido.portalfolha.lemarq.inf.br"},
    {"nome": "PM - Sao Jose", "dominio": "pmsaojose.portalfolha.lemarq.inf.br"},
    {"nome": "IP - patu", "dominio": "ippatu.portalfolha.lemarq.inf.br"},
]}
NOMES = {"cmpatu": "CAMARA MUNICIPAL DE PATU", "cmsjserido": "SAO JOSE DO SERIDO CAMARA MUNICIPAL",
         "pmsaojose": "MUNICIPIO DE SAO JOSE DO SERIDO", "cmalmino": "CAMARA MUNICIPAL DE ALMINO AFONSO"}


def linha(nome, cargo, ano, mes, prov, liq, tipo="Mensal"):
    return {"id": hash((nome, ano, mes, tipo)) % 10**9, "matricula": "000609-6", "nome": nome,
            "secretaria": "CAMARA", "cargo": cargo, "ano": ano, "mes": mes, "tipo": tipo,
            "proventos": prov, "descontos": round(prov - liq, 2), "liquido": liq}


def folha_patu():
    out = []
    for ano, mes in [(2026, m) for m in range(11, 0, -1)] + [(2025, 12), (2025, 11)]:
        out.append(linha("SUETONEO PRESIDENTE", "VEREADOR PRESIDENTE", ano, mes, 10300.0, 6291.65))
        out.append(linha("MAGDA VEREADORA", "VEREADOR", ano, mes, 7800.0, 3386.98))
        out.append(linha("JOAO TESOUREIRO", "TESOUREIRO", ano, mes, 3379.0, 3108.94))
    out.append(linha("MAGDA VEREADORA", "VEREADOR", 2026, 6, 3500.0, 3500.0, "13° Adiantamento Parcial"))
    out.append(linha("THIAGO SAIU", "VEREADOR", 2026, 10, 5280.0, 4950.65, "Rescisão"))
    # dezembro só com o 13º, antes da folha mensal: não é o salário do mês
    out.append(linha("MAGDA VEREADORA", "VEREADOR", 2026, 12, 7800.0, 7800.0, "13° Parcela Final"))
    out.append(linha("JOAO TESOUREIRO", "TESOUREIRO", 2026, 12, 3379.0, 3379.0, "13° Parcela Final"))
    return out


class PortalFalso(lemarq.Lemarq):
    def __init__(self, destinos=None, por_pagina=200):
        super().__init__(http=object())
        self.destinos, self.pedidos, self.por_pagina = destinos or {}, [], por_pagina

    def destino(self, url):
        self.pedidos.append(url)
        return self.destinos.get(url, "")

    def json(self, url):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        sub = u.hostname.split(".")[0]
        if u.hostname == "portalfolha.lemarq.inf.br":
            return LISTA
        if u.path == "/api/orgao":
            return {"landlord": False, "nome": NOMES[sub]} if sub in NOMES else None
        assert sub == "cmpatu", url
        if u.path == "/api/remuneracoes/filtros":
            return {"data": [{"chave": "ano", "opcoes": [{"valor": "2026"}, {"valor": "2025"}]},
                             {"chave": "cargo", "opcoes": [{"valor": v} for v in
                                                           ("ASSESSOR DA PRESIDENCIA", "TESOUREIRO", "VEREADOR",
                                                            "VEREADOR PRESIDENTE")]}]}
        assert u.path == "/api/remuneracoes", url
        rs = folha_patu()
        if "filtros[cargo][]" in q:
            rs = [r for r in rs if r["cargo"] in q["filtros[cargo][]"]]
        if "filtros[ano][]" in q:
            rs = [r for r in rs if str(r["ano"]) in q["filtros[ano][]"]]
        rs.sort(key=lambda r: (-r["ano"], -r["mes"]))
        n = min(int(q.get("por_pagina", ["10"])[0]), self.por_pagina)
        p = int(q.get("pagina", ["1"])[0])
        return {"data": rs[(p - 1) * n:p * n], "meta": {"last_page": max(1, -(-len(rs) // n)), "total": len(rs)}}


PATU = {"uf": "RN", "municipio": "Patu", "orgao": "camara", "ibge": "2409308", "empresa": "outra:lemarq.inf.br",
        "link": "https://cmpatu.portalfolha.lemarq.inf.br/remuneracoes"}


class TestLemarq(unittest.TestCase):
    def test_coleta_meses_eleitos_e_folha_mensal(self):
        e = PortalFalso(por_pagina=7)   # força a paginação
        linhas, resumo = lemarq.coletar(PATU, 12, e)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR PRESIDENTE")
        self.assertEqual(resumo["consulta"], "https://cmpatu.portalfolha.lemarq.inf.br/remuneracoes")
        comps = {l.competencia for l in linhas}
        self.assertEqual(min(comps), "2025-12")   # 12 meses: 2025-12 a 2026-11, sem 2025-11
        self.assertNotIn("JOAO TESOUREIRO", {l.nome for l in linhas})
        # só os cargos de mandato são pedidos ao portal
        pedidos = [p for p in e.pedidos if "filtros%5Bcargo" in p]
        self.assertTrue(pedidos)
        self.assertTrue(all("TESOUREIRO" not in p and "ASSESSOR" not in p for p in pedidos))
        # em junho há o 13º: fica a folha mensal
        jun = [l for l in linhas if l.nome == "MAGDA VEREADORA" and l.competencia == "2026-06"]
        self.assertEqual(len(jun), 1)
        self.assertEqual((jun[0].bruto, jun[0].liquido, jun[0].situacao), (7800.0, 3386.98, ""))
        pres = [l for l in linhas if l.cargo == "VEREADOR PRESIDENTE"]
        self.assertEqual({l.mandato for l in pres}, {"vereador"})
        self.assertEqual(len(pres), 12)
        # sem folha mensal no mês, fica a rescisão e a situação diz
        r = [l for l in linhas if l.nome == "THIAGO SAIU"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0].bruto, r[0].competencia), (5280.0, "2026-10"))
        self.assertIn("Rescisão", r[0].situacao)
        self.assertTrue(all(l.empresa == "lemarq" and l.ibge == 2409308 for l in linhas))
        self.assertNotIn("2026-12", comps)

    def test_link_antigo_redireciona(self):
        o = {"uf": "RN", "municipio": "Almino Afonso", "orgao": "camara", "ibge": "2400604",
             "link": "https://transparenciarh.lemarq.inf.br/00_treemenu/?rhportal_empresa=9"}
        e = PortalFalso({o["link"]: "https://cmalmino.portalfolha.lemarq.inf.br/"})
        self.assertEqual(lemarq.achar_host(e, o)[0], "cmalmino.portalfolha.lemarq.inf.br")

    def test_link_sem_orgao_usa_a_lista(self):
        o = {"uf": "RN", "municipio": "São José do Seridó", "orgao": "prefeitura", "ibge": "2412401",
             "link": "https://transparenciarh.lemarq.inf.br/grid_rhfec_fichafinanceira/grid_rhfec_fichafinanceira.php"}
        e = PortalFalso({o["link"]: o["link"]})
        self.assertEqual(lemarq.achar_host(e, o)[0], "pmsaojose.portalfolha.lemarq.inf.br")
        o["orgao"] = "camara"
        self.assertEqual(lemarq.achar_host(e, o)[0], "cmsjserido.portalfolha.lemarq.inf.br")

    def test_fora_do_portal_e_sispub(self):
        o = {"uf": "RN", "municipio": "Governador Dix-Sept Rosado", "orgao": "prefeitura", "ibge": "2404309",
             "link": "https://transparencia.lemarq.inf.br/menu/?uf=rn&rnp=RNP049"}
        with self.assertRaisesRegex(SemConsulta, "não abre"):
            lemarq.achar_host(PortalFalso(), o)
        o["link"] = "https://transparencia.sispub.lemarq.inf.br/RNC112/2026/rh/transparencia/servidores"
        with self.assertRaisesRegex(SemConsulta, "PDF"):
            lemarq.achar_host(PortalFalso(), o)

    def test_nome_de_outro_orgao_nao_vale(self):
        # o endereço do link é da Câmara, mas o órgão é a prefeitura de Patu (que não está na lista)
        o = dict(PATU, orgao="prefeitura")
        with self.assertRaisesRegex(SemConsulta, "sem o nome deste órgão"):
            lemarq.achar_host(PortalFalso(), o)

    def test_mandato_e_confere(self):
        self.assertEqual(lemarq.mandato_no_orgao("PRESIDENTE", "camara"), "vereador")
        self.assertIsNone(lemarq.mandato_no_orgao("PRESIDENTE", "prefeitura"))
        self.assertIsNone(lemarq.mandato_no_orgao("ASSESSORIA DA PRESIDENCIA", "camara"))
        self.assertEqual(lemarq.mandato_no_orgao("VICE PREFEITO MUNICIPAL", "prefeitura"), "vice-prefeito")
        self.assertTrue(lemarq.confere("UMARIZAL CAMARA MUNICIPAL", {"municipio": "Umarizal", "orgao": "camara"}))
        self.assertTrue(lemarq.confere("MUNICIPIO DE UMARIZAL", {"municipio": "Umarizal", "orgao": "prefeitura"}))
        self.assertFalse(lemarq.confere("MUNICIPIO DE UMARIZAL", {"municipio": "Umarizal", "orgao": "camara"}))
        self.assertFalse(lemarq.confere("CAMARA MUNICIPAL DE PATU", {"municipio": "Upanema", "orgao": "camara"}))

    def test_so_campos_descarta_o_resto(self):
        r = lemarq._so_campos(dict(linha("A", "VEREADOR", 2026, 1, 1.0, 1.0), cpf="00000000000"))
        self.assertNotIn("cpf", r)
        self.assertNotIn("matricula", r)


if __name__ == "__main__":
    unittest.main()
