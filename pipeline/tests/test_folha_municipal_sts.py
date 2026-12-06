"""Testes do robô da STS Informática (folha_municipal/robos/sts.py), sem rede: páginas falsas no formato do portal.

    uv run -q python -m unittest tests.test_folha_municipal_sts
"""

from __future__ import annotations

import unittest
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import sts

INICIO = """<html><form class="form" action="/acaua/servidores" id="form_servidores" method="post">
<input type="hidden" name="_token" value="TOKEN123" />
<select name="ano" class="form-control" id="ano"><option value="2026" selected>2026</option>
<option value="2025">2025</option></select>
<select id='tipo_vinculo' class="form-control" name="tipo_vinculo"><option value="Todos">Todos</option>
<option value='2' >
    Efetivos
</option><option value='3' >
    Eletivos
</option></select>
</form></html>"""


def _pessoa(nome, cargo, codigo, mes, ano):
    return f"""<tr>
        <td>***.000.000-**</td>
        <td>{nome}</td>
        <td>{cargo}  </td>
        <td>VEREADORES</td>
        <td class="th-c"><input type="button" name="detalhe" value="Detalhe"
            onclick="detalheServidor('{codigo}', 'MDAwMDAx', '{mes:02d}', '{ano}')"></td>
    </tr>"""


def _lista(pessoas, total):
    linhas = "".join(_pessoa(*p) for p in pessoas)
    return f"""<form method='post' action='/acaua/servidores/export' id='form_exportar'>
        <table class="table"><thead><tr><th>CPF</th><th>Nome</th><th>Cargo</th><th>Lotação</th>
        <th class="th-c">Funções</th></tr></thead><tbody>{linhas}</tbody></table></form>
        <div class="pg-total">Total: <b>{total}</b> - Mostrando <b>50</b> por página</div>"""


def _detalhe(normal, decimo=None):
    extra = ""
    if decimo is not None:
        extra = f"""<tr><td>13&ordm; Sal&aacute;rio</td><td class="col-valor">RS {decimo}</td>
                    <td class="col-valor">RS 0,00</td><td class="col-valor">RS {decimo}</td></tr>"""
    return f"""<table class="table"><tr><th>Cpf</th><td>***.000.000-**</td></tr></table>
    <table class="table table-sm table-striped tabela-folha tabela-folha-detalhada sem-detalhamento"><tbody>
        <tr><td><b>Tipo folha</b></td><td><b>Remuneração</b></td>
            <td><b>Descontos</b></td><td><b>Valor líquido</b></td></tr>
        <tr><td>Normal</td><td class="col-valor">RS {normal[0]}</td>
            <td class="col-valor">RS 1.000,00</td><td class="col-valor">RS {normal[1]}</td></tr>{extra}
    </tbody></table>"""


