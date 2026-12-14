import unittest

from orcamento_pipeline.folha_municipal import ipm_cadastro

ORGAO = {"ibge": "4202404", "uf": "SC", "municipio": "Blumenau", "orgao": "camara", "empresa": "ipm",
         "link": "https://camarablumenau.atende.net/transparencia/item/tabela-de-referencias-de-remuneracoes"}
FONTE = "https://camarablumenau.atende.net/api/transparencia-pessoal-funcionarios"


def eleito(nome, salario, cargo="VEREADOR", mandato="vereador", dia="2026-12-14"):
    return {"uf": "SC", "ibge": "4202404", "municipio": "Blumenau", "orgao": "camara", "entidade": "CÂMARA",
            "mandato": mandato, "nome": nome, "cargo": cargo, "salario_base": salario, "fonte": FONTE,
            "consultado_em": dia}


class TestIpmCadastro(unittest.TestCase):
    def test_uma_linha_por_eleito_no_mes_anterior_a_consulta(self):
        linhas = ipm_cadastro.linhas_do_orgao(ORGAO, [eleito("ANA", "20588.73"), eleito("BRUNO", "20588.73")])
        self.assertEqual([x.nome for x in linhas], ["ANA", "BRUNO"])
        x = linhas[0]
        self.assertEqual((x.competencia, x.bruto, x.liquido, x.empresa), ("2026-11", 20588.73, None, "ipm-cadastro"))
        self.assertEqual(x.situacao, "salário-base no cadastro de pessoal em 2026-12-14")
        self.assertEqual(x.coletado_em, "2026-12-14")

    def test_dois_vinculos_fica_o_maior(self):
        linhas = ipm_cadastro.linhas_do_orgao(ORGAO, [eleito("ANA", "1200.00"), eleito("Ána", "20588.73")])
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0].bruto, 20588.73)

    def test_janeiro_vira_dezembro_do_ano_anterior(self):
        linhas = ipm_cadastro.linhas_do_orgao(ORGAO, [eleito("ANA", "20588.73", dia="2027-01-05")])
        self.assertEqual(linhas[0].competencia, "2026-12")

    def test_interino_e_zero_ficam_de_fora(self):
        linhas = ipm_cadastro.linhas_do_orgao(ORGAO, [
            eleito("ANA", "2631.34", cargo="PREFEITO  EM EXERCICIO", mandato="prefeito"),
            eleito("BRUNO", "0.00"), eleito("CARLA", "20588.73")])
        self.assertEqual([x.nome for x in linhas], ["CARLA"])


if __name__ == "__main__":
    unittest.main()
