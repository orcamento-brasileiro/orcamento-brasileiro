"""Robô da Fênix sem rede: respostas falsas da API do portal."""

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fenix


def servidor(cliente, nome, cargo, bruto, liquido, proc="Folha Mensal - Desconto INSS", vinculo="Eletivo"):
    # Como a API devolve: com CPF, conta e nascimento, que o robô não pode guardar.
    return {"no_cliente": cliente, "no_servidor": nome, "no_cargo": cargo + "  ", "no_vinculo": vinculo,
            "tp_proc": proc, "tot_vencimento": bruto, "vl_liquido": liquido, "nr_cpf": "123.456.789-00",
            "nr_conta": "12345-6", "nr_agencia": "0001", "dt_nascimento": "1970-01-01", "nr_pis_pasep": "1"}


PREF, CAM = "PREFEITURA MUNICIPAL DE CIDADE TESTE ", "CÂMARA MUNICIPAL DE CIDADE TESTE"
FOLHA = {
    (2026, 10): [
        servidor(PREF, "FULANO", "PREFEITO", "18.000,00", "12.000,00"),
        servidor(PREF, "FULANO", "PREFEITO", "6.000,00", "6.000,00", proc="1/3 Adicional de Férias"),
        servidor(PREF, "BELTRANA", "VICE-PREFEITA", "9.000,00", ""),
        servidor(PREF, "CICLANO", "SECRETARIO DO PREFEITO", "5.000,00", "4.000,00"),
        servidor("FUNDO MUNICIPAL DE SAÚDE", "MEDICO", "MEDICO", "9.000,00", "7.000,00"),
        servidor(CAM, "VEREADOR A", "VEREADOR", "6.689,69", "4.009,56"),
        servidor(CAM, "VEREADOR B", "VEREADOR PRESIDENTE", "10.500,00", "7.961,29"),
        servidor(CAM, "ASSESSOR", "ASSESSOR PARLAMENTAR", "2.000,00", "1.800,00"),
    ],
    (2026, 9): [servidor(PREF, "FULANO", "PREFEITO", "18.000,00", "12.000,00")],
    # agosto: nenhuma folha (Câmara e prefeitura)
    (2026, 7): [
        servidor(PREF, "FULANO", "PREFEITO", "18.000,00", "12.000,00"),
        servidor(CAM, "VEREADOR A", "VEREADOR", "6.689,69", "4.009,56"),
        servidor(CAM, "VEREADOR A", "VEREADOR", "500,00", "500,00", proc="Auxilio saúde"),
        servidor(CAM, "VEREADOR A", "VEREADOR", "3.344,85", "3.344,85", proc="Folha Mensal Complementar"),
    ],
}


class FenixFalsa(fenix.Fenix):
    def __init__(self, orgaos):
        super().__init__(http=object())
        self.lista, self.pedidos = orgaos, []

    def api(self, caminho, **params):
        self.pedidos.append((caminho, params))
        assert caminho != "cliente"  # a chamada que devolve login e senha do órgão
        if caminho == "orgaos-folha":
            return self.lista
        assert params["municipio"] == "999"
        org, cons = urllib.parse.unquote(str(params["orgao"])), params["consolida"]

        def do_pedido(r):
            camara = "CÂMARA" in r["no_cliente"]
            if org != "-1":
                return r["no_cliente"] == org
            return cons == 1 or not camara

        if caminho == "folha-last-publicacao":
            meses = sorted((m for m, rs in FOLHA.items() if any(do_pedido(r) for r in rs)), reverse=True)
            return [{"ano_mes": f"{meses[0][0]}/{meses[0][1]:02d}"}] if meses else []
        if caminho == "folha-pagamento":
            return [r for r in FOLHA.get((params["ano"], int(params["mes"])), []) if do_pedido(r)]
        raise AssertionError(caminho)


ORGAOS_CIDADE = [{"Orgao_municip_nome": PREF, "Orgao_municip_id": "999"},
                 {"Orgao_municip_nome": CAM, "Orgao_municip_id": "999"},
                 {"Orgao_municip_nome": "FUNDO MUNICIPAL DE SAÚDE", "Orgao_municip_id": "999"}]


