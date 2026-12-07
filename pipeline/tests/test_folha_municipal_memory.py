"""Testes do robô da Memory (folha_municipal/robos/memory.py), sem rede: respostas falsas do portal.

    uv run -q python -m unittest tests.test_folha_municipal_memory
"""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import memory

PM = {"codigo_auxiliar": "9BQNHD", "codigo_entidade": 1, "descricao": "PM Mutum", "codigo_municipio": 3144003}
CM = {"codigo_auxiliar": "9BQNHE", "codigo_entidade": 2, "descricao": "CM Mutum", "codigo_municipio": 3144003}
ORGAO = {"ibge": "3144003", "uf": "MG", "municipio": "Mutum", "orgao": "camara", "empresa": "memory",
         "link": "https://ilai.memory.com.br/#/public/inicio", "site": "https://camaramutum.mg.gov.br/"}

SERVIDORES = {
    2026: [{"numero_matricula": 165, "nome_servidor": "FULANO DE TAL ", "funcao": "VEREADOR",
            "situacao_admissional": "AG. POLIT. LEGISLATIVO", "situacao_atual": "ATIVO    "},
           {"numero_matricula": 7, "nome_servidor": "ASSESSOR", "funcao": "ASSESSOR DE VEREADOR",
            "situacao_admissional": "COMISSIONADO", "situacao_atual": "ATIVO"},
           {"numero_matricula": 9, "nome_servidor": "BELTRANA", "funcao": "AGENTE POLITICO",
            "situacao_admissional": "AGENTES POLÍTICOS PRESIDENTE DA CAMARA", "situacao_atual": "ATIVO"}],
    2025: [{"numero_matricula": 165, "nome_servidor": "FULANO DE TAL", "funcao": "VEREADOR",
            "situacao_admissional": "AG. POLIT. LEGISLATIVO", "situacao_atual": "ATIVO"}],
}


def _folha(mes, ano, bruto, liquido, tipo="Folha Mensal            "):
    return {"competencia": f"{mes}/{ano}", "tipo_folha": tipo, "valor_total_proventos": bruto,
            "valor_total_liquido": liquido}


FOLHAS = {
    (2026, 165): [_folha(1, 2026, 10288.08, 7651.24), _folha(2, 2026, 14113.08, 7651.24)],
    (2026, 9): [_folha(2, 2026, 11000, 8000)],
    (2025, 165): [_folha(11, 2025, 9901.91, 7501.96), _folha(11, 2025, 4950.96, 4950.96, "13º Salário"),
                  _folha(12, 2025, 9901.91, 7501.96), _folha(12, 2025, 4950.95, 2551.0, "13º Salário"),
                  _folha(10, 2025, 9901.91, 7501.96)],
}


class MemoryFalso(memory.Memory):
    """Responde como o portal: o site da Câmara aponta o código; a lista de 2024 não existe (500 da API)."""

    def __init__(self, site_html='<a href="https://ilai.memory.com.br/#/entidades/login/9BQNHE/2/">Portal</a>',
                 lista=()):
        super().__init__(http=None)
        self.site_html, self.pedidos, self.lista = site_html, [], list(lista)

    def todas(self):
        self.pedidos.append(("todas", None))
        return self.lista

    def pagina(self, url):
        self.pedidos.append(("pagina", url))
        return self.site_html

    def entidades(self, codigo, entidade):
        self.pedidos.append(("entidades", codigo))
        return {"9BQNHE": [CM], "9BQNHD": [CM, PM]}.get(codigo, [])

    def odata(self, consulta, cookies, filtros=None):
        ano = cookies["exercicio"]
        self.pedidos.append((consulta, ano, (filtros or {}).get("funcao"), cookies.get("codigo_matricula")))
        assert cookies["codigo_auxiliar"] == "9BQNHE" and cookies["codigo_entidade"] == 2
        if ano not in SERVIDORES:
            raise memory.SemLista(consulta)
        if consulta == memory.SERVIDORES:
            termo = filtros["funcao"]
            return [s for s in SERVIDORES[ano] if termo in s["funcao"]]
        return FOLHAS.get((ano, cookies["codigo_matricula"]), [])


