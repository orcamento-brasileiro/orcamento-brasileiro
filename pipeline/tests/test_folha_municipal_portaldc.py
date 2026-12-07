"""Robô da DC Soluções (portaldcsolucoes.com.br) sem rede: páginas falsas das duas versões do portal."""

import unittest
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import portaldc

BASE_PM = "https://portaldcsolucoes.com.br/folhapmcr/"
BASE_CM = "https://portaldcsolucoes.com.br/folhacmserrinha/"


def celula(campo, valor):
    return (f'<td data-record-id="1" class=" r-ori-vert" data-field="{campo}" data-pageid="1">'
            f'<span data-itemtype="grid_field" data-field="{campo}" data-fieldname="{campo}">'
            f'<span id="edit1_{campo}" >{valor}</span></span></td>')


def tr(i, ano, mes, nome, cargo, vantagens, descontos, tipo="Normal"):
    cargo = cargo.replace("PREFEIT", '<span class="r-search-highlight">PREFEIT</span>', 1)
    return (f'<tr id="gridRow{i}" class=" r-gridrow ">'
            + celula("Ano", ano) + celula("MES", mes) + celula("MATRICULA", "12") + celula("CPF", "***.123.45***")
            + celula("Nome", nome) + celula("Cargo", cargo) + celula("Tipo_cargo", "ELETIVO")
            + celula("Vantagens", vantagens) + celula("Descontos", descontos) + celula("TIPO", tipo) + "</tr>")


def pagina_antiga(linhas, total, inicio=1):
    return ('<html><title>Consulta Folhas</title><span data-fieldname="Cargo"></span>'
            f'<span>Exibindo {inicio} - {inicio + len(linhas) - 1} de {total}</span><table>'
            + "".join(linhas) + "</table></html>")


def meses_antigos(n_meses, ano=2026, mes=10):
    """Prefeito e vice, mês a mês do mais novo para trás; junho com 13º ('Décimo')."""
    out = []
    for k in range(n_meses):
        i = ano * 12 + mes - 1 - k
        a, m = i // 12, i % 12 + 1
        out.append(tr(len(out), a, f"{m:02d}", "LAURO PREFEITO", "PREFEITO", "27.500,00", "7.213,70"))
        out.append(tr(len(out), a, f"{m:02d}", "PAULA VICE", "VICE-PREFEITO", "13.750,00", "3.588,87"))
        out.append(tr(len(out), a, f"{m:02d}", "JOSE CHEFE", "CHEFE DE GABINETE DO PREFEITO", "5.000,00", "500,00"))
        if m == 6:
            out.append(tr(len(out), a, f"{m:02d}", "LAURO PREFEITO", "PREFEITO", "27.500,00", "0,00", "Décimo"))
    return out


PAGINA_NOVA = """<html><title>Portal da Transparencia - Folha de Pagamento</title>
<form id="busca"><select id="cargo" name="cargo">
<option value="">Todos os cargos</option>
<option value="79">
    AUXILIAR DE SERVIÇOS GERAIS   </option>
<option value="181">
    VEREADOR   </option>
<option value="182">VEREADOR PRESIDENTE</option>
<option value="150">CHEFE DE GABINETE</option>
</select><select id="mes" name="mes"><option value="202607">07/2026</option></select></form></html>"""

CABECALHO = ('﻿Competência;Servidor;Matrícula;CPF;Admissão;"Carga horária";Vínculo;Cargo;Lotação;Tipo;'
             'Proventos;Descontos;Líquido\n')


def csv_cargo(cargo, nomes, meses):
    linhas = []
    for comp in meses:
        for nome in nomes:
            linhas.append(f"{comp};{nome};142022;085.***.***-65;01/01/2025;\"Não informado\";ELETIVO;{cargo};"
                          f"Legislativo;Mensal;\"R$ 6.300,00\";\"R$ 1.127,36\";\"R$ 5.172,64\"\n")
        if comp.startswith("12/"):
            linhas.append(f"{comp};{nomes[0]};1;085.***.***-65;01/01/2025;x;ELETIVO;{cargo};Legislativo;"
                          f"13º salário;\"R$ 6.300,00\";\"R$ 0,00\";\"R$ 6.300,00\"\n")
    return CABECALHO + "".join(linhas)


class PortalFalso(portaldc.Portal):
    def __init__(self, paginas):
        super().__init__(http=object())
        self.paginas, self.pedidos = paginas, []

    def pagina(self, url, aceitar=None):
        self.pedidos.append(url)
        for chave, resposta in self.paginas.items():
            if chave(url):
                return resposta
        return 404, "Not Found"


CATOLE = {"uf": "PB", "municipio": "Catolé do Rocha", "orgao": "prefeitura", "ibge": "2504306",
          "empresa": "outra:portaldcsolucoes.com.br",
          "link": "https://portaldcsolucoes.com.br/folhapmcr/consulta_folhas_list.php?goto=10"}
SERRINHA = {"uf": "RN", "municipio": "Serrinha dos Pintos", "orgao": "camara", "ibge": "2413557",
            "empresa": "outra:portaldcsolucoes.com.br",
            "link": "https://portaldcsolucoes.com.br/folhacmserrinha/consulta_folhas_list.php?orderby=dAno%3BdMES"}


