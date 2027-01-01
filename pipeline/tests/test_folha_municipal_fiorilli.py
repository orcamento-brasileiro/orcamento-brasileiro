"""Robô da Fiorilli sem rede: um portal SCPI falso que responde como o ASP.NET/DevExpress de verdade."""

import re
import unittest
import urllib.parse
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.robos import fiorilli

COLS = [(3, "REFERENCIA_NOME", 1), (4, "NOME", 1), (5, "CPF", 0), (6, "PROVENTOS", 1), (8, "DESCONTOS", 1),
        (10, "LIQUIDO", 1), (12, "CARGO", 1), (14, "VINCULO", 1)]
NOMES_MES = dict(enumerate(["Janeiro", "Fevereiro", "Mar&#231;o", "Abril", "Maio", "Junho", "Julho", "Agosto",
                            "Setembro", "Outubro", "Novembro", "Dezembro"], start=1))
FOLHA = {  # mês -> linhas (nome, cargo, proventos, líquido, referência)
    11: [("ANA", "VEREADOR", "8.000,00", "6.500,10", "Folha Mensal - Novembro"),
         ("BIA", "VEREADORA PRESIDENTE", "9.000,00", "7.000,00", "Folha Mensal - Novembro"),
         ("CAIO", "ASSESSOR DE VEREADOR", "3.000,00", "2.700,00", "Folha Mensal - Novembro"),
         ("DUDA", "VEREADOR", "8.000,00", "6.500,10", "Folha Mensal - Novembro"),
         ("ENZO", "VEREADOR", "8.000,00", "6.500,10", "Folha Mensal - Novembro"),
         ("ENZO", "VEREADOR", "4.000,00", "4.000,00", "13º Salário"),
         ("GIL", "PRESIDENTE DA CAMARA", "9.000,00", "7.000,00", "Folha Mensal - Novembro"),
         ("HUGO", "MOTORISTA", "2.000,00", "1.800,00", "Folha Mensal - Novembro")],
    10: [("ANA", "VEREADOR", "8.000,00", "6.500,10", "Folha Mensal - Outubro")],
    9: [("ANA", "VEREADOR", "7.500,00", "6.000,00", "Folha Mensal - Setembro")],
}
POR_PAGINA = 3


