"""Robô da S&S Informática (sstransparenciamunicipal.net) sem rede: páginas e contracheques falsos."""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sstransparencia as ss


def tr(param, nome, folha, natureza):
    def a(col, txt):
        return (f"<td><font><a href=\"#\" onclick=\"return SubmitClickConfirm('IWDBGRID1','{col}_{param}', true, '');\">"
                f"{txt}</a></font></td>")
    return f'<tr id="1078">{a(0, nome)}{a(1, "***.000.000-**")}{a(2, folha)}{a(3, natureza)}</tr>'


def pagina(linhas, atual=1, total=1):
    return (f'<html><script>var GAppID="S", GTrackID=5;</script><input name="IW_FormName" value="Pessoal_1">'
            f'<div id="IWDBGRID1"><table>{"".join(tr(*x) for x in linhas)}</table></div>'
            f'<input value="{atual}/{total}" name="IWBUTTON3" type="button"></html>')


MESES = {"11": "NOVEMBRO", "10": "OUTUBRO", "09": "SETEMBRO"}


def ficha(funcao, natureza, cargo, bruto, liquido, ref):
    """As linhas de palavras de um contracheque (como linhas_do_pdf devolve), sem CPF."""
    return [[(10, "Câmara"), (60, "Municipal"), (110, "de"), (130, "Paraipaba")],
            [(10, "Referência:"), (70, ref), (110, "-"), (120, "X")],
            [(10, "Nome"), (200, "C.P.F."), (300, "Data"), (330, "de"), (350, "Admissão")],
            [(10, "Função"), (200, "Natureza"), (350, "Situação")],
            [(x, p) for x, p in zip((10, 60, 110), funcao.split())]
            + [(200 + 40 * i, p) for i, p in enumerate(natureza.split())] + [(350, "ATIVO")],
            [(10, "Cargo")],
            [(10 + 50 * i, p) for i, p in enumerate(cargo.split())],
            [(10, "Bruto"), (200, "Desconto"), (350, "Líquido")],
            [(10, bruto), (200, "1.000,00"), (350, liquido)]]


class PortalFalso:
    """Câmara de Paraipaba: vereadores em duas páginas (VEREAD), presidente (PRESIDENTE), folha até 11/2026,
    sem 09/2026. Um ex-vereador aposentado e uma folha complementar ficam de fora."""

    abertos = 0

    def __init__(self, entcod, nome="Câmara Municipal de Paraipaba", falhar=0):
        self.entcod, self.nome, self.pagina, self.paginas, self.i = entcod, nome, "", [], 0
        self.pedidos = []

    def abrir(self):
        PortalFalso.abertos += 1
        return self.nome

    def buscar(self, mes, coluna, trecho):
        self.pedidos.append((mes, coluna, trecho))
        a, m = mes.split("-")
        if (a, m) > ("2026", "11") or m == "09":
            self.paginas = [pagina([])]
        else:
            f = f"{m}/{a} - {MESES[m]}"
            if (coluna, trecho) == ("3", "VEREAD"):
                self.paginas = [
                    pagina([(f"1.{m}.x.1", "ANA VEREADORA", f, "ELETIVO"),
                            (f"2.{m}.x.1", "BETO APOSENTADO", f, "APOSENTADO"),
                            (f"1.{m}.x.2", "ANA VEREADORA", f"{m}/{a} - FOLHA COMPLEMENTAR - {MESES[m]}",
                             "ELETIVO")], 1, 2),
                    pagina([(f"3.{m}.x.1", "CARLOS VEREADOR", f, "ELETIVO")], 2, 2)]
            elif (coluna, trecho) == ("3", "PRESIDENTE"):
                self.paginas = [pagina([(f"4.{m}.x.1", "DORA PRESIDENTE", f, "ELETIVO")])]
            elif (coluna, trecho) == ("4", "ELETIV"):   # repete quem já veio e traz um assessor
                self.paginas = [pagina([(f"1.{m}.x.1", "ANA VEREADORA", f, "ELETIVO"),
                                        (f"5.{m}.x.1", "EDU ASSESSOR", f, "ELETIVO")])]
            else:
                self.paginas = [pagina([])]
        self.i = 0
        self.pagina = self.paginas[0]
        return self.pagina

    def proxima(self):
        if self.i + 1 >= len(self.paginas):
            return None
        self.i += 1
        self.pagina = self.paginas[self.i]
        return self.pagina

    def contracheque(self, param, mes):
        assert "COMPLEMENTAR" not in param
        return f"{param}|{mes}".encode()


FICHAS = {"1": ("VEREADOR MUNICIPAL X", "ELETIVO", "VEREADOR (A)", "7.500,00", "6.000,00"),
          "3": ("VEREADOR MUNICIPAL X", "ELETIVO", "VEREADOR (A)", "7.500,00", "6.100,00"),
          "4": ("PRESIDENTE DA MESA", "ELETIVO", "VEREADOR (A)", "9.000,00", "7.000,00"),
          "5": ("ASSESSOR PARLAMENTAR X", "ELETIVO", "ASSESSOR", "3.000,00", "2.500,00")}


def ler_falso(pdf):
    param, mes = pdf.decode().split("|")
    a, m = mes.split("-")
    return ficha(*FICHAS[param.split(".")[0]], ref=f"{m}/{a}")


PARAIPABA = {"uf": "CE", "municipio": "Paraipaba", "orgao": "camara", "ibge": "2310258",
             "empresa": "outra:sstransparenciamunicipal.net", "site": "https://camaraparaipaba.ce.gov.br/",
             "link": "http://www.sstransparenciamunicipal.net:90/transparencia/transparenciaisapi.dll/$/?entcod=266"}


