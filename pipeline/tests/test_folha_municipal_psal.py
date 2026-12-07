"""Robô da PSAL sem rede: páginas WebDev falsas (nomes inventados, CPF mascarado e falso)."""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import psal

TITULOS = ["", "CODIGO", "ÓRGÃO/ENTIDADE", "CPF", "MATRÍCULA", "NOME", "CARGO", "VENCIMENTO DO CARGO",
           "GRATIFICAÇÃO DA FUNÇÃO", "13_FERIAS", "13_SALARIO", "TOTAL DE VANTAGENS", "DESCONTO_PREVIDENCIA_OFICIAL",
           "DESCONTO_IMPOSTO_RENDA", "DESCONTOS COMPULSÓRIOS", "VALOR LÍQUIDO", "Lotação", "Data Admissão",
           "Data Exoneração", "Data Inativação", "Carga horária", "TIPO_FOLHA"]


def _esc(s):
    """Como o WebDev escreve o XML dentro da string JavaScript."""
    return s.replace("<", "\\x3C").replace(">", "\\x3E").replace('"', '\\"')


def pagina(acao, pessoas, total=None):
    """pessoas: (matrícula, nome, cargo, bruto, líquido, tipo de folha)."""
    cab = "".join(f'<COLONNE ALIAS="A{i}" SAISISSABLE="0" VISIBLE="1" TYPE="2" TITRE="{t}" TRI="1" />'
                  for i, t in enumerate(TITULOS))
    ligs = []
    for n, (mat, nome, cargo, bruto, liq, tipo) in enumerate(pessoas):
        cels = ["<DEBUT></DEBUT><CORPS><![CDATA[<button onclick=\"_PAGE_.A3.value=1;\"></button>]]></CORPS>"
                "<FIN></FIN>", "", "Câmara Municipal de Cidade Teste", "***.123.456-**", mat, nome, cargo,
                "10.400,00", "0,00", "", "", bruto, "", "", "1,00", liq, "CAMARA - ELETIVOS", "", "", "", "", tipo]
        ligs.append(f'<LIGNE NUMERO="{n}" POSABSOLUE="{n}">' + "".join(f"<COLONNE>{c}</COLONNE>" for c in cels)
                    + "</LIGNE>")
    xml = (f'<?xml version="1.0" encoding="utf-8" ?><LISTE NOMBRE="{len(pessoas) if total is None else total}" '
           f'FIN="1" TYPE="9"><SELECTIONS></SELECTIONS><COLONNES>{cab}</COLONNES><LIGNES>{"".join(ligs)}</LIGNES>'
           "</LISTE>")
    return f"""<html><form name="PAGE_SERVIDORES" action="{acao}" target="_self" method="post">
<select NAME="A21" SIZE=1 id="A21"><option VALUE="1">Todos
<option VALUE="2">Câmara Municipal de Cidade Teste</select>
<select NAME="A16" SIZE=1 id="A16"><option VALUE="7">2025
<option selected VALUE="8">2026</select>
<select NAME="A17" SIZE=1 id="A17"><option VALUE="1">Janeiro
<option VALUE="12">Dezembro</select>
<select NAME="A29" SIZE=1 id="A29"><option VALUE="1">Todos
<option VALUE="8">ASS. GAB. DO VEREADOR CC-5
<option VALUE="25">CHEFE DE GABINETE DO VEREADOR
<option VALUE="33">VEREADOR</select></form>
<script type="text/javascript">function FinInitJS(){{clA3.Init(-1,"{_esc(xml)}");clA32.Init(-1,"x");}}</script></html>"""


