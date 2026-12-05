"""Robô do Transparência Ativa sem rede: páginas falsas do MVC Grid do sigp.transparenciaativa.com.br."""

import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import transparenciaativa as ta

CPF = "123.XXX.XXX-45"


def tr(nome, mat, regime, cargo, comp, vant, desc):
    return f"""<tr>
      <td class="acoes-column"><a data-info='{{"DescTpAto": "Nomeação", "DtAdm": "01/01/2025 00:00:00"}}'>+</a></td>
      <td class="text-left"><div itemprop='employeeName'>{nome}        </div></td>
      <td class="text-left"><div itemprop='identificationNumber'>{CPF}</div></td>
      <td class="text-center">{mat}     </td>
      <td>LOTACAO X        </td>
      <td class="text-center"><div itemprop='employmentContractType'>{regime}</div></td>
      <td><div itemprop='employeePosition'>{cargo}         </div></td>
      <td class="text-center">{comp}</td>
      <td class="text-right"><div itemprop='employeeSalary'>R$ {vant}</div></td>
      <td class="text-right">R$ {desc}</td>
    </tr>"""


def pagina(linhas, total):
    return (f'<div class="mvc-grid" data-url="/x"><table><thead><tr><th>Nome</th></tr></thead><tbody>{"".join(linhas)}'
            f'</tbody><tfoot><tr><td>R$ 1,00</td></tr></tfoot></table>'
            f'<div class="mvc-grid-pager" data-show-page-sizes="True" data-total-rows="{total}"></div></div>')


def folha(ano, mes, camara=False):
    comp = f"{mes:02d}{ano}"
    if camara:
        return [
            ("ANA VEREADORA", "1", "ELE", "VEREADOR(A)", comp, "8.500,00", "1.910,14"),
            ("BIA PRESIDENTE", "2", "ELE", "PRESIDENTE", comp, "12.750,00", "3.000,00"),
            ("CARLOS ASSESSOR", "3", "COM", "ASSESSOR DE VEREADOR", comp, "2.000,00", "150,00"),
            ("DORA GERAL", "4", "COM", "SECRETARIO(A) GERAL", comp, "3.000,00", "300,00"),
        ]
    return [
        ("EDU PREFEITO", "10", "ELE", "PREFEITO", comp, "24.000,00", "6.393,92"),
        ("FLAVIA VICE", "11", "ELE", "VICE- PREFEITO", comp, "12.000,00", "3.093,92"),
        ("GIL CHEFE", "12", "COM", "CHEFE DE GABINETE DO PREFEITO", comp, "5.000,00", "500,00"),
        ("HELO CONSELHEIRA", "13", "ELE", "CONSELHEIRO TUTELAR", comp, "1.800,00", "100,00"),
    ]


class SigpFalso(ta.Sigp):
    """Folha de 01/2025 a 11/2026, sem 07/2026; anos até 2024 vazios (estão no portal antigo)."""

    def __init__(self, entidades=(("0", "PREFEITURA"), ("1", "CÂMARA")), meses=None, por_pagina=100):
        super().__init__(pausa=0)
        self.ents = list(entidades)
        self.meses = meses if meses is not None else (
            [(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 12) if m != 7])
        self.por_pagina, self.pedidos = por_pagina, []

    def entidades(self, ibge):
        self.pedidos.append(("entidades", ibge))
        return self.ents

    def pedir(self, url, form=None):
        self.pedidos.append(url)
        u = urllib.parse.urlsplit(url)
        _, _, _, ibge, ent = u.path.split("/")
        if ent not in {c for c, _ in self.ents}:
            return "<html>sem tabela</html>"
        q = dict(urllib.parse.parse_qsl(u.query))
        ano = int(q["ano"])
        linhas = []
        for a, m in self.meses:
            if a == ano:
                linhas += folha(a, m, camara=ent == "1")
        if "Cargo-contains" in q:
            linhas = [x for x in linhas if q["Cargo-contains"] in x[3]]
        if "Regime-equals" in q:
            linhas = [x for x in linhas if x[2] == q["Regime-equals"]]
        rows = min(int(q.get("rows", 10)), self.por_pagina)
        pag = int(q.get("page", 1))
        parte = linhas[(pag - 1) * rows: pag * rows]
        return pagina([tr(*x) for x in parte], len(linhas))


PITIMBU = {"uf": "PB", "municipio": "Pitimbu", "orgao": "prefeitura", "ibge": "2511905",
           "empresa": "outra:transparenciaativa.com.br",
           "link": "https://sigp.transparenciaativa.com.br/Servidores/Servidores/2511905/0"}
ALAGOA_NOVA = {"uf": "PB", "municipio": "Alagoa Nova", "orgao": "camara", "ibge": "2500403",
               "empresa": "outra:transparenciaativa.com.br",
               "link": "https://transparenciaativa.com.br/ServidoresComSalario.aspx?Entidade=5&Ano=2026"}
