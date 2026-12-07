"""Robô do Minas Transparente sem rede: respostas falsas da API do portal."""

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import Http, SemConsulta
from orcamento_pipeline.folha_municipal.robos import minastransparente as mt

HOJE = date.today()


def _mes(atras: int) -> str:
    a, m = divmod(HOJE.year * 12 + HOJE.month - 1 - atras, 12)
    return f"{a}-{m + 1:02d}"


def _item(nome, cargo, comp, bruto, liquido, **extra):
    return {"id": nome + comp, "municipioId": extra.pop("mid", "camara-x"), "nome": nome, "cargo": cargo,
            "competencia": comp, "remuneracaoBruta": bruto, "remuneracaoLiquida": liquido,
            "cpfMasked": "123.***.***-45", "matricula": "1", "tipo": extra.pop("tipo", "efetivo")} | extra


class Falso(Http):
    def __init__(self, orgaos: dict, itens: dict):
        super().__init__(pausa=0)
        self.orgaos, self.itens, self.pedidos = orgaos, itens, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        mid = q.get("municipioId", "")
        if u.path == "/api/municipio-atual":
            return 200, json.dumps(self.orgaos.get(mid, {"id": "demonstracao"})).encode()
        if u.path == "/api/servidores":
            todos = self.itens.get(mid, [])
            cont = {}
            for i in todos:
                cont[i["competencia"]] = cont.get(i["competencia"], 0) + 1
            atual = max(cont) if cont else ""
            comp = q.get("competencia") or atual
            it = [i for i in todos if i["competencia"] == comp]
            return 200, json.dumps({"items": it, "competenciaAtual": comp,
                                    "competencias": [{"competencia": c, "total": n} for c, n in cont.items()]
                                    + [{"competencia": "1989-01", "total": 0}]}).encode()
        return 404, b""


def _orgao(link="https://minastransparente.com.br/portal/servidores",
           site="https://minastransparente.com.br/portal?municipioId=camara-x", ibge="3100000", orgao="camara"):
    return {"uf": "MG", "municipio": "Teste", "orgao": orgao, "ibge": ibge, "link": link, "site": site,
            "empresa": mt.EMPRESAS[0]}


