"""Robô da AOS Software sem rede: respostas falsas do portal WebForms."""

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import aos

BASE = "https://transparencia.aossoftware.com.br/PMTESTE/"

INICIO = """<form id="form1"><input type="hidden" name="hfCodigoEntidade" id="hfCodigoEntidade" value="2" />
<input type="hidden" name="lblExercicio" id="lblExercicio" value="2026" />
<a id="LnkServidores" onclick="return ProcessaDados('LnkServidores');" LinkPagAlvo="Servidores.ASPX">Servidores</a>
</form>"""

SERVIDORES = """<form id="form1"><input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="vs{passo}" />
<input id="rbListagemServidoresAtivos" type="radio" name="Opcao1" value="rbListagemServidoresAtivos" checked="checked" />
<input id="rbPesqTodas" type="radio" name="TipoRef" value="rbPesqTodas" {todas} />
<input id="rbTipoRefMensal" type="radio" name="TipoRef" value="rbTipoRefMensal" {mensal} />
<input name="cmbMes" value="Novembro" id="cmbMes_I" type="text" />
<input type="submit" name="btnPesquisar" value="Pesquisar" id="btnPesquisar" />
<input type="image" name="btnExportarCSV" id="btnExportarCSV" src="AppImagens/btnCSV.png" />
</form>"""

CAB = ("Referência;Matrícula;Nome;CPF;Data Admissão;Data Desligamento;Divisão;Subdivisão;Unidade;Cargo;Vínculo;"
       "Ato Demissão;Local de Trabalho;Proventos;Descontos;Líquido;Carga Horária (Sem.);Categoria Funcional;"
       "Data Prevista Termino Contrato")


def linha_csv(ref, nome, cargo, bruto, liquido, vinculo="ELETIVO"):
    return (f"{ref};1;{nome};123.XXX.XXX-45;01/01/2025;;PREFEITURA;GABINETE;GAB;{cargo};{vinculo};;SEDE;"
            f"{bruto};0,00;{liquido};40;POLITICO;")


def csv_do_ano(ano):
    meses = {2026: ["Janeiro", "Fevereiro", "Março"], 2025: ["Outubro", "Novembro", "Dezembro"]}[ano]
    linhas = [CAB]
    for m in meses:
        linhas.append(linha_csv(f"Folha Mensal - {m}", "MARIA  DA SILVA", "PREFEITO", "15.000,00", "11.234,56"))
        linhas.append(linha_csv(f"Folha Mensal - {m}", "JOSE SOUZA", "VICE-PREFEITO", "7.500,00", "6.000,00"))
        linhas.append(linha_csv(f"Folha Mensal - {m}", "ANA LIMA", "VEREADORA", "4.000,00", "3.500,00"))
        linhas.append(linha_csv(f"Folha Mensal - {m}", "PEDRO", "SECRETARIO DO PREFEITO", "3.000,00", "2.900,00"))
    return ("\r\n".join(linhas) + "\r\n").encode("latin-1")


def sem_colunas(dados, tirar):
    """A exportação só traz as colunas que a entidade deixou à vista."""
    linhas = [x.split(";") for x in dados.decode("latin-1").split("\r\n") if x]
    fica = [i for i, c in enumerate(linhas[0]) if c not in tirar]
    return ("\r\n".join(";".join(x[i] for i in fica) for x in linhas) + "\r\n").encode("latin-1")


