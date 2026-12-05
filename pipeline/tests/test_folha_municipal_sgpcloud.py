"""Robô da SGP Cloud sem rede: a escolha do portal pelo link, a parte da Fiorilli e um SGP PSE falso (Piraí)."""

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fiorilli, sgpcloud

ORGAO = {"uf": "RJ", "municipio": "Piraí", "orgao": "camara", "ibge": "3304003",
         "link": "https://cm-pirai.sgpcloud.com.br/sgp/pse/demonstrativolistapagamentos/pesquisa"}

ETAPA1 = """<html><form method="post"><select name="mes_pagamento"><option value="">Selecione</option>
<option value="01">Janeiro</option></select>
<select name="tipo_beneficiario" id="tipo_beneficiario"><option value="1">Ativos</option>
<option value="2">Inativos</option><option value="5">Agente Pol&iacute;tico</option></select>
<input name="inputTipoFolha[0][checked]" type="checkbox" value="0" checked="checked"/>
<input name="inputTipoFolha[0][cod_tipo_folha]" id="x" type="hidden" value="1"/>
<input name="inputTipoFolha[1][checked]" type="checkbox" value="1" checked="checked"/>
<input name="inputTipoFolha[1][cod_tipo_folha]" id="y" type="hidden" value="4"/>
<input type="hidden" name="viewstate" value="VS123" id="viewstate"></form></html>"""

VAZIO = ETAPA1.replace("<form", '<ul class="errors"><li>Nenhum pagamento encontrado.</li></ul><form')

FOLHA = {  # (ano, mês) -> linhas (matrícula, nome, cargo, tipo da folha, bruto, líquido)
    (2026, 11): [("1-1", "Ana Souza", "Vereador.", "Normal", "R$10.152,41", "R$7.605,02"),
                 ("1-2", "Bia Lima", "Vereador", "Normal", "R$10.152,41", "R$6.000,00"),
                 ("1-3", "Caio Reis", "Assessor", "Normal", "R$3.000,00", "R$2.700,00")],
    (2026, 10): [("1-1", "Ana Souza", "Vereador.", "Normal", "R$10.152,41", "R$7.605,02"),
                 ("1-1", "Ana Souza", "Vereador.", "13º Salário", "R$5.076,20", "R$5.000,00")],
}


def _tabela(linhas, paginas=1):
    cab = ["Matrícula", "Nome do servidor", "Cargo/Função", "Lotação", "Situação", "Tipo da Folha",
           "Tipo de beneficiário", "Salário bruto", "Salário líquido"]
    th = '<th style="display:none;"/>' + "".join(f"<th>{c}</th>" for c in cab)
    trs = ""
    for i, (mat, nome, cargo, tipo, bruto, liq) in enumerate(linhas):
        oculto = (f'<td style="display:none;"><label for="p-{i}"/><input name="inputPagamento[{i}][checked]" '
                  f'type="radio" value="{i}"/><input name="inputPagamento[{i}][id_matricula]" type="hidden" '
                  f'value="{mat}"/></td>')
        vals = [mat, nome, cargo, "Agente Pol&iacute;tico", "Pr&oacute;prio", tipo, "Agente Político", bruto, liq]
        trs += "<tr>" + oculto + "".join(f'<td class="datatype string"><label for="p-{i}">{v}</label></td>'
                                         for v in vals) + "</tr>"
    return (f'<p>Etapa 2 de 2</p><div class="pagination"><p><span> Página 1 de {paginas}</span></p></div>'
            f'<table id="inputPagamento" class="defaultTableClass"><input type="text" name="filtro_opcional"/>'
            f"<caption>Lista</caption><thead>{th}</thead><tbody>{trs}</tbody></table>")


class SessaoFalsa:
    def __init__(self, folha=None, etapa1=ETAPA1, paginas=1):
        self.folha = FOLHA if folha is None else folha
        self.etapa1, self.paginas = etapa1, paginas
        self.pedidos = []

    def pedir(self, url, form=None):
        self.pedidos.append((url, form))
        if form is None:
            return 200, self.etapa1
        linhas = self.folha.get((int(form["ano_pagamento"]), int(form["mes_pagamento"])))
        return 200, _tabela(linhas, self.paginas) if linhas else VAZIO