class SessaoFalsa:
    """Folha publicada de 09/2025 a 10/2026; em 12/2025 vem o 13º somado (MEN e DEC)."""

    def __init__(self):
        self.pedidos, self.n = [], 0

    def pedir(self, url, form=None, **kw):
        self.pedidos.append((url, form))
        self.n += 1
        acao = f"/transparencia_cidadetestefolhapagamento/PAGE_Servidores/s{self.n}"
        if form is None:
            return 200, "text/html", pagina(acao, []).encode()
        assert url.endswith(f"/s{self.n - 1}"), "o POST vai no action da resposta anterior"
        assert form["A29"] == "33" and form["A21"] == "2" and form["WD_BUTTON_CLICK_"] == "A53"
        ano = {"7": 2025, "8": 2026}[form["A16"]]
        mes = int(form["A17"])
        if (ano, mes) > (2026, 10) or (ano, mes) < (2025, 9):
            return 200, "text/html", pagina(acao, []).encode()
        if (ano, mes) == (2025, 12):
            pessoas = [("192", "FULANO PRESIDENTE", "VEREADOR", "31.200,00", "14.942,02", t) for t in ("DEC", "MEN")]
        else:
            pessoas = [("192", "FULANO PRESIDENTE", "VEREADOR", "15.600,00", "140,89", "MEN"),
                       ("300", "BELTRANA VEREADORA", "VEREADOR", "10.400,00", "8.000,00", "MEN"),
                       ("312", "SEM FOLHA", "VEREADOR", "0,00", "0,00", "")]
        return 200, "text/html", pagina(acao, pessoas).encode()


ORGAO = {"uf": "PE", "municipio": "Cidade Teste", "orgao": "camara", "ibge": "2600000",
         "empresa": "outra:psal.com.br", "link": "https://app.psal.com.br/transparencia_cidadetestefolhapagamento"}


class TestPsal(unittest.TestCase):
    def test_aplicativo(self):
        self.assertEqual(psal.aplicativo(ORGAO["link"]), "transparencia_cidadetestefolhapagamento")
        with self.assertRaises(SemConsulta):
            psal.aplicativo("https://www.cidadeteste.pe.leg.br/")

    def test_coleta(self):
        s = SessaoFalsa()
        out, resumo = psal.coletar(ORGAO, 12, p=psal.Psal(ORGAO["link"], s), hoje=date(2026, 12, 7))
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 12)   # 12/2025 conta como publicado
        self.assertEqual(resumo["cargos"], "VEREADOR")
        meses = sorted({l.competencia for l in out})
        self.assertEqual(len(meses), 11)
        self.assertNotIn("2025-12", meses)   # 13º somado: fica de fora
        self.assertEqual(meses[0], "2025-11")
        self.assertEqual(len(out), 22)
        f = next(l for l in out if l.nome == "FULANO PRESIDENTE" and l.competencia == "2026-10")
        self.assertEqual((f.mandato, f.bruto, f.liquido), ("vereador", 15600.0, 140.89))
        self.assertEqual(f.fonte, "https://app.psal.com.br/transparencia_cidadetestefolhapagamento")
        self.assertFalse(any("123.456" in str(v) or v == "192" for l in out for v in vars(l).values()))

    def test_registros(self):
        linhas = [{"MATRICULA": "1", "NOME": "A", "CARGO": "VEREADOR", "TOTAL DE VANTAGENS": "1,00",
                   "VALOR LIQUIDO": "1,00", "TIPO_FOLHA": "MEN"},
                  {"MATRICULA": "2", "NOME": "B", "CARGO": "VEREADOR", "TOTAL DE VANTAGENS": "2,00",
                   "VALOR LIQUIDO": "2,00", "TIPO_FOLHA": "DEC"}]
        self.assertEqual([r["nome"] for r in psal.registros(linhas)], ["A"])
        self.assertEqual(psal.registros([]), [])

    def test_tabela_cortada(self):
        class Cortada(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                st, ct, corpo = super().pedir(url, form)
                if form is not None:
                    corpo = pagina(f"/transparencia_cidadetestefolhapagamento/PAGE_Servidores/s{self.n}",
                                   [("1", "A", "VEREADOR", "1,00", "1,00", "MEN")], total=80).encode()
                return st, ct, corpo
        with self.assertRaisesRegex(RuntimeError, "cortada"):
            psal.coletar(ORGAO, 12, p=psal.Psal(ORGAO["link"], Cortada()), hoje=date(2026, 10, 7))

    def test_sem_formulario(self):
        class SemForm:
            def pedir(self, url, form=None, **kw):
                return 200, "text/html", b"<html>Manutencao</html>"
        with self.assertRaisesRegex(SemConsulta, "formulário"):
            psal.coletar(ORGAO, 12, p=psal.Psal(ORGAO["link"], SemForm()))

    def test_404(self):
        class NaoAcha:
            def pedir(self, url, form=None, **kw):
                return 404, "", b""
        with self.assertRaisesRegex(SemConsulta, "404"):
            psal.coletar(ORGAO, 12, p=psal.Psal(ORGAO["link"], NaoAcha()))


if __name__ == "__main__":
    unittest.main()