def _grade(linhas, pagina=0):
    vis = [c for c in COLS if c[2]]
    cab = "".join(f'<td id="gridPessoal_DX-GST-col{i}" class="dxgvHeader"><table><tr><td>{n}</td></tr></table></td>'
                  for i, n, _ in vis)
    trecho = linhas[pagina * POR_PAGINA:(pagina + 1) * POR_PAGINA]
    corpo = ""
    for j, (nome, cargo, prov, liq, ref) in enumerate(trecho):
        vals = {"REFERENCIA_NOME": ref, "NOME": nome, "PROVENTOS": prov, "DESCONTOS": "1,00", "LIQUIDO": liq,
                "CARGO": cargo.replace("Ç", "&#199;"), "VINCULO": "ELETIVO"}
        tds = "".join(f'<td class="dxgv"><div style="height:0px;"></div>{vals[n]}</td>' for _, n, _ in vis)
        corpo += f'<tr id="gridPessoal_DXDataRow{j}" class="dxgvDataRow">{tds}</tr>'
    paginas = max(1, -(-len(linhas) // POR_PAGINA))
    estado = f"estado-{len(linhas)}-{pagina}"
    script = ("var dxo = new ASPxClientGridView('gridPessoal');\n"
              + "".join(f"dxo.CreateColumn('',{i},'{n}',{v},'');\n" for i, n, v in COLS)
              + f"dxo.pageCount={paginas};\ndxo.keys=[];\n")
    return (f'<table id="gridPessoal"><tr id="gridPessoal_DXHeadersRow">{cab}</tr>{corpo}</table>'
            f'<input type="hidden" name="gridPessoal$CallbackState" value="{estado}" />'
            f"<script>{script}</script>")


def _pagina(mes, folha=None, ano=2026):
    folha = FOLHA if folha is None else folha
    return f"""<html><form>
<input type="hidden" name="__VIEWSTATE" value="vs{mes}" />
<input type="hidden" name="__EVENTVALIDATION" value="ev{mes}" />
<input type="radio" name="TipoRef" value="rbPesqTodas" checked="checked" />
<input type="radio" name="TipoRef" value="rbTipoRefMensal" />
<input type="hidden" name="cmbMes_VI" value="{mes:02d}" />
<input name="cmbMes" value="{NOMES_MES[mes]}" />
<input type="hidden" name="gridPessoal$DXFREditorcol20$DDD$C" value="" />
<input type="submit" name="btnPesquisar" value="Pesquisar" />
<span id="lblMes">Servidores Ativos - M&#234;s de Refer&#234;ncia: {NOMES_MES[mes]} de {ano}</span>
<script id="dxis_1" src="/Transparencia/DXR.axd?r=1_32-U4tE2" type="text/javascript"></script>
{_grade(folha.get(mes, []))}
</form></html>"""


def _js(s):
    return s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")


class SessaoFalsa:
    """Guarda o mês aberto, como a sessão do portal, e responde aos três tipos de pedido."""

    def __init__(self, mes_inicial=11, erro_callback=False, folhas=None):
        self.mes, self.ano = mes_inicial, 2026
        self.folhas = folhas or {2026: FOLHA}  # ano -> mês -> linhas
        self.erro_callback = erro_callback
        self.pedidos = []
        self.url_final = ""

    def pedir(self, url, form=None, tentativas=None, tempo=None):
        self.url_final = url
        self.pedidos.append((url, dict(form) if form else None))
        if not url.endswith("Servidores.aspx"):
            return 404, "nada"
        if form is None:
            return 200, _pagina(self.mes, self.folhas.get(self.ano, {}), self.ano)
        if "btnPesquisar" in form:
            assert form["__VIEWSTATE"] == f"vs{self.mes}"
            self.mes = int(form["cmbMes_VI"])
            return 200, _pagina(self.mes, self.folhas.get(self.ano, {}), self.ano)
        assert form["__CALLBACKID"] == "gridPessoal"
        assert form["gridPessoal$DXFREditorcol20$DDD$C"], "o calendário vazio dá erro no portal de verdade"
        assert form["DXScript"] == "1_32"
        if self.erro_callback:
            return 200, "4|ev99/*DX*/({'error':{'message':'startIndex n\\u00e3o pode'},'result':'','id':0})"
        param = form["__CALLBACKPARAM"]
        m = re.fullmatch(r"c0:GB\|(\d+);(.*);", param)
        assert m and int(m.group(1)) == len(m.group(2)), param
        args, resto = [], m.group(2)
        while resto:
            n, resto = resto.split("|", 1)
            args.append(resto[:int(n)])
            resto = resto[int(n):]
        linhas = self.folhas.get(self.ano, {}).get(self.mes, [])
        if args[0] == "APPLYCOLUMNFILTER":
            assert args[1] == "12"
            linhas = [x for x in linhas if args[2] in x[1]]
            pagina = 0
            self.filtro = linhas
        else:
            assert args[0] == "GOTOPAGE"
            assert form["gridPessoal$CallbackState"].startswith("estado-"), "paginar usa o estado do filtro"
            linhas, pagina = self.filtro, int(args[1])
        corpo = _grade(linhas, pagina)
        ev = "evNOVA"
        return 200, f"{len(ev)}|{ev}/*DX*/({{'result':'{_js(corpo)}','id':0}})"


class TrocaAno(SessaoFalsa):
    """Abre no exercício `abre` e troca de ano como a página inicial; o mês aberto continua o mesmo. Com `sem_mes`, a
    consulta abre em "à Pesquisar..." até alguém escolher o mês. `trocas` guarda os exercícios pedidos."""

    def __init__(self, abre, sem_mes=False, **k):
        super().__init__(**k)
        self.ano, self.sem_mes, self.pesquisou = abre, sem_mes, False
        self.pedido, self.trocas = None, []

    def pedir(self, url, form=None, **kw):
        if url.endswith("Default.aspx"):
            return 200, '<input type="hidden" id="hfCodigoEntidade" value="1" /><span id="lblNome">CÂMARA</span>'
        if url.endswith("TrocarEntidadeExercicio.aspx"):
            if form:
                assert form["btnOk"] == "OK" and form["cmbEntidadeContabil_VI"] == "1"
                self.pedido = form["cmbExercicio_VI"]
            return 200, '<input type="hidden" name="__VIEWSTATE" value="x" />'
        if url.endswith("RecuperarDados"):
            assert kw["json_"] == {"strLnkButtonID": "LnkServidores", "strExercicio": self.pedido, "strEmpresa": "1"}
            self.ano, self.pesquisou = int(self.pedido), False
            self.trocas.append(self.ano)
            return 200, '{"d":0}'
        if form and "btnPesquisar" in form:
            self.pesquisou = True
        st, p = super().pedir(url, form, **kw)
        if self.sem_mes and not self.pesquisou:
            p = re.sub(r"(Refer&#234;ncia:) .*?</span>", r"\1 &#224; Pesquisar...</span>", p)
        return st, p


def hoje(ano, mes, dia, robo=fiorilli):
    """O dia de hoje para o robô."""
    class Hoje(date):
        @classmethod
        def today(cls):
            return cls(ano, mes, dia)
    return mock.patch.object(robo, "date", Hoje)


ORGAO = {"uf": "SP", "municipio": "Teste", "orgao": "camara", "ibge": "3500000", "empresa": "fiorilli",
         "link": "http://1.2.3.4:8079/TransparenciaCamara/Default.aspx?AcessoIndividual=LnkServidores"}


class Fiorilli(unittest.TestCase):
    def coletar(self, sessao, meses=12):
        f = fiorilli.Fiorilli(fiorilli.base(ORGAO["link"]), http=sessao)
        return fiorilli.coletar(ORGAO, meses, f)

    def test_base_do_link(self):
        self.assertEqual(fiorilli.base(ORGAO["link"]), "http://1.2.3.4:8079/TransparenciaCamara/")
        self.assertEqual(fiorilli.base("https://a.net/transparencia/#"), "https://a.net/transparencia/")
        self.assertEqual(fiorilli.base("http://1.2.3.4:8079//transparenciacamara/"),
                         "http://1.2.3.4:8079/transparenciacamara/")
        self.assertEqual(fiorilli.base("htpp://x.rj.gov.br:8079/transparencia/"), "http://x.rj.gov.br:8079/transparencia/")
        self.assertEqual(fiorilli.base("portal.ddns.net:8079/transparencia"), "http://portal.ddns.net:8079/transparencia/")
        self.assertEqual(fiorilli.base("http://a/transparencia/Servidores.aspx"), "http://a/transparencia/")

    def test_valores_no_formato_do_brasil_e_dos_eua(self):
        for texto, valor in [("3.990,00", 3990.0), ("3,990.00", 3990.0), ("R$ 18.952,10", 18952.1),
                             ("47,229.56", 47229.56), ("1.234.567,8", 1234567.8), ("605", 605.0),
                             ("24.000", 24000.0), ("367.38", 367.38), ("0,00", 0.0), ("", None)]:
            self.assertEqual(fiorilli._num(texto), valor, texto)

    def test_parametro_do_callback(self):
        self.assertEqual(fiorilli.parametro("APPLYCOLUMNFILTER", "12", "VEREAD"),
                         "c0:GB|32;17|APPLYCOLUMNFILTER2|126|VEREAD;")
        self.assertEqual(fiorilli.parametro("GOTOPAGE", "5"), "c0:GB|13;8|GOTOPAGE1|5;")

    def test_coleta_os_eleitos_mes_a_mes(self):
        s = SessaoFalsa()
        linhas, resumo = self.coletar(s)
        nov = [x for x in linhas if x.competencia == "2026-11"]
        # ANA, BIA, DUDA, ENZO (2 linhas: mensal e 13º), GIL; sem o assessor nem o motorista
        self.assertEqual(sorted((x.nome, x.situacao[:5]) for x in nov),
                         [("ANA", "Folha"), ("BIA", "Folha"), ("DUDA", "Folha"), ("ENZO", "13º S"), ("ENZO", "Folha"),
                          ("GIL", "Folha")])
        self.assertTrue(all(x.mandato == "vereador" for x in linhas))
        ana = [x for x in linhas if x.nome == "ANA"]
        self.assertEqual([(x.competencia, x.bruto, x.liquido) for x in ana],
                         [("2026-11", 8000.0, 6500.1), ("2026-10", 8000.0, 6500.1), ("2026-09", 7500.0, 6000.0)])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR; VEREADORA PRESIDENTE")
        self.assertEqual(linhas[0].fonte, "http://1.2.3.4:8079/TransparenciaCamara/Servidores.aspx")
        self.assertNotIn("CPF", str(linhas))

    def test_so_pede_cargos_e_nao_repete_quem_aparece_em_dois_filtros(self):
        s = SessaoFalsa()
        linhas, _ = self.coletar(s, meses=1)
        filtros = [urllib.parse.unquote(f["__CALLBACKPARAM"]) for _, f in s.pedidos
                   if f and "APPLYCOLUMNFILTER" in f.get("__CALLBACKPARAM", "")]
        self.assertEqual([re.search(r"\|(\w+);$", x).group(1) for x in filtros], list(fiorilli.TERMOS))
        self.assertEqual(len([x for x in linhas if x.nome == "BIA"]), 1)  # VEREAD e PRESIDENTE
        # VEREAD acha 5 linhas eleitas + o assessor = 6: duas páginas de 3
        self.assertEqual(sum(1 for _, f in s.pedidos if f and "GOTOPAGE" in f.get("__CALLBACKPARAM", "")), 1)

    def test_nos_outros_meses_so_os_trechos_que_acharam_alguem(self):
        s = SessaoFalsa()
        self.coletar(s, meses=2)
        out = [re.search(r"\|(\w+);$", f["__CALLBACKPARAM"]).group(1) for _, f in s.pedidos
               if f and "APPLYCOLUMNFILTER" in f.get("__CALLBACKPARAM", "")]
        self.assertEqual(out[len(fiorilli.TERMOS):], ["VEREAD", "PRESIDENTE"])  # Câmara: sem PREFEIT

    def test_pula_mes_sem_folha_e_respeita_o_limite(self):
        s = SessaoFalsa(mes_inicial=12)  # dezembro aberto, mas sem folha
        linhas, resumo = self.coletar(s, meses=2)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-10", "2026-11"])

    def test_folha_vazia_no_ano_todo(self):
        s = SessaoFalsa(mes_inicial=8)  # agosto aberto; de agosto a janeiro não há folha
        with self.assertRaisesRegex(fiorilli.SemConsulta, "vazia"):
            self.coletar(s)

    def test_portal_com_erro_500(self):
        class Quebrado(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                self.url_final = url
                return 500, "Runtime Error"
        with self.assertRaises(ConnectionError):
            self.coletar(Quebrado())

    def test_consulta_em_servidores_teste(self):
        class Novo(SessaoFalsa):  # Servidores.aspx dá 500; a consulta está em ServidoresTeste.aspx
            def pedir(self, url, form=None, **kw):
                if url.endswith("/Servidores.aspx"):
                    self.url_final = url
                    return 500, "Erro no tempo de execução"
                if url.endswith("/Default.aspx"):
                    self.url_final = url
                    return 200, ('<a href="#" id="LnkServidores" LinkPagAlvo="Servidores.ASPX">Servidores</a>'
                                 "<input onclick=\"AbrePagina('ServidoresTeste.aspx', '900px');\" />")
                if url.endswith("/ServidoresTeste.aspx"):
                    r = super().pedir(url.replace("ServidoresTeste", "Servidores"), form)
                    self.url_final = url
                    return r
                return super().pedir(url, form)
        s = Novo()
        linhas, resumo = self.coletar(s)
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertTrue(any(x.mandato == "vereador" for x in linhas))

    def test_servidores_teste_so_com_registro_e_nome(self):
        class Reduzida(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                self.url_final = url
                if url.endswith("/Default.aspx"):
                    return 200, "<input onclick=\"AbrePagina('ServidoresTeste.aspx', '900px');\" />"
                if url.endswith("/ServidoresTeste.aspx"):
                    return 200, "new ASPxClientGridView('gridPessoal'); REGISTRO REFERENCIA NOME"
                return 500, "Erro no tempo de execução"
        with self.assertRaisesRegex(fiorilli.SemConsulta, "só mostra registro e nome"):
            self.coletar(Reduzida())

    def test_link_servidores_leva_para_outro_site_ou_para_nada(self):
        def portal(alvo):
            class Fora(SessaoFalsa):
                def pedir(self, url, form=None, **kw):
                    self.url_final = url
                    if url.endswith("/Default.aspx"):
                        return 200, f'<a href="#" id="LnkServidores" LinkPagAlvo="{alvo}">Servidores</a>'
                    return 500, "Erro no tempo de execução"
            return Fora()
        with self.assertRaisesRegex(fiorilli.SemConsulta, "outro site: http://www.camara.leg.br/folha.php"):
            self.coletar(portal("http://www.camara.leg.br/folha.php"))
        with self.assertRaisesRegex(fiorilli.SemConsulta, "página nenhuma"):
            self.coletar(portal(""))
        with self.assertRaisesRegex(ConnectionError, "500"):  # aponta para a consulta, que está quebrada
            self.coletar(portal("Servidores.ASPX"))

    def test_https_numa_porta_que_so_fala_http(self):
        class SoHttp(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                if url.startswith("https://"):
                    raise ConnectionError(f"{url}: <urlopen error [SSL: WRONG_VERSION_NUMBER] wrong version number>")
                return super().pedir(url, form)
        s = SoHttp()
        org = dict(ORGAO, link="https://1.2.3.4:8079/TransparenciaCamara/")
        linhas, resumo = fiorilli.coletar(org, 12, fiorilli.Fiorilli(fiorilli.base(org["link"]), http=s))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertTrue(all(u.startswith("http://") for u, f in s.pedidos[1:]))

    def test_endereco_interno_nao_e_visitado(self):
        for link in ("http://10.0.0.6:8079/transparencia/", "http://192.168.2.56:8079/transparencia/",
                     "http://localhost:8079/transparencia/", "http://fiorilli.santarita.intranet:8079/transparencia/"):
            s = SessaoFalsa()
            org = dict(ORGAO, link=link)
            with self.assertRaisesRegex(ConnectionError, "endereço interno"):
                fiorilli.coletar(org, 12, fiorilli.Fiorilli(fiorilli.base(link), http=s))
            self.assertEqual(s.pedidos, [], link)

    def test_porta_fechada_tenta_o_endereco_sem_a_porta(self):
        class Mudou(SessaoFalsa):  # a 8079 não aceita mais conexão; o portal está no https comum
            def alcancavel(self, url, tempo=15):
                return ":8079" not in url

            def pedir(self, url, form=None, **kw):
                if ":8079" in url or url.startswith("http://"):
                    raise ConnectionError(f"{url}: timed out")
                return super().pedir(url, form)
        s = Mudou()
        linhas, resumo = self.coletar(s)
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(linhas[0].fonte, "https://1.2.3.4/TransparenciaCamara/Servidores.aspx")

        class Morto(Mudou):
            def alcancavel(self, url, tempo=15):
                return False
        with self.assertRaisesRegex(ConnectionError, "não responde na porta 8079"):
            self.coletar(Morto())

    def test_erro_do_portal_no_callback(self):
        with self.assertRaises(ConnectionError):
            self.coletar(SessaoFalsa(erro_callback=True))

    def test_sem_a_consulta(self):
        class Nada(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                self.url_final = url
                return 200, "<html>portal de outra empresa</html>"
        with self.assertRaises(fiorilli.SemConsulta):
            self.coletar(Nada())

    def test_portal_que_so_abre_a_pagina_de_erro(self):
        class Erro(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                self.url_final = url.rsplit("/", 1)[0] + "/Erro.aspx"
                return 200, "<html>erro</html>"
        with self.assertRaises(ConnectionError):
            self.coletar(Erro())

    def test_coluna_de_cargo_com_outro_nome(self):
        def pagina(cols):
            return ("new ASPxClientGridView('gridPessoal');"
                    + "".join(f"dxo.CreateColumn('',{i},'{n}',{v},'');" for i, n, v in cols) + "dxo.keys=[];"
                    + "".join(f'<td id="gridPessoal_DX-GST-col{i}">' for i, _, v in cols if v))
        self.assertEqual(fiorilli.campo_cargo(pagina([(2, "NOME", 1), (7, "CARGOINICIO", 1)])), (7, "CARGOINICIO"))
        self.assertEqual(fiorilli.campo_cargo(pagina([(7, "CARGOINICIO", 1), (9, "CARGO", 1)])), (9, "CARGO"))
        self.assertEqual(fiorilli.campo_cargo(pagina([(9, "CARGO", 0), (4, "NOME", 1)])), None)

    def test_bruto_sem_a_coluna_de_proventos(self):
        self.assertEqual(fiorilli.bruto({"PROVENTOS": "1.000,50", "LIQUIDO": "900,00"}), 1000.5)
        self.assertEqual(fiorilli.bruto({"DESCONTOS": "1.234,56", "LIQUIDO": "8.765,44"}), 10000.0)
        self.assertIsNone(fiorilli.bruto({"LIQUIDO": "8.765,44"}))

    def test_portal_aberto_no_ano_seguinte_troca_o_exercicio(self):
        s = TrocaAno(abre=2027, folhas={2026: FOLHA})
        with hoje(2026, 12, 5):
            linhas, resumo = self.coletar(s, meses=1)
        self.assertTrue(linhas)
        self.assertEqual(s.trocas, [2026])
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_em_janeiro_o_ano_novo_sem_folha_nao_gasta_a_busca(self):
        """O exercício novo já abre, vazio: qualquer que seja o mês mostrado, a coleta chega aos meses do ano anterior."""
        for mes in (1, 11, 12):
            with self.subTest(mes=mes), hoje(2027, 1, 10):
                s = TrocaAno(abre=2027, mes_inicial=mes, folhas={2026: FOLHA})
                _, resumo = self.coletar(s, meses=3)
                self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))

    def test_em_janeiro_portal_que_abre_sem_mes(self):
        """A consulta abre em "à Pesquisar..." e o robô escolhe o mês. Com o portal ainda em 2026, janeiro não serve:
        pularia de fevereiro a dezembro. Com ele em 2027, a volta para 2026 também abre sem mês."""
        folhas = {2026: FOLHA | {1: FOLHA[10]}}
        for abre in (2026, 2027):
            with self.subTest(abre=abre), hoje(2027, 1, 10):
                _, resumo = self.coletar(TrocaAno(abre=abre, sem_mes=True, folhas=folhas), meses=3)
                self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))

    def test_camara_escolhe_a_entidade_pelo_nome(self):
        """Portal com prefeitura e Câmara na lista (Aramina/SP): a Câmara pede a entidade da Câmara."""
        lista = ('<table id="cmbEntidadeContabil_DDD_L_LBT"><tr><td class="dxeListBoxItem_DevEx">&nbsp;</td></tr>'
                 '<tr><td class="dxeListBoxItem_DevEx">CAMARA MUNICIPAL DE &nbsp;TESTE</td></tr>'
                 '<tr><td class="dxeListBoxItem_DevEx">PREFEITURA MUNICIPAL DE TESTE</td></tr></table>'
                 "<script>dxo = new ASPxClientListBox('cmbEntidadeContabil_DDD_L'); dxo.itemsValue=['2','1'];</script>")
        self.assertEqual(fiorilli.entidades(lista), [("2", "CAMARA MUNICIPAL DE  TESTE"),
                                                     ("1", "PREFEITURA MUNICIPAL DE TESTE")])

        prefeitura = {2026: {11: [("ZECA", "PREFEITO MUNICIPAL", "20.000,00", "15.000,00", "Folha Mensal - Novembro"),
                                  ("HUGO", "MOTORISTA", "2.000,00", "1.800,00", "Folha Mensal - Novembro")]}}

        class Compartilhado(SessaoFalsa):
            pediu = None

            def pedir(self, url, form=None, **kw):
                if url.endswith("Default.aspx"):
                    return 200, '<input type="hidden" id="hfCodigoEntidade" value="1" /><span id="lblNome">PREFEITURA</span>'
                if url.endswith("TrocarEntidadeExercicio.aspx"):
                    if form:
                        self.pediu = (form["cmbEntidadeContabil_VI"], form["cmbEntidadeContabil"])
                    return 200, '<input type="hidden" name="__VIEWSTATE" value="x" />' + lista
                if url.endswith("RecuperarDados"):
                    if self.pediu and self.pediu[0] == "2":
                        self.folhas = {2026: FOLHA}  # agora a folha da Câmara
                    return 200, '{"d":0}'
                return super().pedir(url, form, **kw)
        s = Compartilhado(folhas=prefeitura)
        linhas, _ = self.coletar(s, meses=1)
        self.assertEqual(s.pediu, ("2", "CAMARA MUNICIPAL DE  TESTE"))
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertNotIn("ZECA", {x.nome for x in linhas})

    def test_tabela_vazia_ate_escolher_o_exercicio(self):
        """Câmara de Bofete/SP: todos os meses do ano vêm vazios até a escolha do exercício."""
        class Travado(SessaoFalsa):
            def pedir(self, url, form=None, **kw):
                if url.endswith("Default.aspx"):
                    return 200, '<input type="hidden" id="hfCodigoEntidade" value="1" /><span id="lblNome">CAMARA</span>'
                if url.endswith("TrocarEntidadeExercicio.aspx"):
                    return 200, '<input type="hidden" name="__VIEWSTATE" value="x" />'
                if url.endswith("RecuperarDados"):
                    self.folhas = {2026: FOLHA}
                    return 200, '{"d":0}'
                return super().pedir(url, form, **kw)
        linhas, resumo = self.coletar(Travado(folhas={2026: {}}), meses=3)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)

    def test_camara_com_vereadores_nao_troca_a_entidade(self):
        s = SessaoFalsa()
        self.coletar(s, meses=1)
        self.assertFalse([u for u, _ in s.pedidos if "TrocarEntidade" in u])

    def test_volta_para_o_ano_anterior(self):
        class DoisAnos(SessaoFalsa):
            trocou = None

            def pedir(self, url, form=None, **kw):
                if url.endswith("Default.aspx"):
                    return 200, '<input type="hidden" id="hfCodigoEntidade" value="7" /><span id="lblNome">C&#194;MARA</span>'
                if url.endswith("TrocarEntidadeExercicio.aspx"):
                    if form:
                        assert form["cmbEntidadeContabil"] == "CÂMARA"
                        self.trocou = int(form["cmbExercicio_VI"])
                    return 200, '<input type="hidden" name="__VIEWSTATE" value="x" />'
                if url.endswith("RecuperarDados"):
                    if self.trocou == int(kw["json_"]["strExercicio"]):
                        # no mesmo ano o portal fica no mês aberto; no anterior, reabre em novembro
                        self.ano, self.mes = self.trocou, (self.mes if self.trocou == self.ano else 11)
                    return 200, '{"d":0}'
                return super().pedir(url, form, **kw)
        folhas = {2026: {2: FOLHA[11], 1: FOLHA[10]},
                  2025: {12: [("ANA", "VEREADOR", "7.000,00", "5.000,00", "Folha Mensal - Dezembro")],
                         11: [("ANA", "VEREADOR", "7.000,00", "5.000,00", "Folha Mensal - Novembro")]}}
        s = DoisAnos(mes_inicial=2, folhas=folhas)
        linhas, resumo = self.coletar(s, meses=3)
        ana = [(x.competencia, x.bruto) for x in linhas if x.nome == "ANA"]
        self.assertEqual(ana, [("2026-02", 8000.0), ("2026-01", 8000.0), ("2025-12", 7000.0)])
        self.assertEqual(resumo["meses_publicados"], 3)

    def test_para_quando_o_portal_nao_mostra_o_ano_anterior(self):
        s = SessaoFalsa(mes_inicial=2, folhas={2026: {2: FOLHA[11], 1: FOLHA[10]}})
        linhas, resumo = self.coletar(s, meses=12)  # a troca não acha a página inicial: fica só 2026
        self.assertEqual(resumo["meses_publicados"], 2)

    def test_resposta_do_callback(self):
        ev, corpo, erro = fiorilli.ler_callback("3|abc/*DX*/({'result':'<td>A\\'B\\r\\n</td>','id':0})")
        self.assertEqual((ev, corpo, erro), ("abc", "<td>A'B\r\n</td>", None))


if __name__ == "__main__":
    unittest.main()


class SemCargoPeloNome(unittest.TestCase):
    """Tabela sem a coluna do cargo (Bragança Paulista, Rio das Pedras): os eleitos vêm pelo nome, da lista do TSE."""

    def setUp(self):
        global COLS
        self.cols, self.eleitos = COLS, fiorilli.eleitos_2024
        COLS = [c if c[1] != "CARGO" else (12, "CARGO", 0) for c in COLS]  # o cargo existe, mas escondido
        fiorilli.eleitos_2024 = lambda uf, municipio: [
            ("VEREADOR", "ANA"), ("VEREADOR", "Duda"), ("VEREADOR", "ÉNZO"), ("VEREADOR", "ZECA"),
            ("PREFEITO", "HUGO")]  # HUGO é prefeito, mas a coleta é da Câmara: não entra

        class PorNome(SessaoFalsa):
            def pedir(s, url, form=None, **kw):
                if form and form.get("__CALLBACKID") == "gridPessoal":
                    param = form["__CALLBACKPARAM"]
                    if "APPLYCOLUMNFILTER" in param:
                        args, resto = [], re.fullmatch(r"c0:GB\|(\d+);(.*);", param).group(2)
                        while resto:
                            n, resto = resto.split("|", 1)
                            args.append(resto[:int(n)])
                            resto = resto[int(n):]
                        assert args[1] == "4", "o filtro vai na coluna NOME"
                        nome = args[2]
                        linhas = [x for x in s.folhas[s.ano].get(s.mes, [])
                                  if fiorilli.so_letras(nome) in fiorilli.so_letras(x[0])]
                        s.filtro, s.pedidos = linhas, s.pedidos + [(url, dict(form))]
                        corpo = _grade(linhas, 0)
                        return 200, f"5|evNOVA/*DX*/({{'result':'{_js(corpo)}','id':0}})"
                return SessaoFalsa.pedir(s, url, form, **kw)
        folha = {11: FOLHA[11] + [("ANA MARIA", "PROFESSORA", "4.000,00", "3.500,00", "Folha Mensal - Novembro")],
                 10: FOLHA[10]}
        self.s = PorNome(folhas={2026: folha})

    def tearDown(self):
        global COLS
        COLS, fiorilli.eleitos_2024 = self.cols, self.eleitos

    def test_acha_os_eleitos_pelo_nome_exato(self):
        f = fiorilli.Fiorilli(fiorilli.base(ORGAO["link"]), http=self.s)
        linhas, resumo = fiorilli.coletar(ORGAO, 2, f)
        self.assertEqual(sorted((x.competencia, x.nome, x.situacao[:5]) for x in linhas),
                         [("2026-10", "ANA", "Folha"), ("2026-11", "ANA", "Folha"), ("2026-11", "DUDA", "Folha"),
                          ("2026-11", "ENZO", "13º S"), ("2026-11", "ENZO", "Folha")])
        self.assertTrue(all(x.mandato == "vereador" and x.cargo == "VEREADOR (pelo nome, TSE 2024)" for x in linhas))
        self.assertEqual(resumo["cargos"], "VEREADOR (pelo nome, TSE 2024)")

    def test_sem_lista_do_tse_continua_sem_consulta(self):
        fiorilli.eleitos_2024 = lambda uf, municipio: []
        f = fiorilli.Fiorilli(fiorilli.base(ORGAO["link"]), http=self.s)
        with self.assertRaises(fiorilli.SemConsulta):
            fiorilli.coletar(ORGAO, 2, f)