class TipoDePortal(unittest.TestCase):
    def test_links_do_orgaos_csv(self):
        fio = ["https://portal.sgpcloud.net:9149/transparenciaCAMARA/",
               "https://portal.sgpcloud.net:9093/transparencia/Default.aspx",
               "https://portal.sgpcloud.net:9030/transparenciaCamara/?AcessoIndividual=LnkServidores",
               "https://portal.sgpcloud.net:9047/Transparenciacamara/",
               "https://santaritasapucaipm.sgpcloud.net:18079/Transparencia/",
               "https://portal.sgpcloud.net:9121/transparencia/#"]
        for link in fio:
            self.assertEqual(sgpcloud.tipo_de_portal(link), "fiorilli", link)
        self.assertEqual(sgpcloud.tipo_de_portal(ORGAO["link"]), "pse")
        with self.assertRaises(SemConsulta):  # Câmara de Munhoz: portal da União
            sgpcloud.tipo_de_portal("https://transparencia.sgpcloud.net:9317/portal/0184301?s=servidores")


NOMES_MES = {11: "Novembro", 10: "Outubro"}
CAMARA = {  # mês -> linhas (nome, cargo, proventos, líquido)
    11: [("ANA", "VEREADOR", "4.197,18", "3.804,93"), ("BIA", "PRESIDENTE DA CAMARA", "4.197,18", "3.804,93"),
         ("CAIO", "VICE PRESIDENTE DA CAMARA", "4.197,18", "3.000,00"),
         ("DUDA", "AGENTE PUBLICO - VEREADOR", "4.197,18", "3.100,00"),
         ("EVA", "ASSESSOR DO PRESIDENTE", "3.000,00", "2.700,00")],
    10: [("ANA", "VEREADOR", "4.197,18", "3.804,93")],
}


class FiorilliFalso:
    """Só o que o laço do sgpcloud usa: a página (mês e colunas), a troca de mês e a busca por cargo."""

    def __init__(self, folha):
        self.folha, self.mes, self.url = folha, 11, "https://portal.sgpcloud.net:9047/Transparenciacamara/Servidores.aspx"
        self.buscas = []

    @property
    def pagina(self):
        cols = [(4, "NOME"), (11, "CARGO"), (22, "PROVENTOS"), (40, "LIQUIDO"), (3, "REFERENCIA_NOME")]
        script = ("var dxo = new ASPxClientGridView('gridPessoal');"
                  + "".join(f"dxo.CreateColumn('',{i},'{n}',1,'');" for i, n in cols) + "dxo.keys=[];")
        cab = "".join(f'<td id="gridPessoal_col{i}"></td>' for i, _ in cols)
        linha = '<tr id="gridPessoal_DXDataRow0"></tr>' if self.folha.get(self.mes) else ""
        return (f"<span>Servidores Ativos - M&#234;s de Refer&#234;ncia: {NOMES_MES.get(self.mes, 'Setembro')} "
                f"de 2026</span><table>{cab}{linha}</table><script>{script}</script>")

    def abrir(self):
        return self.pagina

    def trocar_mes(self, mes):
        self.mes = mes

    def trocar_exercicio(self, ano):
        pass

    def buscar(self, termo, cargo, cols):
        self.buscas.append((self.mes, termo))
        return [{"NOME": n, "CARGO": c, "PROVENTOS": p, "LIQUIDO": liq,
                 "REFERENCIA_NOME": f"Folha Mensal - {NOMES_MES[self.mes]}"}
                for n, c, p, liq in self.folha.get(self.mes, []) if termo in c]