def orgao(tipo, link="https://www.fenix.com.br/transparencia/FP?cliente=01505"):
    return {"uf": "AP", "municipio": "Cidade Teste", "orgao": tipo, "ibge": "1600000",
            "empresa": "outra:fenix.com.br", "link": link}


class TestFenix(unittest.TestCase):
    def test_prefeitura(self):
        f = FenixFalsa(ORGAOS_CIDADE)
        linhas, resumo = fenix.coletar(orgao("prefeitura"), 3, f)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 3)   # 10, 9 e 7 (agosto sem folha)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITA")
        out = {(x.competencia, x.nome): x for x in linhas}
        self.assertEqual(sorted(out), [("2026-07", "FULANO"), ("2026-09", "FULANO"), ("2026-10", "BELTRANA"),
                                       ("2026-10", "FULANO")])
        p = out[("2026-10", "FULANO")]
        self.assertEqual((p.mandato, p.cargo, p.bruto, p.liquido), ("prefeito", "PREFEITO", 18000.0, 12000.0))
        self.assertEqual(p.fonte, "https://www.fenix.com.br/transparencia/FP?cliente=1505")
        self.assertIsNone(out[("2026-10", "BELTRANA")].liquido)
        self.assertEqual(out[("2026-10", "BELTRANA")].mandato, "vice-prefeito")
        # Nada de CPF, conta ou nascimento na saída.
        texto = repr([vars(x) for x in linhas])
        for proibido in ("123.456.789", "12345-6", "1970-01-01"):
            self.assertNotIn(proibido, texto)
        # A prefeitura pede a cidade sem a Câmara (consolida=0).
        folhas = [p for c, p in f.pedidos if c == "folha-pagamento"]
        self.assertTrue(all(p["orgao"] == "-1" and p["consolida"] == 0 for p in folhas))

    def test_camara_pede_pelo_nome_e_pula_meses_vazios(self):
        f = FenixFalsa(ORGAOS_CIDADE)
        linhas, resumo = fenix.coletar(orgao("camara"), 2, f)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-10", 2))
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR PRESIDENTE")
        got = sorted((x.competencia, x.nome, x.bruto) for x in linhas)
        # Em julho, o auxílio-saúde e a complementar não entram no valor (só a folha mensal).
        self.assertEqual(got, [("2026-07", "VEREADOR A", 6689.69), ("2026-10", "VEREADOR A", 6689.69),
                               ("2026-10", "VEREADOR B", 10500.0)])
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        folhas = [p for c, p in f.pedidos if c == "folha-pagamento"]
        self.assertTrue(all(p["orgao"] == CAM and p["consolida"] == 1 for p in folhas))

    def test_camara_fora_da_base(self):
        f = FenixFalsa([o for o in ORGAOS_CIDADE if "CÂMARA" not in o["Orgao_municip_nome"]])
        with self.assertRaises(SemConsulta):
            fenix.coletar(orgao("camara"), 2, f)

    def test_sem_orgaos(self):
        with self.assertRaises(SemConsulta):
            fenix.coletar(orgao("prefeitura"), 2, FenixFalsa([]))

    def test_link(self):
        self.assertEqual(fenix.ler_link("https://www.fenix.com.br/transparencia/FP?cliente=001367"), 1367)
        with self.assertRaises(SemConsulta):
            fenix.ler_link("https://www.fenix.com.br/transparencia/FP")

    def test_juntar_sem_folha_mensal(self):
        r = fenix.juntar([servidor(PREF, "X", "PREFEITO", "1.000,00", "900,00", proc="Complementar"),
                          servidor(PREF, "X", "PREFEITO", "500,00", "500,00", proc="13º Salário")])
        self.assertEqual([(p["bruto"], p["liquido"]) for p in r], [(1000.0, 900.0)])


if __name__ == "__main__":
    unittest.main()
