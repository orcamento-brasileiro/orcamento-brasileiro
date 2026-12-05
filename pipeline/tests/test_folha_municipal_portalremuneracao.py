"""Robô do portal de remuneração da ADTR (portalremuneracao.com.br) sem rede: página e JSON falsos."""

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portalremuneracao as pr

RAIZ = "https://cmsaoluis.portalremuneracao.com.br"

PAGINA = f"""
<form action="{RAIZ}/22/04/2022" method="get" class="form-inline">
<select class="form-control form-select" name="referencia" id="referencia" aria-describedby="btn-filtrar">
  <option value="12/25" >12/25</option>
  <option value="11/2026" selected >11/2026</option>
  <option value="10/2026" >10/2026</option>
  <option value="02 2026" >02 2026</option>
  <option value="12/2025" >12/2025</option>
  <option value="09/2024" >09/2024</option>
</select></form>
<script>ajax: {{ 'url': '{RAIZ}/data', 'data': {{ 'referencia': '11/2026', 'nome': '' }} }},</script>
"""


def pessoa(ref, nome, cargo, valor, liquido, vinculo="ELETIVO", tipo="Folha Mensal"):
    return {"id": 1, "nome": nome, "referencia": ref, "cpf": "123.456.789-00", "matricula": "77", "admissao": "01/01/2025",
            "lotacao": "VEREADORES", "cargo_funcao": cargo, "vinculo": vinculo, "tipo_folha": tipo, "valor": valor,
            "desconto": "1,00", "liquido": liquido}


FOLHAS = {
    "11/2026": [pessoa("11/2026", "ANA  VEREADORA", "VEREADOR", "15.031,76", "11.090,41"),
                pessoa("11/2026", "ANA  VEREADORA", "VEREADOR", "7.515,88", "7.000,00", tipo="13º Salário"),
                pessoa("11/2026", "BETO ASSESSOR", "ASSESSOR DE VEREADOR", "3.000,00", "2.500,00", "COMISSIONADO"),
                pessoa("11/2026", "CARLOS PRES", "PRESIDENTE DA CAMARA", "30.063,52", "21.988,43")],
    "10/2026": [],
    "02 2026": [pessoa("02 2026", "ANA VEREADORA", "VEREADOR", "15.031,76", "11.090,41")],
    "12/25": [pessoa("12/25", "ANA VEREADORA", "VEREADOR", "15.031,76", "11.090,41")],
    "12/2025": [pessoa("12/2025", "ANA VEREADORA", "VEREADOR", "15.031,76", "11.090,41")],   # repetido
    "09/2024": [pessoa("09/2024", "VELHO VEREADOR", "VEREADOR", "9.000,00", "8.000,00")],
}


class PortalFalso(pr.Portal):
    def __init__(self, pagina=PAGINA, folhas=None):
        super().__init__(http=object())
        self.html, self.folhas, self.pedidos = pagina, folhas if folhas is not None else FOLHAS, []

    def pagina(self, url):
        self.pedidos.append(url)
        return self.html

    def dados(self, url, referencia, inicio, quantos):
        self.pedidos.append((url, referencia, inicio))
        tudo = self.folhas.get(referencia, [])
        quantos = 2   # força a paginação
        return {"draw": 1, "recordsTotal": len(tudo), "recordsFiltered": len(tudo),
                "data": tudo[inicio:inicio + quantos]}


CAMARA = {"uf": "MA", "municipio": "São Luís", "orgao": "camara", "ibge": "2111300",
          "empresa": "outra:portalremuneracao.com.br", "link": RAIZ + "/"}