HOJE = date(2026, 12, 5)


class LerHtml(unittest.TestCase):
    def test_linha_sem_cpf(self):
        ln = ta.ler_linhas(pagina([tr("ANA", "1", "ELE", "VEREADOR(A)", "112026", "17.000,00", "3.873,14")], 1))
        self.assertEqual(ln, [{"nome": "ANA", "matricula": "1", "lotacao": "LOTACAO X", "regime": "ELE",
                               "cargo": "VEREADOR(A)", "comp": "112026", "vantagens": 17000.0,
                               "descontos": 3873.14}])
        self.assertNotIn(CPF, repr(ln))

    def test_total(self):
        self.assertEqual(ta.total(pagina([], 362)), 362)
        self.assertIsNone(ta.total("<html>nada</html>"))

    def test_competencia(self):
        self.assertEqual(ta.competencia("112026", 2026), (2026, 11))
        self.assertIsNone(ta.competencia("132025", 2025))   # 13º
        self.assertIsNone(ta.competencia("202301", 2023))   # formato do portal antigo
        self.assertIsNone(ta.competencia("", 2026))

    def test_url(self):
        self.assertEqual(ta.url_tabela("2500403", "1", 2026, {"Cargo-contains": "VEREAD"}, 2),
                         "https://sigp.transparenciaativa.com.br/Servidores/Servidores/2500403/1"
                         "?ano=2026&Cargo-contains=VEREAD&rows=100&page=2")


class Coletar(unittest.TestCase):
    def test_prefeitura(self):
        s = SigpFalso()
        linhas, resumo = ta.coletar(PITIMBU, 12, s=s, hoje=HOJE)
        comps = sorted({x.competencia for x in linhas})
        self.assertEqual(len(comps), 12)
        self.assertEqual(comps[0], "2025-11")
        self.assertEqual(comps[-1], "2026-11")
        self.assertNotIn("2026-07", comps)
        self.assertEqual({x.mandato for x in linhas}, {"prefeito", "vice-prefeito"})
        self.assertEqual(len(linhas), 24)   # nem chefe de gabinete do prefeito nem conselheira tutelar (ELE)
        p = next(x for x in linhas if x.competencia == "2026-11" and x.mandato == "prefeito")
        self.assertEqual((p.nome, p.cargo, p.bruto, p.liquido, p.situacao), ("EDU PREFEITO", "PREFEITO", 24000.0,
                                                                            17606.08, "ELE"))
        self.assertEqual((p.ibge, p.empresa), (2511905, "transparenciaativa"))
        self.assertIn("/Servidores/Servidores/2511905/0?ano=2026", p.fonte)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE- PREFEITO")
        self.assertNotIn(CPF, repr(linhas))
        # 2024 nem é pedido: os 12 meses saem de 2026 e 2025
        self.assertFalse(any("ano=2024" in p for p in s.pedidos if isinstance(p, str)))

    def test_camara_mesa_eletiva(self):
        linhas, resumo = ta.coletar(ALAGOA_NOVA, 3, s=SigpFalso(), hoje=HOJE)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-09", "2026-10", "2026-11"])
        self.assertEqual({x.nome for x in linhas}, {"ANA VEREADORA", "BIA PRESIDENTE"})
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertEqual(len(linhas), 6)   # sem repetir quem aparece em duas buscas (VEREAD e ELE)
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR(A)")

    def test_paginas(self):
        s = SigpFalso(por_pagina=5)
        linhas, _ = ta.coletar(PITIMBU, 12, s=s, hoje=HOJE)
        self.assertEqual(len(linhas), 24)
        self.assertTrue(any("page=3" in p for p in s.pedidos if isinstance(p, str)))

    def test_orgao_fora_do_portal(self):
        with self.assertRaises(SemConsulta) as c:
            ta.coletar(PITIMBU, 12, s=SigpFalso(entidades=[("1", "CÂMARA MUNICIPAL DE CUITÉ")]), hoje=HOJE)
        self.assertIn("CÂMARA MUNICIPAL DE CUITÉ", str(c.exception))

    def test_sem_folha_recente(self):
        with self.assertRaises(SemConsulta) as c:
            ta.coletar(ALAGOA_NOVA, 12, s=SigpFalso(meses=[]), hoje=HOJE)
        self.assertIn("portal antigo", str(c.exception))

    def test_folha_curta(self):
        linhas, resumo = ta.coletar(PITIMBU, 12, s=SigpFalso(meses=[(2025, 10)]), hoje=HOJE)
        self.assertEqual((resumo["meses_publicados"], resumo["ultimo_mes"], len(linhas)), (1, "2025-10", 2))

    def test_sem_ibge(self):
        with self.assertRaises(SemConsulta):
            ta.coletar(PITIMBU | {"ibge": ""}, 12, s=SigpFalso(), hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
