"""Robô da Elotech, sem rede: um Http falso responde como a API do portal (Oxy e eloweb)."""

from __future__ import annotations

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import elotech


def _folha(ano, mes, venc, desc, tipo=1, nome="Folha Normal"):
    return {"anoCompetencia": ano, "mesCompetencia": mes, "vencimentos": venc, "descontos": desc,
            "tipoFolha": tipo, "descricaoTipoFolha": nome}


class HttpFalso:
    """Guarda os pedidos e responde pela rota; `servidores` é {(entidade, ano): [pessoas]}."""

    def __init__(self, entidades, exercicios, servidores, detalhes, por_pagina=100):
        self.entidades, self.exercicios, self.servidores, self.detalhes = entidades, exercicios, servidores, detalhes
        self.por_pagina, self.pedidos = por_pagina, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        u = urllib.parse.urlsplit(url)
        caminho = u.path.removeprefix("/portaltransparencia-api/api")
        q = dict(urllib.parse.parse_qsl(u.query))
        h = cabecalhos or {}
        self.pedidos.append((caminho, q, h))
        if caminho == "/entidades/lista":
            return 200, json.dumps(self.entidades).encode()
        if caminho.startswith("/exercicios/entidade/"):
            ent = int(caminho.rsplit("/", 1)[1])
            anos = [{"id": {"entidade": {"id": ent}, "exercicio": a}} for a in self.exercicios]
            return 200, json.dumps(anos).encode()
        if caminho == "/servidores":
            assert h["entidade"] == q["entidade"] and h["exercicio"] == q["exercicio"], (h, q)
            todos = [s for s in self.servidores.get((int(q["entidade"]), int(q["exercicio"])), [])
                     if q["cargo"].lower() in s["descricaoCargo"].lower()]
            p, n = int(q["page"]), self.por_pagina
            paginas = max(1, -(-len(todos) // n))
            return 200, json.dumps({"content": todos[p * n:(p + 1) * n], "totalPages": paginas,
                                    "last": p + 1 >= paginas}).encode()
        if caminho.startswith("/servidores/"):
            d = self.detalhes.get((caminho, int(h["exercicio"])))
            return (200, json.dumps(d).encode()) if d else (404, b'{"status":404}')
        return 404, b"{}"


ENTIDADES = [{"id": 1, "nome": "MUNICIPIO DE X", "tipo": "E", "entidadePrincipal": 1},
             {"id": 2, "nome": "FUNDO DE SAUDE", "tipo": "D", "entidadePrincipal": 1},
             {"id": 6, "nome": "CAMARA MUNICIPAL DE X", "tipo": "L", "entidadePrincipal": 1},
             {"id": 11, "nome": "NAO USAR - PM", "tipo": "E", "entidadePrincipal": 1}]


def _oxy():
    """Portal Oxy (descontos negativos, detalhe por vínculo/matrícula/entidade de origem)."""
    vice = {"matricula": 1814, "vinculo": "FUNCIONARIO", "entidade": None, "nome": "CLAUDIO VICE",
            "descricaoCargo": "Vice Prefeito", "situacao": "ATIVO"}
    prefeito = {"matricula": 10, "vinculo": "FUNCIONARIO", "entidade": None, "nome": "ANA PREFEITA",
                "descricaoCargo": "PREFEITA MUNICIPAL", "situacao": "ATIVO"}
    secretario = {"matricula": 20, "vinculo": "FUNCIONARIO", "entidade": None, "nome": "SECRETARIO",
                  "descricaoCargo": "Secretario do Prefeito", "situacao": "ATIVO"}
    vereador = {"matricula": 30, "vinculo": "FUNCIONARIO", "entidade": None, "nome": "VEREADOR NA FOLHA",
                "descricaoCargo": "Vereador", "situacao": "ATIVO"}
    det_vice_26 = {"dadosFinanceiros": [_folha(2026, m, 10000.0, -2453.35) for m in range(1, 12)]
                   + [_folha(2026, 12, 5000.0, 0, 4, "Folha 13º Sal. 1ª Parcela")]}
    det_vice_25 = {"dadosFinanceiros": [_folha(2025, m, 10000.0, -2453.35) for m in range(1, 13)]
                   + [_folha(2025, 12, 10000.0, -1000.0, 5, "Folha 13º Sal. 2ª Parcela")]}
    det_pref_26 = {"dadosFinanceiros": [_folha(2026, m, 20000.0, -5000.0) for m in range(1, 12)]}
    det_pref_25 = {"dadosFinanceiros": []}
    return HttpFalso(
        ENTIDADES, [2026, 2025, 2024],
        {(1, 2026): [vice, prefeito, secretario, vereador], (1, 2025): [vice]},
        {("/servidores/FUNCIONARIO/1814/0", 2026): det_vice_26, ("/servidores/FUNCIONARIO/1814/0", 2025): det_vice_25,
         ("/servidores/FUNCIONARIO/10/0", 2026): det_pref_26, ("/servidores/FUNCIONARIO/10/0", 2025): det_pref_25})


PREF = {"uf": "RO", "municipio": "X", "orgao": "prefeitura", "ibge": "1100999", "empresa": "elotech",
        "link": "https://x.oxy.elotech.com.br/portaltransparencia/1/servidores"}


class Elotech(unittest.TestCase):
    def test_prefeitura_oxy(self):
        http = _oxy()
        linhas, resumo = elotech.coletar(PREF, 12, elotech.Elotech("https://x.oxy.elotech.com.br", http))
        # dezembro de 2026 só tem o 13º: ainda não é mês publicado; os 12 meses vão de 2025-12 a 2026-11
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "PREFEITA MUNICIPAL; Vice Prefeito")
        self.assertEqual(resumo["consulta"], "https://x.oxy.elotech.com.br/portaltransparencia/1/servidores")
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito"})  # vereador e secretário fora
        self.assertNotIn("2026-12", {l.competencia for l in linhas})
        vice = {l.competencia: l for l in linhas if l.mandato == "vice-prefeito"}
        self.assertEqual(len(vice), 12)
        self.assertEqual((vice["2026-11"].bruto, vice["2026-11"].liquido), (10000.0, 7546.65))
        # dezembro de 2025: folha normal + 13º somados
        self.assertEqual((vice["2025-12"].bruto, vice["2025-12"].liquido), (20000.0, 16546.65))
        pref = [l for l in linhas if l.mandato == "prefeito"]
        self.assertEqual(len(pref), 11)
        self.assertEqual((pref[0].nome, pref[0].ibge, pref[0].empresa), ("ANA PREFEITA", 1100999, "elotech"))
        # só pediu cargos de mandato, com os cabeçalhos entidade e exercício, e não passou de 2025
        buscas = [(q["cargo"], h["entidade"], h["exercicio"]) for c, q, h in http.pedidos if c == "/servidores"]
        self.assertIn(("PREFEIT", "1", "2026"), buscas)
        self.assertTrue(all(c in elotech.BUSCA_CARGOS for c, _, _ in buscas))
        self.assertNotIn("2024", {a for _, _, a in buscas})
        self.assertFalse(any("cpf" in q for _, q, _ in http.pedidos))

    def test_camara_eloweb_com_link_da_prefeitura(self):
        """O link aponta a entidade 1 (prefeitura); o robô acha a Câmara (tipo L) no mesmo portal."""
        ver = [{"matricula": 98 + i, "entidade": 5, "nome": f"VEREADOR {i}", "descricaoCargo": "VEREADOR",
                "situacao": "ATIVO"} for i in range(3)]
        pres = {"matricula": 200, "entidade": 5, "nome": "PRESIDENTE", "descricaoCargo": "PRESIDENTE CAMARA",
                "situacao": "ATIVO"}
        assessor = {"matricula": 300, "entidade": 5, "nome": "ASSESSOR", "descricaoCargo": "ASSESSOR DE VEREADOR",
                    "situacao": "ATIVO"}
        det = {(f"/servidores/{s['matricula']}", 2026): {"dadosFinanceiros": [
            _folha(2026, m, 7677.7, 3300.05, 1, "FOLHA NORMAL") for m in range(1, 4)]
            + [_folha(2026, m, 1000.0, None, 12, "FOLHA AUXILIO ALIMENTAÇÃO") for m in range(1, 4)]
            + [_folha(2026, 2, 3558.52, 0, 30, "DIÁRIAS")]}
            for s in ver + [pres]}
        http = HttpFalso(ENTIDADES, [2026], {(6, 2026): ver + [pres, assessor]}, det, por_pagina=2)
        orgao = PREF | {"orgao": "camara", "link": "https://x.eloweb.net/portaltransparencia/1/servidores"}
        linhas, resumo = elotech.coletar(orgao, 12, elotech.Elotech("https://x.eloweb.net", http))
        self.assertEqual(resumo["consulta"], "https://x.eloweb.net/portaltransparencia/6/servidores")
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-03", 3))
        self.assertEqual(len(linhas), 4 * 3)  # 3 vereadores + presidente, 3 meses (a busca é paginada de 2 em 2)
        self.assertEqual({l.mandato for l in linhas}, {"vereador"})
        # descontos positivos; auxílio somado; diárias fora
        self.assertEqual({(l.bruto, l.liquido) for l in linhas}, {(8677.7, 5377.65)})
        self.assertNotIn("ASSESSOR", {l.nome for l in linhas})

    def test_sem_consulta(self):
        # portal sem Câmara
        http = HttpFalso([e for e in ENTIDADES if e["tipo"] != "L"], [2026], {}, {})
        orgao = PREF | {"orgao": "camara", "link": "https://x.eloweb.net/portaltransparencia/4/servidores"}
        with self.assertRaises(SemConsulta):
            elotech.coletar(orgao, 12, elotech.Elotech("https://x.eloweb.net", http))
        # eleito na lista, mas sem nenhum valor por mês
        prefeito = {"matricula": 1, "vinculo": "F", "entidade": None, "nome": "A", "descricaoCargo": "PREFEITO"}
        sem_valor = HttpFalso(ENTIDADES, [2026], {(1, 2026): [prefeito]},
                              {("/servidores/F/1/0", 2026): {"dadosFinanceiros": []}})
        with self.assertRaises(SemConsulta):
            elotech.coletar(PREF, 12, elotech.Elotech("https://x", sem_valor))

    def test_sem_eleitos(self):
        http = HttpFalso(ENTIDADES, [2026, 2025], {}, {})
        linhas, resumo = elotech.coletar(PREF, 12, elotech.Elotech("https://x", http))
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["cargos"]), ([], 0, ""))

    def test_html_no_lugar_da_api(self):
        class Html:
            def chamar(self, url, corpo=None, cabecalhos=None):
                return 200, b"<!doctype html><html></html>"
        with self.assertRaises(SemConsulta):
            elotech.coletar(PREF, 12, elotech.Elotech("https://x", Html()))

    def test_ler_link(self):
        self.assertEqual(elotech.ler_link("https://a.eloweb.net/portaltransparencia/3/servidores/detalhes?vinculo="
                                          "undefined&matricula=120&entidadeOrigem=3"), ("https://a.eloweb.net", 3))
        link = ("https://terraboa.eloweb.net/portaltransparencia/servidores/detalhes?vinculo=null&matricula=1"
                "&entidadeOrigem=1")
        self.assertEqual(elotech.ler_link(link), ("https://terraboa.eloweb.net", 1))
        # domínio da Elotech sempre em https; domínio próprio guarda o esquema do link
        self.assertEqual(elotech.ler_link("http://a.eloweb.net/portaltransparencia/2/servidores"),
                         ("https://a.eloweb.net", 2))
        self.assertEqual(elotech.ler_link("http://transparencia.x.pr.gov.br:8080/portaltransparencia/1/servidores"),
                         ("http://transparencia.x.pr.gov.br:8080", 1))
        self.assertEqual(elotech.mandato_do_cargo("Subsidio de Vereador"), "vereador")
        self.assertEqual(elotech.mandato_do_cargo("Subsidio Presidente da Câmara"), "vereador")
        self.assertIsNone(elotech.mandato_do_cargo("Assessor de Vereador"))
        # só "PRESIDENTE": na Câmara é o vereador presidente; fora dela, não é mandato
        self.assertEqual(elotech.mandato_do_cargo("PRESIDENTE ", "camara"), "vereador")
        self.assertEqual(elotech.mandato_do_cargo("Presidente da Mesa", "camara"), "vereador")
        self.assertIsNone(elotech.mandato_do_cargo("PRESIDENTE "))
        self.assertIsNone(elotech.mandato_do_cargo("PRESIDENTE", "prefeitura"))
        self.assertIsNone(elotech.mandato_do_cargo("PRESIDENTE DA COMISSAO DE LICITACAO", "camara"))
        self.assertEqual(elotech.escolher_entidade(ENTIDADES, "prefeitura", None), 1)
        self.assertEqual(elotech.escolher_entidade(ENTIDADES, "prefeitura", 11), 1)  # "NAO USAR"
        self.assertEqual(elotech.escolher_entidade(ENTIDADES, "camara", 2), 6)

    def test_resposta_cortada(self):
        """O servidor às vezes fecha a conexão no meio do JSON grande: o robô pede de novo; se não vier inteiro, é erro."""
        class Cortando:
            def __init__(self, respostas):
                self.respostas, self.pedidos = list(respostas), 0

            def chamar(self, url, corpo=None, cabecalhos=None):
                self.pedidos += 1
                return 200, self.respostas.pop(0)

        inteiro = json.dumps([{"id": {"exercicio": 2026}}]).encode()
        http = Cortando([inteiro[:-5], inteiro])
        self.assertEqual(elotech.Elotech("https://x.eloweb.net", http).exercicios(7), [2026])
        self.assertEqual(http.pedidos, 2)
        http = Cortando([inteiro[:-5]] * 3)
        with self.assertRaisesRegex(ConnectionError, "cortada"):
            elotech.Elotech("https://x.eloweb.net", http).exercicios(7)
        self.assertFalse(elotech.cortado(b"<html>"))  # página HTML continua sendo 'sem consulta', não corte

    def test_portal_de_cidade_homonima(self):
        """tapejara.eloweb.net é de Tapejara/PR: a Tapejara do RS não pode ser lida nele."""
        lista = [{"id": 1, "nome": "MUNICIPIO DE TAPEJARA", "tipo": "E", "cidade": "Tapejara", "uf": "PR"},
                 {"id": 7, "nome": "CAMARA MUNICIPAL DE TAPEJARA", "tipo": "L", "cidade": "Tapejara", "uf": "PR"}]
        elotech.conferir_estado(lista, {"uf": "PR", "municipio": "Tapejara"})
        elotech.conferir_estado([{"id": 1, "tipo": "E"}], {"uf": "RS", "municipio": "Tapejara"})  # sem uf: não dá para dizer
        with self.assertRaisesRegex(SemConsulta, "Tapejara/PR, não de Tapejara/RS"):
            elotech.conferir_estado(lista, {"uf": "RS", "municipio": "Tapejara"})


if __name__ == "__main__":
    unittest.main()