class TestPortalRemuneracao(unittest.TestCase):
    def test_coleta_vereadores_dos_ultimos_meses(self):
        p = PortalFalso()
        linhas, resumo = pr.coletar(CAMARA, 12, p)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)   # 11/2026, 02/2026 e 12/2025; 10/2026 vazio; 2024 fora
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR")
        self.assertIn("1 linhas de outras folhas", resumo["consulta"])
        self.assertTrue(resumo["consulta"].startswith(RAIZ + "/data"))
        self.assertEqual(sorted((x.competencia, x.nome) for x in linhas),
                         [("2025-12", "ANA VEREADORA"), ("2026-02", "ANA VEREADORA"),
                          ("2026-11", "ANA VEREADORA"), ("2026-11", "CARLOS PRES")])
        ana = next(x for x in linhas if x.competencia == "2026-11" and x.nome == "ANA VEREADORA")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.mandato), (15031.76, 11090.41, "ELETIVO", "vereador"))
        self.assertEqual((ana.ibge, ana.empresa), (2111300, "outra:portalremuneracao.com.br"))
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(ana.fonte).query, keep_blank_values=True)
        self.assertEqual(q["referencia"], ["11/2026"])
        self.assertTrue(ana.fonte.startswith(RAIZ + "/22/04/2022?"))
        self.assertNotIn("cpf", vars(ana))
        # cada mês pedido com o valor exato da lista; o de 2024 não é pedido
        refs = {r for _, r, _ in [x for x in p.pedidos if isinstance(x, tuple)]}
        self.assertEqual(refs, {"11/2026", "10/2026", "02 2026", "12/25", "12/2025"})

    def test_janela_curta(self):
        linhas, resumo = pr.coletar(CAMARA, 2, PortalFalso())
        self.assertEqual({x.competencia for x in linhas}, {"2026-11"})
        self.assertEqual(resumo["meses_publicados"], 1)

    def test_paginacao_e_campos_descartados(self):
        p = PortalFalso()
        folha = p.folha(RAIZ + "/data", "11/2026")
        self.assertEqual(len(folha), 4)
        self.assertEqual(set(folha[0]), {"nome", "cargo_funcao", "vinculo", "tipo_folha", "valor", "liquido"})

    def test_link_com_caminho(self):
        self.assertEqual(pr.base("https://fortalezadosnogueiras.portalremuneracao.com.br/22/04/2022?nome=&r=1"),
                         "https://fortalezadosnogueiras.portalremuneracao.com.br")
        self.assertEqual(pr.base("pmportofranco.servidores.portaldatransparenciama.com.br/"),
                         "https://pmportofranco.servidores.portaldatransparenciama.com.br")

    def test_mes_da_referencia(self):
        self.assertEqual(pr.mes_da_referencia("10/2026"), (2026, 10))
        self.assertEqual(pr.mes_da_referencia("02 2026"), (2026, 2))
        self.assertEqual(pr.mes_da_referencia("12/25"), (2025, 12))
        self.assertEqual(pr.mes_da_referencia("dez/24"), (2024, 12))
        self.assertEqual(pr.mes_da_referencia("JUN/2024"), (2024, 6))
        self.assertIsNone(pr.mes_da_referencia("xyz/24"))
        self.assertIsNone(pr.mes_da_referencia("13/2026"))
        self.assertIsNone(pr.mes_da_referencia("Selecione"))

    def test_sem_lista_de_meses(self):
        with self.assertRaisesRegex(SemConsulta, "lista de meses"):
            pr.coletar(CAMARA, 12, PortalFalso(pagina="<html>Em manutenção</html>"))

    def test_lista_sem_mes_reconhecivel(self):
        pagina = '<select name="referencia"><option value="">Selecione</option></select>'
        with self.assertRaisesRegex(SemConsulta, "nenhum mês"):
            pr.coletar(CAMARA, 12, PortalFalso(pagina=pagina))

    def test_portal_sem_folha_nos_meses(self):
        linhas, resumo = pr.coletar(CAMARA, 12, PortalFalso(folhas={}))
        self.assertEqual((linhas, resumo["meses_publicados"], resumo["ultimo_mes"]), ([], 0, ""))


if __name__ == "__main__":
    unittest.main()