class SessaoFalsa:
    def __init__(self, com_radio=True, anos=(2026, 2025), tirar=()):
        self.com_radio, self.anos, self.tirar = com_radio, anos, tirar
        self.primeiro_ano = 2000
        self.ano, self.mensal, self.pedidos = None, False, []

    def pedir(self, url, form=None, corpo_json=None):
        assert url.startswith(BASE), url
        caminho = url[len(BASE):]
        self.pedidos.append((caminho, form, corpo_json))
        if caminho == "Default.aspx":
            return 200, "text/html", INICIO.encode()
        if caminho == "Default.aspx/RecuperarDados":
            assert corpo_json["strLnkButtonID"] == "LnkServidores" and corpo_json["strEmpresa"] == "2"
            self.ano, self.mensal = int(corpo_json["strExercicio"]), False
            if self.ano < self.primeiro_ano:
                return 500, "application/json", b'{"Message":"There was an error processing the request."}'
            return 200, "application/json", json.dumps({"d": 0}).encode()
        assert caminho == "Servidores.aspx"
        if form is None:
            return 200, "text/html", self.pagina().encode()
        assert "btnPesquisar" not in form  # botões não vão no postback
        if form.get("__EVENTTARGET") == "rbTipoRefMensal":
            assert form["TipoRef"] == "rbTipoRefMensal" and form["__VIEWSTATE"] == "vs1"
            self.mensal = True
            return 200, "text/html", self.pagina().encode()
        assert form["btnExportarCSV.x"] and form["__VIEWSTATE"] == ("vs2" if self.com_radio else "vs1")
        assert self.mensal or not self.com_radio
        if self.ano not in self.anos:
            return 200, "text/html", self.pagina().encode()
        return 200, "application/csv", sem_colunas(csv_do_ano(self.ano), self.tirar)

    def pagina(self):
        p = SERVIDORES.format(passo=2 if self.mensal else 1, todas="" if self.mensal else 'checked="checked"',
                              mensal='checked="checked"' if self.mensal else "")
        if not self.com_radio:
            p = "\n".join(x for x in p.split("\n") if "rbTipoRefMensal" not in x)
        return p


ORGAO = {"ibge": "2400109", "uf": "RN", "municipio": "Cidade Teste", "orgao": "prefeitura",
         "empresa": "outra:aossoftware.com.br", "link": BASE + "?AcessoIndividual=LnkServidores"}