class ParteFiorilli(unittest.TestCase):
    ORGAO = {"uf": "MG", "municipio": "Poço Fundo", "orgao": "camara", "ibge": "3151305",
             "link": "https://portal.sgpcloud.net:9047/Transparenciacamara/"}

    def test_cargos_da_mesa_contam_como_vereador_so_na_camara(self):
        for c in ("VICE PRESIDENTE DA CAMARA", "VICE-PRESIDENTE DA CÂMARA MUNICIPAL", "AGENTE PUBLICO - VEREADOR"):
            self.assertEqual(sgpcloud.eleito(c, "camara"), "vereador", c)
            self.assertIsNone(sgpcloud.eleito(c, "prefeitura"), c)
        self.assertEqual(sgpcloud.eleito("VICE-PREFEITO", "prefeitura"), "vice-prefeito")
        self.assertIsNone(sgpcloud.eleito("ASSESSOR DO PRESIDENTE", "camara"))

    def test_coleta_com_o_laco_proprio(self):
        f = FiorilliFalso(CAMARA)
        linhas, resumo = sgpcloud.coletar_fiorilli(self.ORGAO, 2, f)
        nov = sorted(x.nome for x in linhas if x.competencia == "2026-11")
        self.assertEqual(nov, ["ANA", "BIA", "CAIO", "DUDA"])  # BIA e CAIO aparecem em dois trechos, uma vez só
        self.assertEqual({x.empresa for x in linhas}, {"sgpcloud"})
        caio = [x for x in linhas if x.nome == "CAIO"][0]
        self.assertEqual((caio.mandato, caio.bruto, caio.liquido, caio.situacao),
                         ("vereador", 4197.18, 3000.0, "Folha Mensal - Novembro"))
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertIn("VICE PRESIDENTE DA CAMARA", resumo["cargos"])


MES_NOV = 'Servidores Ativos - M&#234;s de Refer&#234;ncia: Novembro de 2026'
GRADE = '<table id="gridPessoal"></table>'


class SessaoFiorilliFalsa:
    """Responde Servidores.aspx com 500 até a página inicial e o RecuperarDados serem chamados."""

    def __init__(self, erro_sem_sessao=True, sem_mes=False):
        self.erro_sem_sessao, self.sem_mes = erro_sem_sessao, sem_mes
        self.sessao, self.pedidos, self.url_final = False, [], ""

    def pedir(self, url, form=None, tentativas=None, tempo=None, json_=None):
        self.pedidos.append((url.rsplit("/", 1)[-1], form is not None, json_ is not None))
        self.url_final = url
        if url.endswith("Default.aspx"):
            return 200, '<input type="hidden" id="hfCodigoEntidade" value="1" />'
        if url.endswith("RecuperarDados"):
            self.sessao = True
            return 200, '{"d":0}'
        if self.erro_sem_sessao and not self.sessao:
            return 500, "erro"
        if self.sem_mes and form is None:
            return 200, f"<span>Servidores Ativos - M&#234;s de Refer&#234;ncia: &#224; Pesquisar...</span>{GRADE}"
        return 200, f"<span>{MES_NOV}</span>{GRADE}"


class ParteFiorilliCorrecoes(unittest.TestCase):
    def test_botao_no_meio_da_linha_nao_desalinha(self):
        botao = '<td id="gridPessoal_tccell0_{}" class="dxgv"><img src="x.png" /></td>'
        cel = '<td class="dxgv"><div style="height:0px;"></div>{}</td>'
        tr = ('<tr id="gridPessoal_DXDataRow0" class="dxgvDataRow">' + botao.format(41)
              + "".join(cel.format(v) for v in ["Folha Mensal", "ROSIEL", "PREFEITO MUNICIPAL", "01/01/2025"])
              + botao.format(42) + "".join(cel.format(v) for v in ["GABINETE", "19.810,10"]) + "</tr>")
        cols = ["REFERENCIA_NOME", "NOME", "CARGO", "DATAADMISSAO", "UNIDADE", "PROVENTOS"]
        r = sgpcloud.linhas_da_tabela(tr, cols)[0]
        self.assertEqual((r["NOME"], r["CARGO"], r["PROVENTOS"]), ("ROSIEL", "PREFEITO MUNICIPAL", "19.810,10"))
        # o robô da Fiorilli, sozinho, corta as duas células de botão do começo e desalinha
        self.assertEqual(fiorilli.linhas_da_tabela(tr, cols)[0]["CARGO"], "01/01/2025")

    def test_erro_500_abre_a_sessao_pela_pagina_inicial(self):
        s = SessaoFiorilliFalsa()
        f = sgpcloud.FiorilliSgp("https://portal.sgpcloud.net:9166/transparencia/", s)
        p = f.abrir()
        self.assertEqual(fiorilli.mes_da_pagina(p), (2026, 11))
        # o robô da Fiorilli já tenta Default.aspx uma vez; sem RecuperarDados o 500 volta, e aí o da SGP grava a
        # entidade e o ano (RecuperarDados) e abre de novo
        self.assertEqual([x[0] for x in s.pedidos],
                         ["Servidores.aspx", "Default.aspx", "Servidores.aspx",
                          "Default.aspx", "RecuperarDados", "Servidores.aspx"])

    def test_pagina_sem_mes_pesquisa_o_mes_corrente(self):
        s = SessaoFiorilliFalsa(erro_sem_sessao=False, sem_mes=True)
        f = sgpcloud.FiorilliSgp("https://portal.sgpcloud.net:9166/transparencia/", s)
        p = f.abrir()
        self.assertEqual(fiorilli.mes_da_pagina(p), (2026, 11))
        self.assertEqual(s.pedidos[-1], ("Servidores.aspx", True, False))  # o POST do botão Pesquisar


