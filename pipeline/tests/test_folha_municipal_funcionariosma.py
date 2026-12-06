"""Robô dos portais Laravel de funcionários do Maranhão (Timon, Açailândia), sem rede."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import funcionariosma as fm

HOJE = date(2026, 12, 6)
LINK = "https://www.camara.exemplo.ma.leg.br/funcionarios"
CAMARA = {"uf": "MA", "municipio": "Timon", "orgao": "camara", "ibge": "2112209", "link": LINK}
PREFEITURA = {**CAMARA, "orgao": "prefeitura", "link": "https://transparencia.exemplo.ma.gov.br/servidores-func"}

FORM = ('<form action="{acao}" method="POST"><input type="hidden" name="_token" value="tok123">'
        '<input type="hidden" name="exibicao" value="pagina"><input name="psq" value="">'
        '<select name="mes_ano"><option value="11-2026">11-2026</option><option value="10-2026">10-2026</option>'
        '<option value="13º SALÁRIO-2025">13º</option></select></form>')
CAB = ("<table><thead><tr><th>NOME</th><th>CPF</th><th>ADMISSÃO</th><th>CARGO</th><th>LOTAÇÃO</th><th>BRUTO</th>"
       "<th>DESCONTO</th><th>LÍQUIDO</th></tr></thead><tbody>")


def linha(nome, cargo, bruto, liquido):
    return (f"<tr><th>{nome}</th><td>***.123.456-**</td><td>01/01/2025</td><td>{cargo}</td><td>GABINETE</td>"
            f"<td>{bruto}</td><td>1,00</td><td>{liquido}</td></tr>")


def tabela(regs, ultima):
    nav = "".join(f'<a href="{LINK}?page={n}&amp;page={n}">{n}</a>' for n in range(1, ultima + 1))
    return CAB + "".join(linha(*r) for r in regs) + "</tbody></table>" + nav


class SessaoFalsa:
    def __init__(self, folhas, base):
        self.folhas, self.base, self.posts = folhas, base, []

    def texto(self, url, form=None, **kw):
        return "<html>" + FORM.format(acao=self.base) + "</html>"

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.posts.append(form)
        r = self.folhas(form["mes_ano"], form["psq"], int(form["page"]))
        if r is None:
            return 500, "", b"Server Error"
        regs, ultima = r
        return 200, "text/html", tabela(regs, ultima).encode()


class TestFuncionariosMa(unittest.TestCase):
    def test_formulario(self):
        acao, ocultos, meses = fm.formulario(FORM.format(acao="/funcionarios"), LINK)
        self.assertEqual(acao, "https://www.camara.exemplo.ma.leg.br/funcionarios")
        self.assertEqual(ocultos, {"_token": "tok123", "exibicao": "pagina"})
        self.assertEqual(meses, ["11-2026", "10-2026"])   # o 13º fica de fora
        with self.assertRaises(SemConsulta):
            fm.formulario("<form action='x' method='POST'></form>", LINK)

    def test_ler_descarta_cpf_e_le_paginas(self):
        regs = fm.ler(tabela([("ANA SOUZA", "VEREADOR", "15.710,61", "8.691,47")], 3))
        self.assertEqual(regs, [{"NOME": "ANA SOUZA", "ADMISSAO": "01/01/2025", "CARGO": "VEREADOR",
                                 "LOTACAO": "GABINETE", "BRUTO": "15.710,61", "DESCONTO": "1,00",
                                 "LIQUIDO": "8.691,47"}])
        self.assertEqual(fm.ultima_pagina(tabela([], 3)), 3)

    def test_camara_le_todas_as_paginas(self):
        def folhas(mes_ano, psq, page):
            if mes_ano != "11-2026":
                return [], 1
            return ({1: [("ANA SOUZA", "VEREADOR", "15.710,61", "8.691,47"), ("JOSE ASSESSOR", "ASSESSOR", "3.000,00",
                                                                                 "2.700,00")],
                     2: [("BRUNO LIMA", "VEREADOR PRESIDENTE", "15.710,61", "9.000,00")]}[page], 2)

        s = SessaoFalsa(folhas, LINK)
        linhas, resumo = fm.coletar(CAMARA, 12, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("2026-11", "vereador", "ANA SOUZA", 15710.61, 8691.47),
                          ("2026-11", "vereador", "BRUNO LIMA", 15710.61, 9000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 1))
        self.assertTrue(all(p["_token"] == "tok123" and p["psq"] == "" for p in s.posts))
        self.assertFalse(any("CPF" in vars(x) or "123.456" in str(vars(x)) for x in linhas))

    def test_pagina_com_erro_500_busca_pelo_nome(self):
        eleitos = [("VEREADOR", "ANA SOUZA"), ("VEREADOR", "BRUNO LIMA"), ("PREFEITO", "CARLOS PREFEITO")]

        def folhas(mes_ano, psq, page):
            if mes_ano == "11-2026" and psq == "" and page == 2:
                return None   # o portal dá 500 nesta página
            if mes_ano == "10-2026" and psq == "" and page == 1:
                return None   # e nesta
            if psq == "":
                return [("ANA SOUZA", "VEREADOR", "15.710,61", "8.691,47")], 2
            return {"ANA SOUZA": [("ANA SOUZA", "VEREADOR", "15.710,61", "8.691,47")],
                    "BRUNO LIMA": [("BRUNO LIMA", "VEREADOR", "15.710,61", "9.000,00")]}.get(psq, []), 1

        s = SessaoFalsa(folhas, LINK)
        with mock.patch.object(fm, "eleitos_2024", return_value=eleitos):
            linhas, resumo = fm.coletar(CAMARA, 2, s, hoje=HOJE)
        self.assertEqual([(x.competencia, x.nome) for x in linhas],
                         [("2026-11", "ANA SOUZA"), ("2026-11", "BRUNO LIMA"),
                          ("2026-10", "ANA SOUZA"), ("2026-10", "BRUNO LIMA")])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertNotIn("CARLOS PREFEITO", {p["psq"] for p in s.posts})   # só os eleitos da Câmara

    def test_erro_500_na_busca_pelo_nome_nao_passa_calado(self):
        s = SessaoFalsa(lambda m, psq, page: None, LINK)
        with mock.patch.object(fm, "eleitos_2024", return_value=[("VEREADOR", "ANA SOUZA")]), \
                self.assertRaises(ConnectionError):
            fm.coletar(CAMARA, 12, s, hoje=HOJE)

    def test_mes_grande_busca_os_eleitos_pelo_nome(self):
        eleitos = [("PREFEITO", "CARLOS ANTÔNIO PEREIRA"), ("VICE-PREFEITO", "DORA MARIA COSTA"),
                   ("VEREADOR", "ELIAS VEREADOR")]

        def folhas(mes_ano, psq, page):
            if mes_ano != "10-2026":
                return [], 1
            if psq == "":
                return [("QUALQUER", "PROFESSOR", "2.000,00", "")], 117
            return {"CARLOS ANTONIO": [("CARLOS ANTONIO PEREIRA", "PREFEITO", "15.400,00", ""),
                                       ("CARLOS ANTONIO SILVA", "MOTORISTA", "1.800,00", "")],
                    "DORA MARIA": [("DORA MARIA COSTA", "VICE-PREFEITO", "14.000,00", "")]}.get(psq, []), 1

        s = SessaoFalsa(folhas, PREFEITURA["link"])
        with mock.patch.object(fm, "eleitos_2024", return_value=eleitos):
            linhas, resumo = fm.coletar(PREFEITURA, 12, s, hoje=HOJE)
        self.assertEqual([(x.mandato, x.nome, x.bruto, x.liquido) for x in linhas],
                         [("prefeito", "CARLOS ANTONIO PEREIRA", 15400.0, None),
                          ("vice-prefeito", "DORA MARIA COSTA", 14000.0, None)])
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        # buscou só os eleitos da prefeitura, e não leu as 117 páginas
        self.assertEqual({p["psq"] for p in s.posts}, {"", "CARLOS ANTONIO", "DORA MARIA"})
        self.assertFalse(any(p["psq"] == "" and p["page"] != "1" for p in s.posts))

    def test_mes_grande_sem_tse(self):
        s = SessaoFalsa(lambda m, p, n: ([("X", "PROFESSOR", "1,00", "")], 99), PREFEITURA["link"])
        with mock.patch.object(fm, "eleitos_2024", return_value=[]), self.assertRaises(SemConsulta):
            fm.coletar(PREFEITURA, 12, s, hoje=HOJE)


if __name__ == "__main__":
    unittest.main()