class TestMinasTransparente(unittest.TestCase):
    def test_id_do_orgao(self):
        self.assertEqual(mt.id_do_orgao(_orgao()), "camara-x")
        self.assertEqual(mt.id_do_orgao(_orgao(link="https://minastransparente.com.br/portal?municipioId=cam-y",
                                               site="")), "cam-y")
        self.assertEqual(mt.id_do_orgao(_orgao(site="https://camaraitaobim.mg.gov.br", ibge="3133303")),
                         "camara-itaobim")
        self.assertEqual(mt.id_do_orgao(_orgao(site="https://camara-z.minastransparente.com.br")), "camara-z")
        with self.assertRaises(SemConsulta):
            mt.id_do_orgao(_orgao(site="https://outro.mg.gov.br"))

    def test_mandato_do_item(self):
        self.assertEqual(mt.mandato_do_item({"cargo": "VEREADOR - PRESIDENTE"}, "camara"), "vereador")
        self.assertEqual(mt.mandato_do_item({"cargo": "VICE PRESID. DA CAMARA"}, "camara"), "vereador")
        self.assertEqual(mt.mandato_do_item({"cargo": "SECRETARIO", "tipo": "agente_politico"}, "camara"), "vereador")
        self.assertIsNone(mt.mandato_do_item({"cargo": "SECRETARIO", "tipo": "agente_politico"}, "prefeitura"))
        self.assertIsNone(mt.mandato_do_item({"cargo": "ASSESSOR DA PRESIDENCIA"}, "camara"))
        self.assertEqual(mt.mandato_do_item({"cargo": "PREFEITO MUNICIPAL"}, "prefeitura"), "prefeito")

    def test_demonstracao_nao_conta(self):
        f = Falso({}, {"camara-x": [_item("A", "VEREADOR", _mes(1), 100, 90)]})
        with self.assertRaises(SemConsulta) as e:
            mt.coletar(_orgao(), 12, mt.Portal(f))
        self.assertIn("demonstração", str(e.exception))

    def test_coleta_meses_e_valores(self):
        itens = [_item("JOAO  DA SILVA", "VEREADOR", _mes(m), 8000, 6000, tipo="agente_politico") for m in range(1, 15)]
        itens += [_item("MARIA", "VEREADOR PRESIDENTE", _mes(1), 9000, 7000),
                  _item("PEDRO", "MOTORISTA", _mes(1), 3000, 2500),
                  _item("FUTURO", "VEREADOR", _mes(-2), 1, 1),
                  _item("OUTRO", "VEREADOR", _mes(1), 5, 5, mid="demonstracao")]
        f = Falso({"camara-x": {"id": "camara-x"}}, {"camara-x": itens})
        linhas, resumo = mt.coletar(_orgao(), 12, mt.Portal(f))
        self.assertEqual(len(linhas), 13)
        self.assertEqual({ln.nome for ln in linhas}, {"JOAO DA SILVA", "MARIA"})
        self.assertEqual(resumo["ultimo_mes"], _mes(1))
        self.assertEqual(resumo["meses_publicados"], 14)
        self.assertEqual(min(ln.competencia for ln in linhas), _mes(12))
        m = next(ln for ln in linhas if ln.nome == "MARIA")
        self.assertEqual((m.mandato, m.bruto, m.liquido, m.empresa), ("vereador", 9000.0, 7000.0, "minastransparente"))
        self.assertEqual(m.fonte, "https://minastransparente.com.br/portal/servidores?municipioId=camara-x")
        # um pedido do órgão, um da lista de meses (que já traz o mês mais novo publicado, aqui o do "FUTURO") e um
        # por mês até juntar 12
        self.assertEqual(len(f.pedidos), 2 + 12)
        self.assertNotIn("competencia", f.pedidos[1])
        self.assertTrue(all("competencia=" in u for u in f.pedidos[2:]))
        for ln in linhas:
            self.assertNotIn("cpf", " ".join(map(str, vars(ln).values())).lower())

    def test_digitaliza_so_folha_mensal(self):
        itens = [_item("A", "VEREADOR", _mes(1), 8000, 6000, source="portal-digitaliza", funcao="Mensal."),
                 _item("A", "VEREADOR", _mes(1), 8000, 6500, source="portal-digitaliza", funcao="Décimo Terceiro.")]
        f = Falso({"camara-x": {"id": "camara-x"}}, {"camara-x": itens})
        linhas, _ = mt.coletar(_orgao(), 12, mt.Portal(f))
        self.assertEqual([(ln.bruto, ln.liquido) for ln in linhas], [(8000.0, 6000.0)])

    def test_so_decimo_terceiro_e_sem_consulta(self):
        itens = [_item("A", "VEREADOR", _mes(1), 8000, 6000, source="portal-digitaliza", funcao="Décimo Terceiro.")]
        f = Falso({"camara-x": {"id": "camara-x"}}, {"camara-x": itens})
        with self.assertRaises(SemConsulta) as e:
            mt.coletar(_orgao(), 12, mt.Portal(f))
        self.assertIn("Décimo Terceiro", str(e.exception))

    def test_ltp_sem_liquido_e_bruto_zero(self):
        itens = [_item("A", "VEREADOR", _mes(1), 0, 761.58, source="portal-ltp"),
                 _item("A", "VEREADOR", _mes(2), 6800, 1523.16, source="portal-ltp"),
                 _item("B", "VEREADOR", _mes(1), 0, 500)]
        f = Falso({"camara-x": {"id": "camara-x"}}, {"camara-x": itens})
        linhas, _ = mt.coletar(_orgao(), 12, mt.Portal(f))
        v = {(ln.nome, ln.competencia): (ln.bruto, ln.liquido) for ln in linhas}
        self.assertEqual(v[("A", _mes(1))], (None, None))
        self.assertEqual(v[("A", _mes(2))], (6800.0, None))
        self.assertEqual(v[("B", _mes(1))], (None, None))

    def test_sem_itens(self):
        f = Falso({"camara-x": {"id": "camara-x"}}, {})
        with self.assertRaises(SemConsulta):
            mt.coletar(_orgao(), 12, mt.Portal(f))


if __name__ == "__main__":
    unittest.main()
