"""Robô dos SCPI hospedados (Fassil e outros) sem rede: o portal falso do teste da Fiorilli, com a página inicial,
a janela de entidade/exercício, os endereços alternativos e os erros vistos nesses servidores."""

import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import fassil, fiorilli
from test_folha_municipal_fiorilli import FOLHA, SessaoFalsa, hoje

ORGAO = {"uf": "MT", "municipio": "Comodoro", "orgao": "prefeitura", "ibge": "5103304",
         "empresa": "outra:fassilcloud.net",
         "link": "https://pmcomodoro.fassilcloud.net:865/transparencia/?AcessoIndividual=LnkServidores"}
CAMARA = {**ORGAO, "orgao": "camara"}


def _lista(*nomes):
    tds = "".join(f'<tr><td class="dxeListBoxItem_DevEx">{n}</td></tr>' for n in nomes)
    vals = ",".join(f"'{i}'" for i in range(1, len(nomes) + 1))
    return (f'<table id="cmbEntidadeContabil_DDD_L_LBT">{tds}</table>'
            f"<script>dxo = new ASPxClientListBox('cmbEntidadeContabil_DDD_L'); dxo.itemsValue=[{vals}];</script>")


class Fassil(SessaoFalsa):
    """O SCPI falso, que também responde à página inicial, à janela de entidade/exercício e ao "clique" em
    Servidores; `fora` são os endereços que não abrem."""

    def __init__(self, *a, nome="PREFEITURA MUNICIPAL DE COMODORO", entidades=None, servidores=None, inicial=200,
                 fora=(), **k):
        super().__init__(*a, **k)
        self.nome, self.servidores, self.inicial, self.fora = nome, servidores, inicial, fora
        self.entidades = entidades or [nome]
        self.abriu_inicial, self.trocou = False, None

    def pedir(self, url, form=None, tentativas=None, tempo=None, json_=None):
        if any(url.startswith(x) for x in self.fora):
            raise ConnectionError(f"{url}: timed out")
        self.url_final = url
        if url.endswith("/Default.aspx"):
            self.pedidos.append((url, None))
            self.abriu_inicial = True
            return self.inicial, (f'<input type="hidden" id="hfCodigoEntidade" value="1" />'
                                  f'<span id="lblNome">{self.nome}</span>')
        if url.endswith("TrocarEntidadeExercicio.aspx"):
            if form:
                self.trocou = int(form["cmbExercicio_VI"])
            return 200, '<input type="hidden" name="__VIEWSTATE" value="x" />' + _lista(*self.entidades)
        if url.endswith("RecuperarDados"):
            if self.trocou == int(json_["strExercicio"]) and self.trocou in self.folhas:
                self.ano = self.trocou
            return 200, '{"d":0}'
        if url.endswith("Servidores.aspx") and form is None:
            assert self.abriu_inicial, "a página inicial vem antes (sessão)"
            if self.servidores:
                return self.servidores
        st, p = super().pedir(url, form, tentativas, tempo)
        return st, p.replace("de 2026", f"de {self.ano}")


def _coletar(sessao, orgao=ORGAO, meses=12):
    tipo = "CAMARA" if orgao["orgao"] == "camara" else None
    f = fassil.FiorilliFassil(fiorilli.base(orgao["link"]), http=sessao, tipo=tipo)
    return fassil.coletar(orgao, meses, f)