class TestAos(unittest.TestCase):
    def test_base_do_link(self):
        self.assertEqual(aos.base_do_link("https://transparencia.aossoftware.com.br/PMACARI/?AcessoIndividual=Lnk"),
                         "https://transparencia.aossoftware.com.br/PMACARI/")
        self.assertEqual(aos.base_do_link("https://ecom.aossoftware.com.br/CM_PEDRAGRANDE/Default.aspx?x=1"),
                         "https://ecom.aossoftware.com.br/CM_PEDRAGRANDE/")
        self.assertEqual(aos.base_do_link("https://transparencia.aossoftware.com.br/CMJARDIMDOMULATO/#"),
                         "https://transparencia.aossoftware.com.br/CMJARDIMDOMULATO/")
        self.assertEqual(aos.base_do_link("http://contabilidade.aossoftware.com.br:8374/transparenciacamara/?A=1"),
                         "http://contabilidade.aossoftware.com.br:8374/transparenciacamara/")
        self.assertEqual(aos.base_do_link("https://transparencia.aossoftware.com.br:8026/transparencia_PM_X/#?A=1"),
                         "https://transparencia.aossoftware.com.br:8026/transparencia_PM_X/")
        with self.assertRaises(SemConsulta):
            aos.base_do_link("https://outra.empresa.com.br/x/")

    def test_colunas_de_valor_com_titulo_s(self):
        dados = ("Referência;Nome;Cargo;S;S;S;Divisão\r\n"
                 "Folha Mensal - Março;ANA;PREFEITA;1.821,60;159,39;1.662,21;X\r\n").encode("latin-1")
        r = aos.ler_csv(dados)[0]
        self.assertEqual((r["PROVENTOS"], r["DESCONTOS"], r["LIQUIDO"]), ("1.821,60", "159,39", "1.662,21"))
        errado = dados.replace(b"1.662,21", b"9.999,99")
        self.assertNotIn("PROVENTOS", aos.ler_csv(errado)[0])

    def test_mes_da_referencia(self):
        self.assertEqual(aos.mes_da_referencia("Folha Mensal - Março"), 3)
        self.assertEqual(aos.mes_da_referencia("Folha Mensal - Dezembro"), 12)
        self.assertIsNone(aos.mes_da_referencia("Fechamento 13º Salário - Dezembro"))
        self.assertIsNone(aos.mes_da_referencia("Férias - Janeiro"))

    def test_csv_sem_cpf(self):
        linhas = aos.ler_csv(csv_do_ano(2026))
        self.assertEqual(len(linhas), 12)
        self.assertNotIn("CPF", linhas[0])
        self.assertEqual(linhas[0]["LIQUIDO"], "11.234,56")

    def test_coletar_pega_os_ultimos_meses_dos_dois_anos(self):
        s = SessaoFalsa()
        linhas, resumo = aos.coletar(ORGAO, 4, aos.Aos(BASE, s))
        self.assertEqual(resumo["ultimo_mes"], "2026-03")
        self.assertEqual(resumo["meses_publicados"], 4)
        self.assertEqual(resumo["cargos"], "PREFEITO; VEREADORA; VICE-PREFEITO")
        self.assertEqual(sorted({l.competencia for l in linhas}), ["2025-12", "2026-01", "2026-02", "2026-03"])
        self.assertEqual(len(linhas), 12)  # 3 eleitos × 4 meses; o secretário do prefeito fica de fora
        p = [l for l in linhas if l.mandato == "prefeito" and l.competencia == "2026-01"][0]
        self.assertEqual((p.nome, p.bruto, p.liquido, p.situacao), ("MARIA DA SILVA", 15000.0, 11234.56, "ELETIVO"))
        self.assertEqual(p.fonte, BASE + "Servidores.aspx")
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito", "vereador"})
        anos = [c["strExercicio"] for _, _, c in s.pedidos if c]
        self.assertEqual(anos, ["2026", "2025"])
        for l in linhas:
            self.assertNotIn("XXX", " ".join(str(v) for v in vars(l).values()))

    def test_nao_pede_ano_anterior_se_ja_tem_os_meses(self):
        s = SessaoFalsa()
        linhas, resumo = aos.coletar(ORGAO, 3, aos.Aos(BASE, s))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual([c["strExercicio"] for _, _, c in s.pedidos if c], ["2026"])

    def test_ano_sem_folha_segue_para_o_anterior(self):
        s = SessaoFalsa(anos=(2025,))
        linhas, resumo = aos.coletar(ORGAO, 12, aos.Aos(BASE, s))
        self.assertEqual(resumo["ultimo_mes"], "2025-12")
        self.assertEqual(resumo["meses_publicados"], 3)

    def test_sem_folha_nenhuma(self):
        with self.assertRaises(SemConsulta):
            aos.coletar(ORGAO, 12, aos.Aos(BASE, SessaoFalsa(anos=())))

    def test_portal_sem_radio_da_folha_mensal_filtra_pela_referencia(self):
        s = SessaoFalsa(com_radio=False)
        linhas, resumo = aos.coletar(ORGAO, 2, aos.Aos(BASE, s))
        self.assertEqual(resumo["ultimo_mes"], "2026-03")
        self.assertFalse(any(f and f.get("__EVENTTARGET") == "rbTipoRefMensal" for _, f, _ in s.pedidos))

    def test_portal_sem_nome_guarda_cargo_e_valor(self):
        linhas, _ = aos.coletar(ORGAO, 1, aos.Aos(BASE, SessaoFalsa(tirar=("Nome",))))
        self.assertEqual(len(linhas), 3)
        self.assertEqual({l.nome for l in linhas}, {""})
        self.assertEqual(sorted(l.bruto for l in linhas), [4000.0, 7500.0, 15000.0])

    def test_portal_sem_cargo_ou_sem_valores_fica_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "cargo"):
            aos.coletar(ORGAO, 1, aos.Aos(BASE, SessaoFalsa(tirar=("Cargo",))))
        with self.assertRaisesRegex(SemConsulta, "valores"):
            aos.coletar(ORGAO, 1, aos.Aos(BASE, SessaoFalsa(tirar=("Proventos", "Líquido"))))

    def test_eleitos_sem_valor_nenhum_fica_sem_consulta(self):
        s = SessaoFalsa(tirar=("Nome", "Proventos"))
        s_pedir = s.pedir

        def pedir(url, form=None, corpo_json=None):
            st, tipo, corpo = s_pedir(url, form, corpo_json)
            if "csv" in tipo:  # líquido zero para todos, como em Aroeiras do Itaim
                corpo = corpo.decode("latin-1")
                for v in ("11.234,56", "6.000,00", "3.500,00"):
                    corpo = corpo.replace(v, "0,00")
                corpo = corpo.encode("latin-1")
            return st, tipo, corpo
        s.pedir = pedir
        with self.assertRaisesRegex(SemConsulta, "valores dos eleitos"):
            aos.coletar(ORGAO, 1, aos.Aos(BASE, s))

    def test_folha_vazia(self):
        s = SessaoFalsa()
        s.pedir_ = s.pedir
        s.pedir = lambda url, form=None, corpo_json=None: (
            (200, "application/csv", (CAB + "\r\n;;;;;;;;;;;;;0,00;0,00;0,00;;;\r\n").encode("latin-1"))
            if form and "btnExportarCSV.x" in form else s.pedir_(url, form, corpo_json))
        with self.assertRaisesRegex(SemConsulta, "vazia"):
            aos.coletar(ORGAO, 12, aos.Aos(BASE, s))

    def test_ano_que_o_portal_nao_tem_para_a_busca(self):
        s = SessaoFalsa()
        s.primeiro_ano = 2026
        linhas, resumo = aos.coletar(ORGAO, 12, aos.Aos(BASE, s))
        self.assertEqual((resumo["meses_publicados"], resumo["ultimo_mes"]), (3, "2026-03"))
        s = SessaoFalsa()
        s.primeiro_ano = 2027
        with self.assertRaises(ConnectionError):
            aos.coletar(ORGAO, 12, aos.Aos(BASE, s))

    def test_exportacao_so_com_cabecalho_e_folha_vazia(self):
        s = SessaoFalsa()
        s.pedir_ = s.pedir
        s.pedir = lambda url, form=None, corpo_json=None: (
            (200, "application/csv", (CAB + "\r\n").encode("latin-1"))
            if form and "btnExportarCSV.x" in form else s.pedir_(url, form, corpo_json))
        with self.assertRaisesRegex(SemConsulta, "vazia"):
            aos.coletar(ORGAO, 12, aos.Aos(BASE, s))

    def test_menu_pessoal_desligado_fica_sem_consulta(self):
        s = SessaoFalsa()
        escondido = INICIO.replace('<a id="LnkServidores"', '<li id="LnkMenuPessoal" class="fonteAcessibilidade" '
                                   'style="display:none;"><a id="LnkServidores"')
        s_pedir = s.pedir
        s.pedir = lambda url, form=None, corpo_json=None: (
            (200, "text/html", escondido.encode()) if url.endswith("Default.aspx") else s_pedir(url, form, corpo_json))
        with self.assertRaisesRegex(SemConsulta, "menu Pessoal"):
            aos.coletar(ORGAO, 12, aos.Aos(BASE, s))
        # com o menu à vista, segue normal
        s = SessaoFalsa()
        visivel = INICIO.replace('<a id="LnkServidores"', '<li id="LnkMenuPessoal" class="fonteAcessibilidade">'
                                 '<a id="LnkServidores"')
        s_pedir2 = s.pedir
        s.pedir = lambda url, form=None, corpo_json=None: (
            (200, "text/html", visivel.encode()) if url.endswith("Default.aspx") else s_pedir2(url, form, corpo_json))
        linhas, _ = aos.coletar(ORGAO, 3, aos.Aos(BASE, s))
        self.assertTrue(linhas)

    def test_sem_exercicio_na_pagina_usa_o_ano_de_hoje(self):
        s = SessaoFalsa()
        a = aos.Aos(BASE, s)
        s_pedir = s.pedir
        s.pedir = lambda url, form=None, corpo_json=None: (
            (200, "text/html", INICIO.replace('value="2026"', 'value=""').encode()) if url.endswith("Default.aspx")
            else s_pedir(url, form, corpo_json))
        self.assertEqual(a.inicio(), ("2", aos.date.today().year))


if __name__ == "__main__":
    unittest.main()
