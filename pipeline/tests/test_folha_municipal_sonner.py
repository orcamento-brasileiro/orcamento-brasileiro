"""Robô da Sonner sem rede: respostas falsas da lista de funcionalidades e da folha sintética."""

import json
import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import sonner

BASE = "https://prata.sonner.com.br"


def item(chave, titulo, componente, pai="PESSOAL", login=False):
    return {"numericKey": chave, "id": f"{pai.lower()}-{chave}", "title": titulo, "level": "item",
            "itemType": "BUILTIN", "parentId": pai, "hasChildren": False, "componentKey": componente,
            "requerAutenticacao": login}


def pasta(chave, ident, titulo, pai="TRANSPARENCIA"):
    return {"numericKey": chave, "id": ident, "title": titulo, "level": "folder", "parentId": pai,
            "hasChildren": True, "componentKey": None, "requerAutenticacao": False}


# Carneirinho: as consultas de folha dentro de uma pasta da Transparência
RAIZ = [item(75, "Demonstrativo de Gastos com Pessoal", "ctp-demonstrativo-gasto-pessoal"),
        pasta(6, "transparencia-folha-de-pagamento-kyzjyb", "Folha de Pagamento"),
        pasta(7, "transparencia-licitacao-xz0eug", "Licitação")]
PASTAS = {
    "transparencia-folha-de-pagamento-kyzjyb": [
        item(21, "Visualização de salários de funcionários públicos", "grh-visualiza-salario-funcionario"),
        item(22, "Listagem de funcionários", "grh-lista-funcionario"),
        item(24, "Folha de pagamento sintético", "grh-folha-pagto-sintetico")],
    "transparencia-licitacao-xz0eug": [item(74, "Rol de licitações", "lic-rol-licitacoes", "LICITACOES")],
}

ORGAO = {"uf": "MG", "municipio": "Prata", "orgao": "prefeitura", "ibge": "3152808",
         "empresa": "outra:sonner.com.br",
         "link": "https://prata.sonner.com.br/portalcidadao/#78c3e513dd43cb27d8a3e2f376196ffc"}


class HttpFalso:
    def __init__(self, raiz=RAIZ, pastas=PASTAS, novo="true", status=200):
        self.raiz, self.pastas, self.novo, self.status, self.pedidos = raiz, pastas, novo, status, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        assert corpo is None, "o robô só lê, não manda busca"
        assert "/pic/api/visualiza-salario" not in url and "/pic/api/lista-funcionario" not in url, url
        self.pedidos.append(url)
        if self.status != 200:
            return self.status, b"erro"
        if url.endswith(sonner.NOVO_ATIVO):
            return 200, self.novo.encode()
        assert url.startswith(BASE + sonner.FUNCIONALIDADE), url
        if "?node=" in url:
            return 200, json.dumps(self.pastas.get(url.split("?node=")[1], [])).encode()
        return 200, json.dumps(self.raiz).encode()


def coletar(http):
    return sonner.coletar(ORGAO, 12, sonner.Sonner(BASE, http))


def sem_sintetico(itens):
    """Os itens sem o componente da folha sintética (para testar o SemConsulta das outras telas)."""
    return [x for x in itens if x.get("componentKey") != sonner.FOLHA_SINTETICO]


def como_login(itens):
    """As telas de folha pedindo login (para o SemConsulta do examinar)."""
    folha = {sonner.VISUALIZA_SALARIO, sonner.LISTA_FUNCIONARIO, sonner.FOLHA_SINTETICO}
    return [dict(x, requerAutenticacao=True) if x.get("componentKey") in folha else x for x in itens]


class SessaoFalsa:
    """A API `/folha-pagto-sintetico` falsa: folhas por mês e um PDF de mentira para o `/gerar`."""

    def __init__(self, base, folhas_por_mes):
        self.base, self.folhas_por_mes, self.pedidos = base, folhas_por_mes, []

    def csrf(self):
        pass

    def post(self, item, caminho, dados, pdf=False):
        self.pedidos.append(caminho)
        if caminho.endswith("/folhas"):
            return 200, json.dumps(self.folhas_por_mes.get(dados["referenciaFolha"][:7], [])).encode()
        assert caminho.endswith("/gerar"), caminho
        return 200, b"%PDF-1.4"