class RoboFassil(unittest.TestCase):
    def test_empresas_e_base(self):
        self.assertIn("outra:fassilcloud.net", fassil.EMPRESAS)
        self.assertIn("outra:msgestaopublica.app.br", fassil.EMPRESAS)
        self.assertIn("outra:siaficpedrabranca.net", fassil.EMPRESAS)   # 05/12/2026: SCPI em mais hospedeiros
        self.assertIn("scpi-terceiros", fassil.EMPRESAS)                 # correção à mão (DNS dinâmico)
        self.assertEqual(len(fassil.EMPRESAS), len(set(fassil.EMPRESAS)))
        self.assertEqual(fiorilli.base("https://pmaraputangamt.fassilcloud.com.br/transparencia//Default.aspx"
                                       "?AcessoIndividual=LnkServidores"),
                         "https://pmaraputangamt.fassilcloud.com.br/transparencia/")
        self.assertEqual(fiorilli.base(ORGAO["link"]), "https://pmcomodoro.fassilcloud.net:865/transparencia/")
        self.assertEqual(fiorilli.base("https://appsaogabriel.rcmsuporte.com.br:8086/transparenciacm/#"),
                         "https://appsaogabriel.rcmsuporte.com.br:8086/transparenciacm/")

    def test_candidatos(self):
        self.assertEqual(fassil.candidatos("https://xangrila.msgestaopublica.app.br:8094/transparencia/"),
                         ["https://xangrila.msgestaopublica.app.br:8094/transparencia/",
                          "https://xangrila.msgestaopublica.app.br/transparencia/",
                          "http://xangrila.msgestaopublica.app.br:8079/transparencia/"])
        self.assertEqual(fassil.candidatos("https://pmchapadao.rcmsuporte.com.br/transparenciaCM/"),
                         ["https://pmchapadao.rcmsuporte.com.br/transparenciaCM/",
                          "http://pmchapadao.rcmsuporte.com.br:8079/transparenciaCM/"])

    def test_coleta_com_o_codigo_da_fiorilli_e_rotulo_fassil(self):
        s = Fassil(nome="CAMARA MUNICIPAL DE COMODORO")
        linhas, resumo = _coletar(s, CAMARA)
        self.assertEqual(s.pedidos[0][0], "https://pmcomodoro.fassilcloud.net:865/transparencia/Default.aspx")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual({x.empresa for x in linhas}, {"fassil"})
        nov = {(x.nome, x.situacao): x for x in linhas if x.competencia == "2026-11"}
        self.assertEqual(sorted(n for n, _ in nov), ["ANA", "BIA", "DUDA", "ENZO", "ENZO", "GIL"])
        self.assertEqual(nov[("ANA", "Folha Mensal - Novembro")].bruto, 8000.0)
        self.assertEqual(nov[("ANA", "Folha Mensal - Novembro")].liquido, 6500.1)
        self.assertEqual(nov[("ENZO", "13º Salário")].bruto, 4000.0)
        self.assertNotIn("CAIO", {x.nome for x in linhas})  # assessor de vereador
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})
        self.assertTrue(all(x.uf == "MT" and x.municipio == "Comodoro" for x in linhas))

    def test_nada_de_cpf_nas_linhas(self):
        linhas, _ = _coletar(Fassil(nome="CAMARA"), CAMARA)
        for x in linhas:
            self.assertNotIn("cpf", {k.lower() for k in vars(x)})

    def test_link_que_nao_abre_tenta_sem_a_porta(self):
        orgao = {**ORGAO, "link": "https://trescachoeiras.msgestaopublica.app.br:8090/transparencia/"}
        s = Fassil(fora=("https://trescachoeiras.msgestaopublica.app.br:8090/",))
        linhas, resumo = _coletar(s, orgao)
        self.assertTrue(linhas)
        self.assertEqual(resumo["consulta"],
                         "https://trescachoeiras.msgestaopublica.app.br/transparencia/Servidores.aspx")
        self.assertTrue(all(x.fonte == resumo["consulta"] for x in linhas))

    def test_link_que_nao_abre_tenta_a_porta_8079(self):
        orgao = {**ORGAO, "link": "https://pmchapadao.rcmsuporte.com.br/transparencia/?AcessoIndividual=LnkServidores"}
        s = Fassil(fora=("https://pmchapadao.rcmsuporte.com.br/",))
        _, resumo = _coletar(s, orgao)
        self.assertEqual(resumo["consulta"], "http://pmchapadao.rcmsuporte.com.br:8079/transparencia/Servidores.aspx")

    def test_servidor_fora_do_ar_em_todos_os_enderecos(self):
        with self.assertRaises(ConnectionError) as c:
            _coletar(Fassil(fora=("https://pmcomodoro", "http://pmcomodoro")))
        self.assertIn("pmcomodoro.fassilcloud.net:865", str(c.exception))  # o erro do endereço do PNTP

    def test_camara_num_endereco_so_da_prefeitura(self):
        """Câmara de Xangri-lá: o link (sem a porta) leva à Prefeitura de Xangri-lá."""
        s = Fassil(nome="PREFEITURA MUNICIPAL DE XANGRI-LA")
        with self.assertRaises(SemConsulta) as c:
            _coletar(s, CAMARA)
        self.assertIn("XANGRI-LA", str(c.exception))
        self.assertFalse(any(u.endswith("Servidores.aspx") for u, _ in s.pedidos))

    def test_camara_que_aparece_na_lista_de_entidades(self):
        s = Fassil(nome="PREFEITURA MUNICIPAL DE TESTE",
                   entidades=["PREFEITURA MUNICIPAL DE TESTE", "C&#194;MARA MUNICIPAL DE TESTE"])
        linhas, _ = _coletar(s, CAMARA)
        self.assertTrue(linhas)

    def test_aberto_num_ano_antigo_vai_para_o_ano_corrente(self):
        """Câmara de Machados: abre em 11/2025 e 2026 está publicado."""
        folhas = {2025: {12: FOLHA[9]}, 2026: {11: FOLHA[11], 10: FOLHA[10]}}
        s = Fassil(nome="CAMARA MUNICIPAL DE MACHADOS", folhas=folhas)
        s.ano = 2025
        with hoje(2026, 12, 5), hoje(2026, 12, 5, fassil):
            linhas, resumo = _coletar(s, CAMARA, meses=3)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-10", "2026-11"])

    def test_em_janeiro_aberto_num_ano_antigo_vai_para_o_ano_anterior(self):
        """A mesma Câmara em janeiro: abre em 2025, 2027 ainda não existe e a folha mais nova é a de 2026."""
        folhas = {2025: {12: FOLHA[9]}, 2026: {11: FOLHA[11], 10: FOLHA[10]}}
        s = Fassil(nome="CAMARA MUNICIPAL DE MACHADOS", folhas=folhas)
        s.ano = 2025
        with hoje(2027, 1, 10), hoje(2027, 1, 10, fassil):
            linhas, resumo = _coletar(s, CAMARA, meses=2)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-10", "2026-11"])

    def test_em_janeiro_o_ano_novo_existe_mas_esta_vazio(self):
        """O portal abre em 11/2026 e aceita 2027, sem folha: a coleta volta para 2026."""
        s = Fassil(nome="CAMARA MUNICIPAL DE COMODORO", folhas={2026: FOLHA, 2027: {}})
        with hoje(2027, 1, 10), hoje(2027, 1, 10, fassil):
            _, resumo = _coletar(s, CAMARA, meses=3)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 3))

    def test_ano_antigo_sem_o_ano_corrente_fica_onde_estava(self):
        s = Fassil(folhas={2025: {11: FOLHA[11]}})
        s.ano = 2025
        _, resumo = _coletar(s, meses=1)
        self.assertEqual(resumo["ultimo_mes"], "2025-11")

    def test_erro_500_na_consulta_vira_erro(self):
        with self.assertRaises(ConnectionError) as c:
            _coletar(Fassil(servidores=(500, "Erro no tempo de execução")))
        self.assertIn("erro 500", str(c.exception))

    def test_pagina_inicial_com_erro(self):
        with self.assertRaises(ConnectionError):
            _coletar(Fassil(inicial=503))

    def test_sem_a_consulta(self):
        with self.assertRaises(SemConsulta):
            _coletar(Fassil(servidores=(200, "<html>outra coisa</html>")))

    def test_so_a_pagina_de_erro(self):
        class Erro(Fassil):
            def pedir(self, url, form=None, tentativas=None, tempo=None, json_=None):
                st, p = super().pedir(url, form, tentativas, tempo, json_)
                if url.endswith("Servidores.aspx"):
                    self.url_final = url.replace("Servidores.aspx", "Erro.aspx")
                return st, p
        with self.assertRaises(ConnectionError):
            _coletar(Erro())

    def test_robo_e_achado_pelo_comando(self):
        from orcamento_pipeline.folha_municipal.robos import carregar
        self.assertIs(carregar()["fassil"], fassil)


if __name__ == "__main__":
    unittest.main()