class PortalFalso(sts.Http):
    """Uma Câmara com folha publicada até 09/2026 (outubro em diante: Total 0) e três pessoas Eletivas por mês."""

    def __init__(self, sem_form=False, erro_500=()):
        super().__init__(pausa=0)
        self.pedidos, self.sem_form, self.erro_500 = [], sem_form, erro_500

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append((url, corpo))
        if url.endswith("/servidores?situacao_status=A"):
            return 200, (b"<html>outro portal</html>" if self.sem_form else INICIO.encode())
        if url.endswith("/servidores") and corpo:
            assert corpo["_token"] == "TOKEN123" and corpo["tipo_vinculo"] == "3"
            ano, mes = int(corpo["ano"]), int(corpo["mes"])
            if ("busca", ano, mes) in self.erro_500:
                return 500, b"erro"
            if (ano, mes) > (2026, 9):
                return 200, _lista([], 0).encode()
            pessoas = [("JOAO DA SILVA", "VEREADOR", "Y29kMQ==", mes, ano),
                       ("JOAO DA SILVA", "VEREADOR", "Y29kMQ==", mes, ano),  # repetido, como em dezembro
                       ("MARIA SOUZA", "VEREADOR - PRESIDENTE", "Y29kMg==", mes, ano),
                       ("ANA CONSELHEIRA", "CONSELHEIRO TUTELAR", "Y29kMw==", mes, ano),
                       ("PEDRO PREFEITO", "VICE PREFEITO MUNICIPAL", "Y29kNA==", mes, ano)]
            # segunda página: só para conferir a paginação (Total 6, página 1 com 5 linhas)
            if corpo["page"] == "2":
                return 200, _lista([("LUCAS LIMA", "VEREADOR(A)", "Y29kNQ==", mes, ano)], 6).encode()
            return 200, _lista(pessoas, 6).encode()
        if "/servidores/detalhe?" in url:
            if "detalhe" in self.erro_500 and "cpf=Y29kMQ" in url:
                return 500, b"erro"
            if "cpf=Y29kMg%3D%3D" in url and "mes=12" in url:
                return 200, _detalhe(("9.000,00", "7.000,00"), decimo="9.000,00").encode()
            if "cpf=Y29kMg%3D%3D" in url:
                return 200, _detalhe(("9.000,00", "7.000,00")).encode()
            return 200, _detalhe(("5.241,50", "3.079,42")).encode()
        return 404, b""


ORGAO = {"uf": "PI", "municipio": "Acauã", "orgao": "camara", "ibge": "2200053", "empresa": "sts",
         "link": "http://transparencia.acaua.pi.leg.br/acaua/servidores"}