class Codigos(unittest.TestCase):
    def test_formas_do_link(self):
        self.assertEqual(memory.codigos("https://ilai.memory.com.br/#/99A5DE/2/share?resource=public/x"),
                         [("99A5DE", 2)])
        self.assertEqual(memory.codigos('x "https:\\/\\/ilai.memory.com.br\\/#\\/entidades\\/login\\/980B7H\\/1\\/" '
                                        "https://ilai.memory.com.br/#/entidades/login/980B7H/1/"), [("980B7H", 1)])
        self.assertEqual(memory.codigos("https://ilai.memory.com.br/#/public/pessoal/servidor"), [])

    def test_tipo_e_mandato(self):
        self.assertEqual(memory.tipo_entidade(PM), "prefeitura")
        self.assertEqual(memory.tipo_entidade(CM), "camara")
        self.assertEqual(memory.mandato_de({"funcao": "PREFEITO MUNICIPAL"}), "prefeito")
        self.assertEqual(memory.mandato_de({"funcao": "AGENTE POLITICO",
                                            "situacao_admissional": "AGENTES POLÍTICOS VICE PREFEITO"}),
                         "vice-prefeito")
        self.assertIsNone(memory.mandato_de({"funcao": "CHEFE DE GABINETE DO PREFEITO",
                                             "situacao_admissional": "AGENTES POLÍTICOS SECRETARIO"}))


@mock.patch.object(memory, "irmaos", lambda o: [])
class Coletar(unittest.TestCase):
    def test_camara_pelo_site(self):
        m = MemoryFalso()
        linhas, resumo = memory.coletar(ORGAO, 3, m, hoje=date(2026, 12, 4))
        self.assertEqual(resumo["consulta"], "9BQNHE/2")
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)   # 02/2026, 01/2026, 12/2025
        self.assertEqual(resumo["cargos"], "AGENTE POLITICO; VEREADOR")
        por = {(x.nome, x.competencia): x for x in linhas}
        self.assertEqual(set(por), {("FULANO DE TAL", "2026-02"), ("FULANO DE TAL", "2026-01"),
                                    ("FULANO DE TAL", "2025-12"), ("BELTRANA", "2026-02")})
        dez = por[("FULANO DE TAL", "2025-12")]
        self.assertEqual((dez.bruto, dez.liquido), (9901.91, 7501.96))   # sem o 13º
        self.assertEqual(dez.mandato, "vereador")
        self.assertEqual(dez.situacao, "ATIVO")
        self.assertEqual(por[("BELTRANA", "2026-02")].mandato, "vereador")
        self.assertTrue(dez.fonte.startswith("https://ilai.memory.com.br/#/9BQNHE/2/share"))
        # o assessor nunca teve a folha aberta; parou em 2025, que já completou os 3 meses
        folhas = {p[3] for p in m.pedidos if p[0] == memory.FOLHA}
        self.assertEqual(folhas, {165, 9})
        self.assertNotIn(2024, {p[1] for p in m.pedidos if p[0] == memory.SERVIDORES})

    def test_doze_meses_vai_ate_o_ano_sem_lista(self):
        linhas, resumo = memory.coletar(ORGAO, 12, MemoryFalso(), hoje=date(2026, 12, 4))
        self.assertEqual(resumo["meses_publicados"], 5)
        self.assertEqual(min(x.competencia for x in linhas), "2025-10")

    def test_codigo_do_irmao_que_devolve_os_dois(self):
        m = MemoryFalso(site_html="<html>sem link</html>")
        pm = ORGAO | {"orgao": "prefeitura"}
        with mock.patch.object(memory, "irmaos", lambda o: [{"link": "https://ilai.memory.com.br/#/9BQNHD/1/share"}]):
            self.assertEqual(m.achar(pm)["codigo_auxiliar"], "9BQNHD")

    def test_codigo_de_outra_cidade_nao_vale(self):
        m = MemoryFalso()
        with self.assertRaises(SemConsulta):
            m.achar(ORGAO | {"ibge": "3100000"})

    def test_sem_codigo(self):
        with self.assertRaisesRegex(SemConsulta, "não achado"):
            memory.coletar(ORGAO, 12, MemoryFalso(site_html="<html></html>"))

    def test_codigo_pela_lista_do_portal(self):
        """Nem o link nem o site trazem o código: vale a lista de órgãos do portal, pelo IBGE e pelo tipo."""
        outra = {"codigo_auxiliar": "9XXXX2", "codigo_entidade": 2, "descricao": "CM X", "codigo_municipio": 3100000}
        m = MemoryFalso(site_html="<html>sem link</html>", lista=[outra, PM, CM])
        with mock.patch.object(memory, "irmaos", lambda o: []):
            self.assertEqual(m.achar(ORGAO)["codigo_auxiliar"], "9BQNHE")
            # Só o código desta cidade e deste tipo foi testado.
            self.assertEqual([p[1] for p in m.pedidos if p[0] == "entidades"], ["9BQNHE"])
        # Câmara cadastrada com o número 1 (Florestal, Funilândia): o tipo vem da descrição ("CM").
        self.assertEqual(memory.tipo_entidade({"descricao": "CM Florestal", "codigo_entidade": 1}), "camara")

    def test_sem_lista_de_servidores(self):
        with self.assertRaisesRegex(SemConsulta, "sem lista"):
            memory.coletar(ORGAO, 12, MemoryFalso(), hoje=date(2030, 1, 1))


if __name__ == "__main__":
    unittest.main()