class SessaoAPI:
    """A API `/visualiza-salario` e `/lista-funcionario` falsa (e também a folha sintética, para o fallback)."""

    def __init__(self, base, folhas_por_mes=None, funcionarios=None, anos=None, registros=None,
                 iniciar=(200, b"{}")):
        self.base = base
        self.folhas_por_mes = folhas_por_mes or {}
        self.funcionarios = funcionarios or []
        self.anos = anos or []
        self.registros = registros or []
        self.iniciar = iniciar
        self.chamadas = []

    def csrf(self):
        pass

    def post(self, item, caminho, dados, pdf=False):
        self.chamadas.append(caminho)
        if caminho.endswith("/folhas"):
            return 200, json.dumps(self.folhas_por_mes.get(dados["referenciaFolha"][:7], [])).encode()
        assert caminho.endswith("/gerar"), caminho
        return 200, b"%PDF-1.4"

    def get(self, item, caminho, pdf=False):
        self.chamadas.append(caminho)
        if caminho.endswith("/iniciar"):
            return self.iniciar
        if "/funcionario?" in caminho:
            return 200, json.dumps(self.funcionarios).encode()
        if "/anos-folha?" in caminho:
            return 200, json.dumps(self.anos).encode()
        if "/matriculafolhas?" in caminho:
            return 200, json.dumps(self.registros).encode()
        return 200, b"[]"