class Robo(unittest.TestCase):
    def coletar(self, meses=3, **kw):
        http = PortalFalso(**kw)
        s = sts.Sts(sts.base_do_link(ORGAO["link"]), http)
        return http, sts.coletar(ORGAO, meses, s, hoje=date(2026, 12, 4))

    def test_meses_publicados_e_resumo(self):
        _, (linhas, resumo) = self.coletar()
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-07", "2026-08", "2026-09"])
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADOR - PRESIDENTE; VEREADOR(A)")

    def test_so_vereadores_na_camara(self):
        _, (linhas, _) = self.coletar(meses=1)
        self.assertEqual(sorted(x.nome for x in linhas), ["JOAO DA SILVA", "LUCAS LIMA", "MARIA SOUZA"])
        self.assertEqual({x.mandato for x in linhas}, {"vereador"})

    def test_detalhe_uma_vez_por_pessoa(self):
        http, (linhas, _) = self.coletar(meses=1)
        self.assertEqual(sum(1 for x in linhas if x.nome == "JOAO DA SILVA"), 1)
        self.assertEqual(sum(1 for u, _ in http.pedidos if "cpf=Y29kMQ" in u), 1)

    def test_valores_da_folha_normal(self):
        _, (linhas, _) = self.coletar(meses=1)
        joao = next(x for x in linhas if x.nome == "JOAO DA SILVA")
        self.assertEqual((joao.bruto, joao.liquido, joao.cargo), (5241.50, 3079.42, "VEREADOR"))
        self.assertEqual(joao.fonte, "http://transparencia.acaua.pi.leg.br/acaua/servidores")

    def test_13_fica_de_fora_e_anotado(self):
        folhas = sts._folhas(_detalhe(("9.000,00", "7.000,00"), decimo="9.000,00"))
        normal, nota = sts._mensal(folhas)
        self.assertEqual(normal["bruto"], 9000.0)
        self.assertIn("13º Salário R$ 9000.00", nota)

    def test_detalhe_da_prefeitura(self):
        # nas prefeituras a tabela não tem a classe tabela-folha e o título é "Remuneração total"
        pagina = """<table class="table table-sm table-striped"><tbody>
            <tr><th>Cargo</th><td>PREFEITO MUNICIPAL</td></tr></tbody></table>
            <table class="table table-sm table-striped"><tbody>
            <tr><td><b>Tipo folha</b></td><td><b>Remuneração total</b></td><td><b>Descontos</b></td>
                <td><b>Valor líquido</b></td></tr>
            <tr><td>Normal</td><td>RS 18.000,00</td><td>RS 4.757,62</td><td>RS 13.242,38</td></tr>
            </tbody></table>"""
        normal, nota = sts._mensal(sts._folhas(pagina))
        self.assertEqual((normal["bruto"], normal["liquido"], nota), (18000.0, 13242.38, ""))

    def test_sem_cpf_nas_linhas(self):
        _, (linhas, resumo) = self.coletar(meses=1)
        texto = repr([vars(x) for x in linhas]) + repr(resumo)
        for codigo in ["Y29k", "***", "cpf"]:
            self.assertNotIn(codigo, texto)

    def test_meses_vazios_ate_achar(self):
        http, _ = self.coletar(meses=1)
        buscas = [(c["ano"], c["mes"]) for u, c in http.pedidos if c]
        self.assertEqual(buscas[:4], [("2026", "12"), ("2026", "11"), ("2026", "10"), ("2026", "9")])

    def test_portais_appm_no_mesmo_robo(self):
        self.assertIn("outra:appm.org.br", sts.EMPRESAS)
        self.assertIn("outra:acessoainformacao.org", sts.EMPRESAS)
        orgao = ORGAO | {"orgao": "camara", "empresa": "outra:appm.org.br",
                         "link": "http://transparencia.appm.org.br/assuncaodopiaui/servidores?offset=15&ano=2026"}
        self.assertEqual(sts.base_do_link(orgao["link"]), "http://transparencia.appm.org.br/assuncaodopiaui")
        linhas, _ = sts.coletar(orgao, 1, sts.Sts(sts.base_do_link(orgao["link"]), PortalFalso()), hoje=date(2026, 12, 4))
        self.assertEqual({x.empresa for x in linhas}, {"outra:appm.org.br"})

    def test_erro_500_pula_o_mes_e_marca_o_detalhe(self):
        _, (linhas, resumo) = self.coletar(meses=2, erro_500=[("busca", 2026, 9), "detalhe"])
        self.assertEqual(sorted({x.competencia for x in linhas}), ["2026-07", "2026-08"])
        self.assertIn("pulados: 2026-09", resumo["consulta"])
        joao = [x for x in linhas if x.nome == "JOAO DA SILVA"]
        self.assertTrue(joao and all(x.bruto is None and "erro" in x.situacao for x in joao))
        self.assertTrue(any(x.bruto for x in linhas))

    def test_portal_sem_formulario(self):
        with self.assertRaises(SemConsulta):
            self.coletar(sem_form=True)

    def test_base_do_link(self):
        self.assertEqual(sts.base_do_link("https://aroazes.pi.gov.br/aroazes/servidores?situacao_status=A"),
                         "https://aroazes.pi.gov.br/aroazes")
        self.assertEqual(sts.base_do_link("https://transparencia.altolonga.pi.leg.br/altolonga"),
                         "https://transparencia.altolonga.pi.leg.br/altolonga")

    def test_pausa_dobra_a_cada_falha(self):
        srv = sts._Servidor()
        for _ in range(10):
            srv.falhou()
        self.assertEqual(srv.pausa, sts.PAUSA_MAXIMA)
        for _ in range(30):
            srv.respondeu()
        self.assertEqual(srv.pausa, sts.PAUSA_SERVIDOR)

    def test_orgao_lento_vira_erro(self):
        antes, sts.TEMPO_MAXIMO_ORGAO = sts.TEMPO_MAXIMO_ORGAO, -1
        try:
            with self.assertRaises(TimeoutError):
                self.coletar()
        finally:
            sts.TEMPO_MAXIMO_ORGAO = antes

    def test_erro_sem_endereco_do_detalhe(self):
        self.assertEqual(sts._sem_consulta_url("https://x.pi.gov.br/x/servidores/detalhe?cpf=abc&mes=1"),
                         "https://x.pi.gov.br/x/servidores/detalhe")


if __name__ == "__main__":
    unittest.main()