class TestSSTransparencia(unittest.TestCase):
    def test_coleta_vereadores_dos_ultimos_meses(self):
        portais = []

        def novo(ent):
            portais.append(PortalFalso(ent))
            return portais[-1]

        linhas, resumo = ss.coletar(PARAIPABA, 3, novo=novo, ler=ler_falso, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["consulta"], "entcod=266")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)   # 11 e 10/2026; 09/2026 vazio
        self.assertEqual(resumo["cargos"], "VEREADOR (A)")
        self.assertEqual({(x.competencia, x.nome) for x in linhas},
                         {(c, n) for c in ("2026-11", "2026-10")
                          for n in ("ANA VEREADORA", "CARLOS VEREADOR", "DORA PRESIDENTE")})
        ana = next(x for x in linhas if x.nome == "ANA VEREADORA" and x.competencia == "2026-11")
        self.assertEqual((ana.mandato, ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         ("vereador", 7500.0, 6000.0, "ELETIVO", "sstransparencia"))
        self.assertEqual(ana.ibge, 2310258)
        self.assertIn("entcod=266", ana.fonte)
        self.assertNotIn("cpf", vars(ana))
        self.assertEqual(len(portais), 1)   # uma sessão só quando nada falha
        self.assertEqual(portais[0].pedidos[0], ("2026-12", "3", "VEREAD"))

    def test_refaz_a_sessao_quando_o_portal_corta(self):
        class Instavel(PortalFalso):
            falhas = 1

            def buscar(self, mes, coluna, trecho):
                if Instavel.falhas and mes == "2026-11":
                    Instavel.falhas -= 1
                    raise ConnectionResetError("reset")
                return super().buscar(mes, coluna, trecho)

        portais = []

        def novo(ent):
            portais.append(Instavel(ent))
            return portais[-1]

        orig = ss.time.sleep
        ss.time.sleep = lambda s: None
        try:
            linhas, resumo = ss.coletar(PARAIPABA, 1, novo=novo, ler=ler_falso, hoje=date(2026, 12, 5))
        finally:
            ss.time.sleep = orig
        self.assertEqual(len(portais), 2)
        self.assertEqual(len(linhas), 3)

    def test_entcod_de_outro_orgao_nao_vale(self):
        with self.assertRaises(SemConsulta) as e:
            ss.coletar(PARAIPABA, 1, novo=lambda ent: PortalFalso(ent, "Prefeitura Municipal de Paraipaba"),
                       ler=ler_falso, hoje=date(2026, 12, 5))
        self.assertIn("266=Prefeitura Municipal de Paraipaba", str(e.exception))

    def test_entcod_vem_do_site_quando_o_link_e_uma_sessao_velha(self):
        o = PARAIPABA | {"municipio": "Mauriti", "site": "https://www.camarademauriti.ce.gov.br/",
                         "link": "http://www.sstransparenciamunicipal.net:90/transparencia/transparenciaisapi.dll/"
                                 "2vkzrPgpZKEeAtRKIuIvoa/PESSOALFOLHA"}
        site = ('<a href="http://www.sstransparenciamunicipal.net:90/transparencia/transparenciaisapi.dll?entcod=246">'
                'Portal</a><a href="https://www.ssinformatica.net/x/redirect.php?entcod=246">x</a>')
        self.assertEqual(ss.entcods(o, lambda url: site if "mauriti" in url else ""), ["246"])
        self.assertEqual(ss.entcods(PARAIPABA), ["266"])
        with self.assertRaises(SemConsulta):
            ss.coletar(o, 1, ler_site=lambda url: "", novo=PortalFalso)

    def test_confere(self):
        self.assertTrue(ss.confere("Prefeitura Municipal de Banabuiú", {"orgao": "prefeitura", "municipio": "Banabuiú"}))
        self.assertTrue(ss.confere("Câmara Municipal de Mauriti", {"orgao": "camara", "municipio": "Mauriti"}))
        self.assertFalse(ss.confere("Câmara Municipal de Mauriti", {"orgao": "prefeitura", "municipio": "Mauriti"}))
        self.assertFalse(ss.confere("Câmara Municipal de Paraipaba", {"orgao": "camara", "municipio": "Mauriti"}))

    def test_le_lista_e_contracheque(self):
        t = pagina([("5671.10.2026-10-01.1", "FULANO DE TAL", "10/2026 - OUTUBRO", "AGENTE POLÍTICO")], 1, 3)
        self.assertEqual(ss.linhas_da_lista(t), [{"param": "5671.10.2026-10-01.1", "nome": "FULANO DE TAL",
                                                  "folha": "10/2026 - OUTUBRO", "natureza": "AGENTE POLÍTICO"}])
        self.assertEqual(ss.pagina_atual(t), (1, 3))
        self.assertTrue(ss.folha_mensal("10/2026 - OUTUBRO", "2026-10"))
        self.assertFalse(ss.folha_mensal("10/2026 - FOLHA COMPLEMENTAR - OUTUBRO", "2026-10"))
        self.assertFalse(ss.folha_mensal("09/2026 - SETEMBRO", "2026-10"))
        self.assertTrue(ss.inativo("APOSENTADO"))
        f = ss.ler_contracheque(ficha("PREFEITO MUNICIPAL X", "AGENTE POLÍTICO", "PREFEITO", "20.000,00",
                                      "14.053,03", "10/2026"))
        self.assertEqual(f, {"referencia": "2026-10", "funcao": "PREFEITO MUNICIPAL X", "natureza": "AGENTE POLÍTICO",
                             "situacao": "ATIVO", "cargo": "PREFEITO", "bruto": 20000.0, "liquido": 14053.03})
        self.assertEqual(ss.nome_orgao('<div> Prefeitura Municipal de Banabuiú </div>'),
                         "Prefeitura Municipal de Banabuiú")


if __name__ == "__main__":
    unittest.main()
