"""Testes do robô do Transparência Oficial BA (folha_municipal/robos/transpoficialba.py), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_transpoficialba
"""

from __future__ import annotations

import re
import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import fator, sudoeste
from orcamento_pipeline.folha_municipal.robos import transpoficialba as t

HOJE = date(2026, 12, 5)
VAZIO = "<p>Ainda não há registro publicado para este item</p>"


def pagina(miolo: str) -> str:
    """Uma página do portal: menu, o miolo e o "Mapa do Site" (que repete links de todos os itens)."""
    return ('<html><body><ul><a href="pagina?ref=pessoal">Pessoal</a></ul>'
            f'<div id="conteudo-repetivivos"><div id="acidade"><ul id="ul-cidade-">{miolo}</ul></div></div>'
            '<div class="row" id="mapadosite"><a href="?ref=transparencia&pg=sc"> - Servidores</a>'
            '<a href="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_outra">x</a></div>'
            '</body></html>')


def anos(pg: str, *lista: int) -> str:
    return "".join(f'<a href="pagina?ref=transparencia&pg={pg}&ano={a}"><li>{a}</li></a>' for a in lista)


class HttpFalso:
    """Responde às páginas do portal por caminho; o que não estiver no dicionário é a página vazia."""

    def __init__(self, paginas: dict[str, str]):
        self.paginas, self.pedidos = paginas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        caminho = url.split(".com.br/", 1)[1]
        self.pedidos.append(caminho)
        return 200, self.paginas.get(caminho, pagina(VAZIO)).encode()


def tela(nome: str) -> str:
    return (f'<input type="hidden" name="nm_entidade" value="{nome}"/><select name="regime">'
            '<option value="-1">Todos</option><option value="6">6 - 6 - Agente Político</option></select>')


def tabela(linhas: list[tuple]) -> str:
    cab = ("<table><tr><th>Matrícula</th><th>Nome</th><th>Cargo / Função</th><th>Dt. Deslig.</th><th>Regime</th>"
           "<th>Provento</th><th>Liquido</th></tr>")
    return cab + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in x) + "</tr>" for x in linhas) + "</table>"


PREFEITO = ("1", "FULANO DE TAL", "PREFEITO  /", "", "Agente Político", "18.000,00", "6.042,38")
VICE = ("2", "BELTRANA", "VICE - PREFEITO  /", "", "Agente Político", "9.000,00", "3.973,10")
SECRETARIO = ("3", "CICLANO", "SECRETARIO DE SAUDE  /", "", "Agente Político", "6.500,00", "5.000,00")


class FatorFalso(fator.Fator):
    """O portal da Fator: {código: nome do órgão} e a mesma folha em nov e out/2026."""

    def __init__(self, orgaos: dict[str, str], folha=(PREFEITO, VICE, SECRETARIO)):
        super().__init__(http=None)
        self.orgaos, self.folha_, self.pedidos = orgaos, list(folha), []

    def pagina(self, url):
        self.pedidos.append(url)
        if m := re.search(r"folhapag\.php\?id=(\w+)", url):
            return tela(self.orgaos[m.group(1)]) if m.group(1) in self.orgaos else "<html>OPS</html>"
        m = re.search(r"carregaFolha\.php\?id=(\w+)&mes=(\d+)&ano=(\d+)", url)
        if m and m.group(1) in self.orgaos and (int(m.group(3)), int(m.group(2))) in ((2026, 11), (2026, 10)):
            return tabela(self.folha_)
        return tabela([])


def orgao(municipio: str, sub: str, tipo: str = "prefeitura", link: str = "pagina?ref=transparencia") -> dict:
    return {"uf": "BA", "municipio": municipio, "orgao": tipo, "ibge": "2900000", "empresa": t.EMPRESAS[0],
            "link": f"https://{sub}.transparenciaoficialba.com.br/{link}"}


def portal(paginas: dict[str, str]) -> tuple[t.Portal, HttpFalso]:
    h = HttpFalso(paginas)
    return t.Portal("https://x.transparenciaoficialba.com.br", h), h


