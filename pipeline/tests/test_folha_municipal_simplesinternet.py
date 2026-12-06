"""Testes do robô da Simples Internet (Piauí), sem rede: a lista por cargo, o cursor e o detalhe.

    uv run -q python -m unittest tests.test_folha_municipal_simplesinternet
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import simplesinternet as si

PREF = {"ibge": "2201200", "uf": "PI", "municipio": "Barras", "orgao": "prefeitura",
        "link": "https://transparencia.barras.pi.gov.br/#!/tabela/ServidorFolha/listar"}
CAMARA = {"ibge": "2201507", "uf": "PI", "municipio": "Batalha", "orgao": "camara",
          "link": "https://www.batalha.pi.leg.br/"}


def reg(i, nome, cargo, total=1000.0, liquido=800.0):
    return {"id": i, "matricula": i, "cargo_descricao": cargo, "remuneracao_total": total,
            "remuneracao_liquida": liquido, "provisorio": False, "pessoa": {"nome": nome}}


class Sessao:
    def __init__(self, regs, comp):
        self.regs, self.comp, self.pedidos = regs, comp, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        u = urlsplit(url)
        if u.path.endswith("/servidores"):
            q = parse_qs(u.query)
            achados = [r for r in self.regs if q["cargo"][0] in r["cargo_descricao"]]
            if "cursor" in q:   # 2ª página
                corpo = {"data": achados[1:], "pagination": {"has_more": False, "next_cursor": None}}
            else:
                corpo = {"data": achados[:1], "pagination": {"has_more": len(achados) > 1, "next_cursor": "abc"}}
        else:
            i = u.path.rsplit("/", 1)[1]
            r = next(x for x in self.regs if x["id"] == i)
            corpo = dict(r, cpf_mascarado="***.123.456-**", remuneracao_competencia=self.comp[i])
        return 200, "application/json", json.dumps(corpo).encode()


class TesteSimplesInternet(unittest.TestCase):
    def test_host_e_cabecalhos(self):
        self.assertEqual(si.host(PREF), "transparencia.barras.pi.gov.br")
        self.assertEqual(si.host(CAMARA), "transparencia.batalha.pi.leg.br")
        h = si.cabecalhos("transparencia.batalha.pi.leg.br")
        self.assertEqual((h["tenant_id"], h["Origin"]), ("batalha", "https://transparencia.batalha.pi.leg.br"))
        self.assertNotIn("Authorization", h)

    def test_competencia(self):
        self.assertEqual(si.competencia("2026/04"), "2026-04")
        self.assertIsNone(si.competencia("2026/13"))
        self.assertIsNone(si.competencia(None))

    def test_prefeitura(self):
        regs = [reg("a", "EDILSON SOUSA", "PREFEITO MUNICIPAL", 23458.5, 17199.8),
                reg("b", "CLAUDIO SILVA", "VICE PREFEITO", 18506.15, 13609.34),
                reg("c", "CARLOS MONTE", "PREFEITO MUNICIPAL"),          # mandato antigo
                reg("d", "JOSE", "ASSESSOR DO PREFEITO")]
        s = Sessao(regs, {"a": "2026/04", "b": "2026/04", "c": "2020/12", "d": "2026/04"})
        linhas, resumo = si.coletar(PREF, 12, s, hoje=date(2026, 12, 6))
        self.assertEqual(sorted((x.nome, x.mandato, x.competencia, x.bruto, x.liquido) for x in linhas),
                         [("CLAUDIO SILVA", "vice-prefeito", "2026-04", 18506.15, 13609.34),
                          ("EDILSON SOUSA", "prefeito", "2026-04", 23458.5, 17199.8)])
        self.assertEqual(resumo["ultimo_mes"], "2026-04")
        # o cursor é seguido e todo pedido leva o Origin e o tenant do site
        self.assertTrue(any("cursor=abc" in u for u, _ in s.pedidos))
        self.assertTrue(all(h["tenant_id"] == "barras" and h["Origin"] == "https://transparencia.barras.pi.gov.br"
                            for _, h in s.pedidos))
        # o detalhe do assessor não é aberto
        self.assertFalse(any(u.endswith("/servidores/d") for u, _ in s.pedidos))

    def test_camara_mesa(self):
        regs = [reg("a", "ANA LIMA", "VEREADOR"), reg("b", "THYAGO RODRIGUES", "PRESIDENTE"),
                reg("c", "JOAO", "PRESIDENTE DA COMISSAO DE LICITACAO")]
        s = Sessao(regs, {"a": "2026/10", "b": "2026/10", "c": "2026/10"})
        linhas, _ = si.coletar(CAMARA, 12, s, hoje=date(2026, 12, 6),
                               eleitos=[("VEREADOR", "ANA LIMA"), ("VEREADOR", "THYAGO RODRIGUES")])
        self.assertEqual(sorted(x.nome for x in linhas), ["ANA LIMA", "THYAGO RODRIGUES"])

    def test_volta_ate_24_meses(self):
        # o portal parou em 12/2025: ainda vale, como nos robôs mensais
        s = Sessao([reg("a", "EDILSON SOUSA", "PREFEITO MUNICIPAL")], {"a": "2025/12"})
        linhas, resumo = si.coletar(PREF, 12, s, hoje=date(2026, 12, 6))
        self.assertEqual([x.competencia for x in linhas], ["2025-12"])
        # parado há mais de 24 meses: sem consulta, com o mês da última remuneração
        s = Sessao([reg("a", "EDILSON SOUSA", "PREFEITO MUNICIPAL")], {"a": "2024/12"})
        with self.assertRaisesRegex(SemConsulta, "2024-12"):
            si.coletar(PREF, 12, s, hoje=date(2026, 12, 6))

    def test_429_espera_e_tenta_de_novo(self):
        class Limitada(Sessao):
            def __init__(self, *a):
                super().__init__(*a)
                self.recusas = 2

            def pedir(self, url, **kw):
                if self.recusas:
                    self.recusas -= 1
                    return 429, "application/json", b'{"message": "Too many requests"}'
                return super().pedir(url, **kw)

        esperas = []
        s = Limitada([reg("a", "EDILSON SOUSA", "PREFEITO MUNICIPAL")], {"a": "2026/04"})
        linhas, _ = si.coletar(PREF, 12, s, hoje=date(2026, 12, 6), dormir=esperas.append)
        self.assertEqual(len(linhas), 1)
        self.assertEqual(esperas, [30, 60])

    def test_sem_cargos(self):
        with self.assertRaises(SemConsulta):
            si.coletar(PREF, 12, Sessao([], {}), hoje=date(2026, 12, 6))


if __name__ == "__main__":
    unittest.main()