def portal_antigo(linhas, por_pagina=None):
    """A busca devolve as linhas em páginas de `por_pagina` (goto=1, 2...); a página sem busca, as 15 primeiras."""
    por_pagina = por_pagina or len(linhas)
    paginas = {}
    total = len(linhas)
    for n in range(1, total // por_pagina + 2):
        pedaco = linhas[(n - 1) * por_pagina:n * por_pagina]
        paginas[lambda u, n=n: "q=" in u and u.endswith(f"goto={n}")] = (
            200, pagina_antiga(pedaco, total, (n - 1) * por_pagina + 1))
    paginas[lambda u: u.endswith("consulta_folhas_list.php")] = (200, pagina_antiga(linhas[:15], total))
    return PortalFalso(paginas)


class TestPortalDC(unittest.TestCase):
    def test_versao_antiga(self):
        p = portal_antigo(meses_antigos(14))
        linhas, resumo = portaldc.coletar(CATOLE, 12, p)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE-PREFEITO")
        self.assertIn("(antiga)", resumo["consulta"])
        self.assertEqual(len(linhas), 24)   # 13º e chefe de gabinete ficam de fora
        self.assertEqual(min(x.competencia for x in linhas), "2025-11")
        lauro = next(x for x in linhas if x.nome == "LAURO PREFEITO" and x.competencia == "2026-06")
        self.assertEqual((lauro.mandato, lauro.cargo, lauro.bruto, lauro.liquido, lauro.situacao),
                         ("prefeito", "PREFEITO", 27500.0, 20286.3, "ELETIVO"))
        self.assertEqual((lauro.ibge, lauro.empresa), (2504306, "portaldc"))
        self.assertEqual(lauro.fonte, "https://portaldcsolucoes.com.br/folhapmcr/consulta_folhas_list.php")
        self.assertNotIn("cpf", {k.lower() for k in vars(lauro)})
        busca = [u for u in p.pedidos if "q=" in u][0]
        self.assertIn("(Cargo~contains~PREFEIT)(Cargo~contains~VEREAD)", busca)
        self.assertIn("criteria=or", busca)
        self.assertIn("orderby=dAno%3BdMES", busca)

    def test_versao_antiga_para_de_paginar(self):
        p = portal_antigo(meses_antigos(40), por_pagina=20)
        with mock.patch.object(portaldc, "POR_PAGINA", 20):
            linhas, resumo = portaldc.coletar(CATOLE, 3, p)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-08", "2026-09", "2026-10"])
        self.assertEqual(len([u for u in p.pedidos if "q=" in u]), 1)   # 20 linhas já passam de 3 meses

    def test_versao_antiga_varias_paginas(self):
        p = portal_antigo(meses_antigos(12), por_pagina=10)
        with mock.patch.object(portaldc, "POR_PAGINA", 10):
            linhas, resumo = portaldc.coletar(CATOLE, 12, p)
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(len([u for u in p.pedidos if "q=" in u]), 4)   # 37 linhas em páginas de 10

    def test_versao_nova(self):
        meses = ["07/2026", "06/2026", "12/2025"]
        p = PortalFalso({
            lambda u: "cargo=181" in u: (200, csv_cargo("VEREADOR", ["ANA VEREADORA", "BETO VEREADOR"], meses)),
            lambda u: "cargo=182" in u: (200, csv_cargo("VEREADOR PRESIDENTE", ["CIDA PRESIDENTE"], meses)),
            lambda u: u.endswith("consulta_folhas_list.php"): (200, PAGINA_NOVA),
        })
        linhas, resumo = portaldc.coletar(SERRINHA, 2, p)
        self.assertIn("(nova)", resumo["consulta"])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 2))
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR PRESIDENTE")
        self.assertEqual(len(linhas), 6)
        ana = next(x for x in linhas if x.nome == "ANA VEREADORA" and x.competencia == "2026-07")
        self.assertEqual((ana.mandato, ana.bruto, ana.liquido, ana.situacao), ("vereador", 6300.0, 5172.64, "ELETIVO"))
        exports = [u for u in p.pedidos if "export=csv" in u]
        self.assertEqual(len(exports), 2)   # só os cargos de mandato
        self.assertNotIn("cargo=150", " ".join(exports))

    def test_csv_sem_dados_pessoais(self):
        r = portaldc.linhas_csv(csv_cargo("VEREADOR", ["ANA"], ["12/2025"]))
        self.assertEqual(len(r), 2)
        self.assertEqual(set(r[0]), {"competencia", "nome", "cargo", "vinculo", "tipo", "bruto", "liquido"})
        self.assertEqual(r[1]["tipo"], "13º salário")

    def test_consulta_404(self):
        o = SERRINHA | {"link": "https://portaldcsolucoes.com.br/folhacmboasaude/consulta_folhas_list.php"}
        with self.assertRaisesRegex(SemConsulta, "404"):
            portaldc.coletar(o, 12, PortalFalso({}))

    def test_pagina_sem_tabela(self):
        p = PortalFalso({lambda u: True: (200, "<html><title>Menu</title></html>")})
        with self.assertRaisesRegex(SemConsulta, "tabela"):
            portaldc.coletar(CATOLE, 12, p)

    def test_pasta(self):
        self.assertEqual(portaldc.pasta("https://portaldcsolucoes.com.br/folhacmsjbc/"), "folhacmsjbc")
        self.assertEqual(portaldc.pasta(CATOLE["link"]), "folhapmcr")
        with self.assertRaises(SemConsulta):
            portaldc.pasta("https://portaldcsolucoes.com.br/")

    def test_texto_com_destaque_da_busca(self):
        self.assertEqual(portaldc._texto('<span id="x"><span class="r-search-highlight">PREFEIT</span>A '
                                         'MUNICIPAL</span>'), "PREFEITA MUNICIPAL")
        self.assertEqual(portaldc._num("R$ 6.300,00"), 6300.0)
        self.assertIsNone(portaldc._num(""))


if __name__ == "__main__":
    unittest.main()