class Coleta(unittest.TestCase):
    def test_link_da_fator_no_ano_do_resumo_da_folha(self):
        """São Felipe: o item "Resumo Folha de Pagamento" lista anos, e o link da Fator está na página do ano."""
        p, h = portal({
            "pagina?ref=transparencia&pg=rfpg": pagina("<h1>Folha</h1>" + anos("rfpg", 2025, 2024, 2023)),
            "pagina?ref=transparencia&pg=rfpg&ano=2025": pagina(
                '<a href="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_saofelipe">RESUMO</a>'),
        })
        f = FatorFalso({"pm_saofelipe": "PREFEITURA MUNICIPAL SÃO FELIPE"})
        linhas, resumo = t.coletar(orgao("São Felipe", "pmsaofelipe"), 12, p, f, hoje=HOJE)
        self.assertEqual(resumo["consulta"], "fator:pm_saofelipe")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual({(x.mandato, x.competencia) for x in linhas},
                         {(m, c) for m in ("prefeito", "vice-prefeito") for c in ("2026-11", "2026-10")})
        self.assertTrue(all(x.empresa == "transpoficialba" for x in linhas))
        p1 = next(x for x in linhas if x.mandato == "prefeito" and x.competencia == "2026-11")
        self.assertEqual((p1.nome, p1.bruto, p1.liquido), ("FULANO DE TAL", 18000.0, 6042.38))
        self.assertIn("pagina?ref=transparencia&pg=rfpg&ano=2025", h.pedidos)
        self.assertIn("pagina?ref=transparencia&pg=rfpg&ano=2024", h.pedidos)   # os 2 anos mais recentes
        self.assertNotIn("pagina?ref=transparencia&pg=rfpg&ano=2023", h.pedidos)
        # o link do "Mapa do Site" (pm_outra) não conta: só o miolo das páginas é lido
        self.assertFalse(any("pm_outra" in u for u in f.pedidos))

    def test_fator_rh_do_contracheque(self):
        """Varzedo: o "Contracheque" leva ao Fator RH (pm=pmvarzedo); no portal da Fator o código é pm_varzedo."""
        p, _ = portal({"pagina?ref=transparencia&pg=sc": pagina(
            '<a href="https://www.fatorsistemas.com.br/fatorrh/index.php?pm=pmvarzedo">CONTRACHEQUE</a>')})
        f = FatorFalso({"pm_varzedo": "PREFEITURA MUNICIPAL DE VARZEDO"})
        linhas, resumo = t.coletar(orgao("Varzedo", "pmvarzedo"), 12, p, f, hoje=HOJE)
        self.assertEqual(resumo["consulta"], "fator:pm_varzedo")
        self.assertEqual(len(linhas), 4)

    def test_codigo_do_padrao_quando_o_portal_nao_tem_link(self):
        p, _ = portal({})
        f = FatorFalso({"pm_pedrao": "PREFEITURA MUNICIPAL DE PEDRAO"})
        linhas, resumo = t.coletar(orgao("Pedrão", "pmpedrao", link="pagina?ref=pessoal"), 12, p, f, hoje=HOJE)
        self.assertTrue(resumo["consulta"].startswith("fator:pm_pedrao (código do padrão"))
        self.assertEqual(len(linhas), 4)

    def test_codigo_de_outro_orgao_nao_vale(self):
        """O código do padrão existe, mas é de outra cidade: não usa, e o motivo é o do portal."""
        p, _ = portal({})
        f = FatorFalso({"pm_pedrao": "PREFEITURA MUNICIPAL DE OUTRA CIDADE"})
        with self.assertRaises(SemConsulta) as e:
            t.coletar(orgao("Pedrão", "pmpedrao"), 12, p, f, hoje=HOJE)
        self.assertIn("Ainda não há registro publicado", str(e.exception))

    def test_camara_so_vereadores_pelo_cm(self):
        p, _ = portal({})
        f = FatorFalso({"cm_varzedo": "CÂMARA MUNICIPAL DE VARZEDO", "pm_varzedo": "PREFEITURA MUNICIPAL DE VARZEDO"},
                       folha=[("9", "VEREADORA X", "VEREADOR  /", "", "Agente Político", "7.000,00", "6.000,00"),
                              PREFEITO])
        linhas, resumo = t.coletar(orgao("Varzedo", "cmvarzedo", "camara"), 1, p, f, hoje=HOJE)
        self.assertEqual(resumo["consulta"].split()[0], "fator:cm_varzedo")
        self.assertEqual([(x.mandato, x.nome) for x in linhas], [("vereador", "VEREADORA X")])

    def test_sudoeste_dos_recursos_humanos(self):
        """São Gonçalo dos Campos: "Recursos Humanos" com os links do portal PTP da Sudoeste."""
        link = ("https://portaldatransparencia.sudoesteinformatica.com.br/webrun5/form.jsp?sys=PTP&amp;action=openform"
                "&amp;formID=464570720&amp;dataConnection=PM_Sao_Goncalo_dos_Campos&amp;numerotc=357")
        p, _ = portal({"pagina?ref=transparencia&pg=recursoshumanos": pagina(f'<a href="{link}">Remuneração</a>')})
        x = Linha(ibge=2929305, uf="BA", municipio="São Gonçalo dos Campos", orgao="prefeitura", empresa="sudoeste",
                  mandato="prefeito", nome="P", cargo="PREFEITO", competencia="2026-06", bruto=20000.0,
                  liquido=14692.38, situacao="", fonte="https://portaldatransparencia.sudoesteinformatica.com.br/",
                  coletado_em="2026-12-05")
        with mock.patch.object(sudoeste, "coletar", return_value=([x], {"consulta": "PM numerotc=357",
                                                                        "ultimo_mes": "2026-07"})) as c:
            linhas, resumo = t.coletar(orgao("São Gonçalo dos Campos", "pmsaogoncalodoscampos"), 12, p,
                                       FatorFalso({}), hoje=HOJE)
        self.assertIn("dataConnection=PM_Sao_Goncalo_dos_Campos&numerotc=357", c.call_args.args[0]["link"])
        self.assertEqual(resumo["consulta"], "sudoeste:PM_Sao_Goncalo_dos_Campos numerotc=357")
        self.assertEqual(linhas[0].empresa, "transpoficialba")

    def test_so_pdf_e_sem_consulta(self):
        p, _ = portal({
            "pagina?ref=transparencia&pg=rdf": pagina(anos("rdf", 2026)),
            "pagina?ref=transparencia&pg=rdf&ano=2026": pagina(
                '<a href="documentosoficiais/documento?arquivo=VARZEDO-REMUNERACAO-1.pdf&tipo=transparencia">OUT</a>'
                '<a href="documentosoficiais/documento?arquivo=VARZEDO-REMUNERACAO-2.pdf&tipo=transparencia">SET</a>'),
        })
        with self.assertRaises(SemConsulta) as e:
            t.coletar(orgao("Varzedo", "pmvarzedo"), 12, p, FatorFalso({}), hoje=HOJE)
        self.assertIn("só PDF da folha no portal (2 arquivos", str(e.exception))

    def test_nada_publicado_e_sem_consulta(self):
        p, _ = portal({})
        with self.assertRaises(SemConsulta) as e:
            t.coletar(orgao("Cabaceiras do Paraguaçu", "pmcabaceirasdoparaguacu"), 12, p, FatorFalso({}), hoje=HOJE)
        self.assertIn("não publica a folha", str(e.exception))


class Partes(unittest.TestCase):
    def test_raiz(self):
        self.assertEqual(t.raiz("https://pmvarzedo.transparenciaoficialba.com.br/documentosoficiais/documento?x=1"),
                         "https://pmvarzedo.transparenciaoficialba.com.br")
        with self.assertRaises(SemConsulta):
            t.raiz("https://www.varzedo.ba.gov.br/")

    def test_candidatos_fator(self):
        o = orgao("São Miguel das Matas", "pmsaomigueldasmatas")
        self.assertEqual(t.candidatos_fator("", o), ([], ["pm_saomigueldasmatas"]))
        dos_links, padrao = t.candidatos_fator(
            'href="https://transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_saomigueldasmatas"', o)
        self.assertEqual((dos_links, padrao), (["pm_saomigueldasmatas"], []))
        self.assertEqual(t.candidatos_fator("", orgao("São Gonçalo dos Campos", "x", "camara"))[1],
                         ["cm_saogoncalodoscampos"])

    def test_conteudo_tira_menu_e_mapa(self):
        self.assertNotIn("pm_outra", t._conteudo(pagina("oi")))
        self.assertIn("oi", t._conteudo(pagina("oi")))


if __name__ == "__main__":
    unittest.main()