class Pse(unittest.TestCase):
    def test_coleta_so_agente_politico_e_eleitos(self):
        s = SessaoFalsa()
        linhas, resumo = sgpcloud.coletar_pse(ORGAO, 2, s, hoje=date(2026, 12, 5))
        # dezembro vazio, depois novembro e outubro
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["cargos"], "Vereador; Vereador.")
        self.assertEqual(len(linhas), 4)  # o assessor fica de fora
        ana = [x for x in linhas if x.nome == "Ana Souza" and x.competencia == "2026-11"][0]
        self.assertEqual((ana.mandato, ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         ("vereador", 10152.41, 7605.02, "Normal", "sgpcloud"))
        self.assertEqual(ana.fonte, ORGAO["link"])
        self.assertEqual(ana.ibge, 3304003)
        # o 13º vem em linha própria, com o tipo da folha em `situacao`
        self.assertEqual(sorted(x.situacao for x in linhas if x.competencia == "2026-10"), ["13º Salário", "Normal"])
        posts = [f for _, f in s.pedidos if f]
        self.assertTrue(all(f["tipo_beneficiario"] == "5" and f["viewstate"] == "VS123" for f in posts))
        self.assertEqual((posts[0]["inputTipoFolha[1][checked]"], posts[0]["inputTipoFolha[1][cod_tipo_folha]"]),
                         ("1", "4"))
        self.assertEqual([(f["ano_pagamento"], f["mes_pagamento"]) for f in posts],
                         [("2026", "12"), ("2026", "11"), ("2026", "10")])
        self.assertFalse(any("matr" in k.lower() for k in vars(linhas[0])))  # matrícula não é guardada

    def test_vira_o_ano(self):
        s = SessaoFalsa(folha={(2025, 12): FOLHA[(2026, 11)], (2026, 1): FOLHA[(2026, 11)]})
        linhas, resumo = sgpcloud.coletar_pse(ORGAO, 2, s, hoje=date(2026, 1, 20))
        self.assertEqual(resumo["ultimo_mes"], "2026-01")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2025-12", "2026-01"])

    def test_sem_pagamento_em_nenhum_mes(self):
        with self.assertRaises(SemConsulta):
            sgpcloud.coletar_pse(ORGAO, 2, SessaoFalsa(folha={}), hoje=date(2026, 12, 5))

    def test_sem_tipo_agente_politico(self):
        sem = ETAPA1.replace('<option value="5">Agente Pol&iacute;tico</option>', "")
        with self.assertRaises(SemConsulta):
            sgpcloud.coletar_pse(ORGAO, 2, SessaoFalsa(etapa1=sem), hoje=date(2026, 12, 5))

    def test_mais_de_uma_pagina_e_erro(self):
        with self.assertRaises(ConnectionError):
            sgpcloud.coletar_pse(ORGAO, 2, SessaoFalsa(paginas=2), hoje=date(2026, 11, 30))


if __name__ == "__main__":
    unittest.main()