class TestSonner(unittest.TestCase):
    def test_raiz(self):
        self.assertEqual(sonner.raiz(ORGAO["link"]), BASE)
        self.assertEqual(sonner.raiz("prata.sonner.com.br/portalcidadao/"), BASE)
        with self.assertRaises(SemConsulta):
            sonner.raiz("")

    def test_folha_sintetica_e_usada(self):
        hoje = date.today()
        competencia = f"{hoje.year}-{hoje.month:02d}"
        folha = {"ano": hoje.year, "mes": hoje.month, "referencia": competencia + "-01", "tipoFolha": "FN",
                 "numeroFolha": 1, "nomeFolha": "Folha de Pagamento"}
        sessao = SessaoFalsa(BASE, {competencia: [folha]})
        linha = Linha(3152808, "MG", "Prata", "prefeitura", "outra:sonner.com.br", "prefeito", "Fulano",
                      "1-PREFEITO", competencia, 1000.0, 900.0, "", "fonte", hoje.isoformat())
        h = HttpFalso()
        orig_sessao, orig_ler = sonner._Sessao, sonner._ler_pdf
        sonner._Sessao = lambda base: sessao
        sonner._ler_pdf = lambda pdf, folha, orgao, base, item_id: ([linha], True)
        try:
            linhas, resumo = sonner.coletar(ORGAO, 1, sonner.Sonner(BASE, h))
        finally:
            sonner._Sessao, sonner._ler_pdf = orig_sessao, orig_ler
        self.assertEqual(linhas, [linha])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), (competencia, 1))
        # só a lista de funcionalidades na parte pública; a folha sintética usa a sessão da API
        self.assertTrue(all(sonner.FUNCIONALIDADE in u or sonner.NOVO_ATIVO in u for u in h.pedidos))

    def test_folha_sintetica_sem_publicacao_cai_na_visualizacao(self):
        # A folha sintética existe mas não publicou mês: o robô usa a Visualização de salários.
        h = HttpFalso()
        sessao = SessaoAPI(
            BASE, folhas_por_mes={},
            funcionarios=[{"matricula": "1", "nome": "FULANO DE TAL", "vinculo": "3"}],
            anos=[{"ano": 2026, "mes": 11}],
            registros=[{"nome": "FULANO DE TAL", "nomeFuncao": "PREFEITO", "tituloFolha": "FOLHA NORMAL",
                        "tipoFolha": "FN", "ano": 2026, "mes": 11, "totalProventos": 1000.0, "liquido": 900.0}])
        orig_sessao, orig_eleitos = sonner._Sessao, sonner.eleitos_2024
        sonner._Sessao, sonner.eleitos_2024 = lambda base: sessao, lambda uf, muni: [("PREFEITO", "FULANO DE TAL")]
        try:
            linhas, resumo = sonner.coletar(ORGAO, 1, sonner.Sonner(BASE, h))
        finally:
            sonner._Sessao, sonner.eleitos_2024 = orig_sessao, orig_eleitos
        self.assertEqual([(x.nome, x.mandato, x.bruto) for x in linhas], [("FULANO DE TAL", "prefeito", 1000.0)])
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 1))

    def test_visualizacao_por_nome_e_usada(self):
        # Sem a folha sintética, a Visualização de salários acha o eleito pelo nome do TSE.
        h = HttpFalso(raiz=sem_sintetico(RAIZ), pastas={k: sem_sintetico(v) for k, v in PASTAS.items()})
        sessao = SessaoAPI(
            BASE, funcionarios=[{"matricula": "1", "nome": "FULANO DE TAL", "vinculo": "3"}],
            anos=[{"ano": 2026, "mes": 11}],
            registros=[{"nome": "FULANO DE TAL", "nomeFuncao": "PREFEITO", "tituloFolha": "FOLHA NORMAL",
                        "tipoFolha": "FN", "ano": 2026, "mes": 11, "totalProventos": 1000.0, "liquido": 900.0}])
        orig_sessao, orig_eleitos = sonner._Sessao, sonner.eleitos_2024
        sonner._Sessao, sonner.eleitos_2024 = lambda base: sessao, lambda uf, muni: [("PREFEITO", "FULANO DE TAL")]
        try:
            linhas, _ = sonner.coletar(ORGAO, 1, sonner.Sonner(BASE, h))
        finally:
            sonner._Sessao, sonner.eleitos_2024 = orig_sessao, orig_eleitos
        self.assertEqual(linhas[0].nome, "FULANO DE TAL")
        self.assertFalse(any("lista-funcionario" in c for c in sessao.chamadas))

    def test_sem_consulta_de_folha(self):
        h = HttpFalso(pastas={"transparencia-licitacao-xz0eug": PASTAS["transparencia-licitacao-xz0eug"]})
        with self.assertRaisesRegex(SemConsulta, "não tem consulta de remuneração"):
            coletar(h)

    def test_folha_so_com_login(self):
        raiz = [item(21, "Visualização de salários", "grh-visualiza-salario-funcionario", login=True)]
        with self.assertRaisesRegex(SemConsulta, "login"):
            coletar(HttpFalso(raiz=raiz, pastas={}))

    def test_outros_itens_de_pessoal_vao_na_mensagem(self):
        # Prefeitura de Uberaba e Suzano: links, páginas e telas de outro tipo junto das telas de folha (com login)
        raiz = RAIZ + [dict(item(81, "Comparativo Quantidade de Servidores", None), itemType="LINK"),
                       dict(item(108, "Lei e Tabela Remuneratória Cargos e Funções", None), itemType="HTML"),
                       item(59, "Cadastro Funcionários do Acordo do Terceiro Setor", "gts-cadastro-funcionarios",
                            login=True)]
        with self.assertRaisesRegex(SemConsulta, "login") as c:
            coletar(HttpFalso(raiz=como_login(sem_sintetico(raiz)),
                              pastas={k: como_login(sem_sintetico(v)) for k, v in PASTAS.items()}))
        msg = str(c.exception)
        self.assertIn("que o robô não lê: Cadastro Funcionários do Acordo do Terceiro Setor (tela, com login); "
                      "Comparativo Quantidade de Servidores (link)", msg)
        self.assertNotIn("Tabela Remuneratória", msg)

    def test_so_arquivos_de_pessoal_viram_sem_consulta(self):
        # Câmara de Uberaba: nenhuma tela de folha, só arquivos (relação de servidores, vereadores, cargos)
        pasta_rh = pasta(9, "transparencia-relacao-nominal-de-servidores-p7ox32", "Relação Nominal de Servidores")
        arquivos = [dict(item(150 + i, t, None, "TRANSPARENCIA"), itemType="ARQUIVO")
                    for i, t in enumerate(["Servidores Efetivos 2026", "Vereadores - Legislatura 2025/2028",
                                           "Relatório dos funcionários terceirizados 2026.", "Cargos e salários",
                                           "Servidores Efetivos 2025", "Servidores Cedidos 2025",
                                           "Servidores Cedidos 2026", "Servidores Efetivos 2024"])]
        h = HttpFalso(raiz=[pasta_rh], pastas={pasta_rh["id"]: arquivos})
        with self.assertRaisesRegex(SemConsulta, "não tem consulta de remuneração por servidor") as c:
            coletar(h)
        self.assertIn("(arquivo)", str(c.exception))
        self.assertIn("e mais 2", str(c.exception))   # 8 itens, a mensagem mostra 6
        self.assertNotIn("get-midia", " ".join(h.pedidos))   # não baixa os arquivos

    def test_tabela_de_salarios_nao_e_folha(self):
        # Câmara de Osasco: documentos sobre salários (estatuto, tabela de cargos) não são a folha nominal
        raiz = RAIZ + [dict(item(91, "Tabela de Cargos e Salários 2026", None), itemType="LINK"),
                       dict(item(92, "Estatuto do Servidor (Funcionário) Público.", None), itemType="LINK")]
        with self.assertRaisesRegex(SemConsulta, "login") as c:
            coletar(HttpFalso(raiz=como_login(sem_sintetico(raiz)),
                              pastas={k: como_login(sem_sintetico(v)) for k, v in PASTAS.items()}))
        self.assertNotIn("Tabela de Cargos", str(c.exception))

    def test_listagem_sem_visualizacao_vira_sem_consulta(self):
        # Canápolis/Santa Juliana: só a Listagem (nome e cargo), que não tem remuneração.
        raiz = [item(22, "Listagem de funcionários", "grh-lista-funcionario")]
        sessao = SessaoAPI(BASE)
        orig_sessao, orig_eleitos, orig_ler = sonner._Sessao, sonner.eleitos_2024, sonner._ler_listagem
        sonner._Sessao, sonner.eleitos_2024 = lambda base: sessao, lambda uf, muni: []
        sonner._ler_listagem = lambda pdf: [("FULANO DE TAL", "PREFEITO")]
        try:
            with self.assertRaisesRegex(SemConsulta, "não traz remuneração") as c:
                coletar(HttpFalso(raiz=raiz, pastas={}))
        finally:
            sonner._Sessao, sonner.eleitos_2024, sonner._ler_listagem = orig_sessao, orig_eleitos, orig_ler
        self.assertIn("PREFEITO", str(c.exception))

    def test_visualizacao_que_pede_login(self):
        # Itajubá (Câmara): a tela é pública no menu, mas o backend responde "Autenticação obrigatória".
        raiz = [item(21, "Visualização de salários", "grh-visualiza-salario-funcionario")]
        sessao = SessaoAPI(BASE, iniciar=(409, json.dumps({"errors": ["Autenticação obrigatória"]}).encode()))
        orig_sessao, orig_eleitos = sonner._Sessao, sonner.eleitos_2024
        sonner._Sessao, sonner.eleitos_2024 = lambda base: sessao, lambda uf, muni: [("PREFEITO", "FULANO DE TAL")]
        try:
            with self.assertRaisesRegex(SemConsulta, "pede login"):
                coletar(HttpFalso(raiz=raiz, pastas={}))
        finally:
            sonner._Sessao, sonner.eleitos_2024 = orig_sessao, orig_eleitos

    def test_portal_antigo_pede_revisao(self):
        with self.assertRaisesRegex(RuntimeError, "antigo"):
            coletar(HttpFalso(novo="false"))

    def test_fora_do_ar_vira_erro(self):
        with self.assertRaises(ConnectionError):
            coletar(HttpFalso(status=502))

    def test_empresas(self):
        self.assertEqual(sonner.EMPRESAS, ("outra:sonner.com.br",))

    def test_folha_fm_pelo_nome(self):
        # Câmara de Uberlândia (nov/2026): a folha mensal é `FM` "Folha de Pagto NORMAL"; férias, rescisão e 13º não.
        folhas = [{"tipoFolha": "FF", "numeroFolha": 456, "nomeFolha": "5ª FOLHA DE FÉRIAS SERVIDORES NOVEMBRO 2026"},
                  {"tipoFolha": "FM", "numeroFolha": 360, "nomeFolha": "Folha de Pagto NORMAL NOVEMBRO 2026"},
                  {"tipoFolha": "FR", "numeroFolha": 231, "nomeFolha": "2ª FOLHA DE RESCISÃO NOVEMBRO 2026"},
                  {"tipoFolha": "DT", "numeroFolha": 40,
                   "nomeFolha": "Folha de Pagto 2a PARCELA 13o (ou UNICA) referente a Dezembro de 2026"},
                  {"tipoFolha": "RC", "numeroFolha": 88,
                   "nomeFolha": "Rescisão Complementar ref. UNIMED - NOVEMBRO/2026 (devoluções - despesas)"}]
        self.assertEqual([(f["tipoFolha"], f["numeroFolha"]) for f in sonner._selecionar_folhas(folhas)],
                         [("FM", 360)])
        # Com FN/AP, o nome não entra (os outros portais continuam como antes).
        self.assertEqual([f["tipoFolha"] for f in sonner._selecionar_folhas(
            folhas + [{"tipoFolha": "FN", "numeroFolha": 1, "nomeFolha": "FOLHA NORMAL"}])], ["FN"])

    def test_pdf_de_tres_colunas(self):
        # Câmara de Uberlândia, FM-360 (nov/2026): só Proventos, Descontos e Líquido; o mandato vem na FUNÇÃO.
        linhas = [
            "Matrícula Nome Proventos Descontos Liquido",
            "013133 ADRIANO ZAGO R$ 26.080,08 R$ 7.463,98 R$ 18.616,10",
            "ADMISSÃO: DEMISSÃO: PIS/PASEP: LOTAÇÃO:",
            "CARGO: - C.H.: 0 h/mês - FUNÇÃO: 95-VEREADOR - C.H.: 0 h/mês",
            "013141 EDNALDO REGIO DE LIMA R$ 26.080,08 R$ 6.979,64 R$ 19.100,44",
            "ADMISSÃO: DEMISSÃO: PIS/PASEP: LOTAÇÃO:",
            "CARGO: - C.H.: 0 h/mês - FUNÇÃO: 97-VEREADOR - 1º VICE-PRESIDENTE - C.H.: 0 h/mês",
            "013622 JOAO PAULO GONCALVES R$ 2.044,24 R$ 123,66 R$ 1.920,58",
            "ADMISSÃO: DEMISSÃO: PIS/PASEP: LOTAÇÃO:",
            "CARGO: - C.H.: 0 h/mês - FUNÇÃO: 470-ASSESSOR PARLAMENTAR 1 - C.H.: 0 h/mês",
            "Totais R$ 730.242,24 R$ 282.486,56 R$ 447.755,68",
        ]
        folha = {"ano": 2026, "mes": 11, "tipoFolha": "FM", "numeroFolha": 360,
                 "nomeFolha": "Folha de Pagto NORMAL NOVEMBRO 2026"}
        orgao = {"uf": "MG", "municipio": "Uberlândia", "orgao": "camara", "ibge": "3170206"}
        eleitos, tem_servidor = sonner._ler_linhas(linhas, folha, orgao, BASE, "x")
        self.assertTrue(tem_servidor)
        self.assertEqual([(x.nome, x.mandato, x.cargo, x.competencia, x.bruto, x.liquido) for x in eleitos], [
            ("ADRIANO ZAGO", "vereador", "95-VEREADOR", "2026-11", 26080.08, 18616.10),
            ("EDNALDO REGIO DE LIMA", "vereador", "97-VEREADOR - 1º VICE-PRESIDENTE", "2026-11", 26080.08, 19100.44),
        ])

    def test_pdf_de_cinco_colunas(self):
        # O formato de antes continua: Outros, Patronal, Proventos, Descontos, Líquido.
        linhas = ["000123 FULANO DE TAL R$ 0,00 R$ 0,00 R$ 20.000,00 R$ 5.000,00 R$ 15.000,00",
                  "CARGO: PREFEITO MUNICIPAL - C.H.: 0 h/mês - FUNÇÃO: - C.H.: 0 h/mês"]
        folha = {"ano": 2026, "mes": 11, "tipoFolha": "FN", "numeroFolha": 1, "nomeFolha": "FOLHA NORMAL"}
        orgao = {"uf": "MG", "municipio": "Prata", "orgao": "prefeitura", "ibge": "3152808"}
        eleitos, _ = sonner._ler_linhas(linhas, folha, orgao, BASE, "x")
        self.assertEqual([(x.mandato, x.bruto, x.liquido) for x in eleitos], [("prefeito", 20000.0, 15000.0)])


if __name__ == "__main__":
    unittest.main()
