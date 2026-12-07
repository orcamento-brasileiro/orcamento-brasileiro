"""Testes do robô da Softcam, sem rede: o redirecionamento do site, a passagem a outros robôs e o e-cidade da DBSeller.

    uv run -q python -m unittest tests.test_folha_municipal_softcam
"""

from __future__ import annotations

import json
import unittest
from urllib.parse import urlencode

from orcamento_pipeline.folha_municipal.comum import Linha, SemConsulta
from orcamento_pipeline.folha_municipal.robos import softcam

CAMARA = {"ibge": "4311775", "uf": "RS", "municipio": "Maquiné", "orgao": "camara",
          "empresa": "outra:softcam.com.br", "link": "https://www.maquine.rs.leg.br/",
          "site": "https://www.maquine.rs.leg.br/"}
REFRESH = '<meta http-equiv="refresh" content="0; url={}" />'
DB = "https://transparencia.maquine.rs.gov.br"

INDEX = """<html><select name="instituicao" class="required x6" id="FiltroInstituicao">
<option value="">Selecione...</option><option value="2">CAMARA DE VEREADORES DE MAQUINÉ</option>
<option value="1">PREFEITURA MUNICIPAL DE MAQUINE</option><option value="3">RPPS</option></select>
<div id="footer">DBSeller Serviços de Informática Ltda. | <a href="http://www.dbseller.com.br">www.dbseller.com.br</a></div></html>"""


def view(bruto: str, descontos: str, outra: str = "") -> str:
    def bloco(tipo, b, d):
        return f"""<div class='tipo-folha {tipo}'><table class="body"><tbody>
          <tr><td>HORAS NORMAIS</td><td align="right">220,00</td><td align="right">{b}</td><td>Provento</td></tr>
          <tr><td>
              <strong>
                Total Bruto            </strong>
            </td>
            <td align="right">
            </td>
            <td align="right">
              <strong>
                {b}              </strong>
            </td><td align="center"></td></tr>
          <tr><td>Descontos ObrigatÃ³rios</td><td align="right"></td><td align="right">100,00</td><td></td></tr>
          <tr><td>
              <strong>
                Total Descontos            </strong>
            </td>
            <td align="right">
            </td>
            <td align="right">
              <strong>
                {d}              </strong>
            </td><td align="center"></td></tr></tbody></table></div>"""
    extra = bloco("decimo_terceiro", "9.999,00", "1,00") if outra else ""
    return ("<div>Dados do Servidor ... CPF: ***.111.222-33</div><div id='dados_financeiros'>"
            + bloco("salario", bruto, descontos) + extra + "</div></div>")


def linha(id_, nome, cargo, lotacao, vinculo, bruto):
    return {"id": id_, "matricula": "1", "nome": nome, "cargo": cargo, "lotacao": lotacao, "carga_horaria": "220",
            "cpf": "***.111.222-33", "admissao": "01/01/2025", "rescisao": "", "salarioBase": bruto,
            "vinculo": vinculo, "totalBruto": bruto, "cell": []}


FOLHAS = {
    ("2026", "11"): [linha("235451", "ANELISE MANSAN", "PRESIDENTE", "CAMARA MUNICIPAL - VEREADORES",
                           "AGENTE POLITICO", "5.086,04"),
                     linha("165953", "CLAUDIO ADAMATTI", "VEREADOR", "CAMARA MUNICIPAL - VEREADORES",
                           "SERVIDOR PUBLICO", "4.068,82"),
                     linha("1", "ALEX SANDER", "CONTADOR", "CAMARA MUNICIPAL - SERVIDORES", "CONTRATO", "4.038,66"),
                     linha("2", "MARIA", "PRESIDENTE", "CAMARA MUNICIPAL - SERVIDORES", "CONTRATO", "1,00")],
    ("2026", "10"): [linha("136011", "ANELISE MANSAN", "PRESIDENTE", "CAMARA MUNICIPAL - VEREADORES",
                           "AGENTE POLITICO", "5.086,04")],
    ("2026", "9"): [],  # mês listado, mas sem folha
    ("2025", "12"): [linha("129584", "ANELISE  MANSAN", "VEREADOR", "CAMARA MUNICIPAL - VEREADORES",
                           "AGENTE POLITICO", "3.916,09")],
}
VIEWS = {"235451": view("5.086,04", "1.704,09"), "165953": view("4.068,82", "1.483,92"),
         "136011": view("5.086,04", "1.704,09", outra="13"), "129584": "<html>sem folha salário</html>"}


class SessaoFalsa:
    """Faz o papel de _mensal.Sessao: o site da Softcam e o e-cidade da DBSeller."""

    def __init__(self, destino=DB + "/", paginas=None):
        self.destino, self.paginas, self.pedidos = destino, paginas or {}, []

    def pedir(self, url, form=None, json_corpo=None, cabecalhos=None):
        self.pedidos.append((url, form))
        if url in self.paginas:
            st, corpo = self.paginas[url]
            return st, "text/html", corpo.encode()
        if url == "https://www.maquine.rs.leg.br/transparencia":
            return 200, "text/html", REFRESH.format(self.destino).encode()
        if url in (DB + "/", DB + "/folha_pagamentos"):
            return 200, "text/html", INDEX.encode()
        if url == DB + "/folha_pagamentos/getAnos/2":
            return 200, "text/html", json.dumps({"2025": "2025", "2026": "2026", "2099": "2099"}).encode()
        if url.startswith(DB + "/folha_pagamentos/getMeses/"):
            ano = url.rsplit("/", 2)[-2]
            meses = {"2025": {"12": "Dezembro", "11": "Novembro"}, "2026": {"9": "Set", "10": "Out", "11": "Nov"}}
            return 200, "text/html", json.dumps(meses.get(ano, {})).encode()
        if url == DB + "/folha_pagamentos/pesquisar":
            assert form["instituicao"] == "2" and form["cargo"] == "", form
            regs = FOLHAS.get((str(form["ano"]), str(form["mes"])), [])
            return 200, "text/html", json.dumps({"page": "1", "total": "1" if regs else "0",
                                                 "records": str(len(regs)), "rows": regs}).encode()
        if url.startswith(DB + "/folha_pagamentos/view/"):
            return 200, "text/html", VIEWS[url.rsplit("/", 1)[1]].encode()
        return 404, "", b"nao achei"


def linha_de(mandato, nome="X", cargo="VEREADOR"):
    return Linha(ibge=1, uf="SC", municipio="M", orgao="camara", empresa="betha", mandato=mandato, nome=nome,
                 cargo=cargo, competencia="2026-11", bruto=1.0, liquido=1.0, situacao="", fonte="f", coletado_em="d")


class TestDestino(unittest.TestCase):
    def test_site_usa_o_link_quando_falta_o_site(self):
        self.assertEqual(softcam.site({"link": "https://www.camaralm.sc.gov.br/", "site": ""}),
                         "https://www.camaralm.sc.gov.br")
        self.assertEqual(softcam.site({"link": "https://www.arabuta.sc.leg.br/transparencia",
                                       "site": "https://www.arabuta.sc.leg.br/"}), "https://www.arabuta.sc.leg.br")

    def test_le_o_refresh(self):
        p = '<meta http-equiv="refresh" content="0; url=https://transparencia.betha.cloud/#/2OCUR6obVTy8GTXEwZ7N1A==" />'
        self.assertEqual(softcam.destino_da_pagina(p, "https://x"),
                         "https://transparencia.betha.cloud/#/2OCUR6obVTy8GTXEwZ7N1A==")
        self.assertEqual(softcam.destino_da_pagina('<META HTTP-EQUIV="refresh" CONTENT="0; URL=/home" />',
                                                   "https://t.iporanga.sp.gov.br"), "https://t.iporanga.sp.gov.br/home")
        self.assertIsNone(softcam.destino_da_pagina("<html>sem nada</html>", "https://x"))

    def test_sistema_pelo_endereco_e_pela_pagina(self):
        s = softcam.sistema
        self.assertEqual(s("https://transparencia.betha.cloud/#/x=="), "betha")
        self.assertEqual(s("https://transparencia.abase.com.br/home/6ZaDiGD7EvA="), "abase")
        self.assertEqual(s("http://sistema.sinsoft.com.br/portal.camara.tupancidosul-rs/Inicio.aspx"), "sinsoft")
        self.assertEqual(s("https://marianapimentel.msgestaopublica.app.br/transparenciacm/"), "fassil")
        self.assertEqual(s("https://camaraaraquari.atende.net/?pg=transparencia#!/"), "ipm")
        self.assertEqual(s("https://jbssistemasweb.com.br/portal-p031/"), "jbs")
        self.assertEqual(s("https://transparencia.maquine.rs.gov.br/", INDEX), "dbseller")
        self.assertEqual(s("https://t.iporanga.sp.gov.br/home", '<link href="/Resources/GCASP_Portal_logo.png">'),
                         "gcasp")
        self.assertEqual(s("https://outro.com.br/", "<html></html>"), "")

    def test_site_sem_redirecionamento(self):
        s = SessaoFalsa(paginas={"https://www.maquine.rs.leg.br/transparencia": (200, "<html>Transparência</html>")})
        with self.assertRaises(SemConsulta):
            softcam.coletar(CAMARA, 2, s)

    def test_verificacao_anti_robo(self):
        pagina = "<title>Bot Verification</title><form id='lsrecaptcha-form'></form><script>grecaptcha.execute(c)</script>"
        s = SessaoFalsa(paginas={"https://www.maquine.rs.leg.br/transparencia": (200, pagina)})
        with self.assertRaisesRegex(SemConsulta, "anti-robô"):
            softcam.coletar(CAMARA, 2, s)


class TestOutrosRobos(unittest.TestCase):
    def test_passa_o_endereco_ao_robo_e_fica_so_com_o_orgao(self):
        vistos = []

        def betha(orgao, meses):
            vistos.append((orgao["link"], orgao["municipio"], meses))
            return ([linha_de("vereador", "ANA"), linha_de("prefeito", "PREF", "PREFEITO")],
                    {"consulta": "4824", "ultimo_mes": "2026-11", "meses_publicados": 1, "cargos": "PREFEITO; VEREADOR"})

        url = "https://transparencia.betha.cloud/#/UJfapwFZe_btE-Ps-7gcKw=="
        linhas, resumo = softcam.coletar(CAMARA, 12, SessaoFalsa(url), robos={"betha": betha})
        self.assertEqual(vistos, [(url, "Maquiné", 12)])
        self.assertEqual([(x.nome, x.empresa) for x in linhas], [("ANA", "softcam")])
        self.assertIn("Betha (" + url + "): 4824", resumo["consulta"])
        self.assertIn("1 linhas de mandato do outro órgão", resumo["consulta"])
        self.assertEqual(resumo["cargos"], "VEREADOR")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")

    def test_sem_consulta_do_outro_robo_leva_o_nome_do_sistema(self):
        def abase(orgao, meses):
            raise SemConsulta("sem anos publicados")

        with self.assertRaisesRegex(SemConsulta, r"^Abase \(https://transparencia\.abase\.com\.br/home/x\): sem anos"):
            softcam.coletar(CAMARA, 12, SessaoFalsa("https://transparencia.abase.com.br/home/x"),
                            robos={"abase": abase})

    def test_ipm_jbs_e_desconhecido_ficam_sem_consulta(self):
        with self.assertRaisesRegex(SemConsulta, "Atende.Net da IPM"):
            softcam.coletar(CAMARA, 12, SessaoFalsa("https://camaraarabuta.atende.net/#!/"))
        with self.assertRaisesRegex(SemConsulta, "JBS"):
            softcam.coletar(CAMARA, 12, SessaoFalsa("https://jbssistemasweb.com.br/portal-p031/"))
        with self.assertRaisesRegex(SemConsulta, r"outro sistema \(outro\.com\.br\)"):
            softcam.coletar(CAMARA, 12, SessaoFalsa("https://outro.com.br/"))

    def test_gcasp_depois_de_outro_refresh(self):
        ini, home = "http://t.iporanga.sp.gov.br/", "http://t.iporanga.sp.gov.br/home"
        s = SessaoFalsa(ini, paginas={ini: (200, REFRESH.format("/home")),
                                      home: (200, '<img src="/Resources/GCASP_Portal_logo_redizido.png">')})
        with self.assertRaisesRegex(SemConsulta, "GCASP"):
            softcam.coletar(CAMARA, 12, s)


class TestDBSeller(unittest.TestCase):
    def test_valores_so_da_folha_salario(self):
        self.assertEqual(softcam.valores_da_pagina(view("5.086,04", "1.704,09", outra="13")), (5086.04, 1704.09))
        self.assertEqual(softcam.valores_da_pagina("<html></html>"), (None, None))

    def test_presidente_da_camara(self):
        m = softcam.mandato_dbseller
        pres = {"cargo": "PRESIDENTE", "lotacao": "CAMARA MUNICIPAL - VEREADORES", "vinculo": "AGENTE POLITICO"}
        self.assertEqual(m(pres, "camara"), "vereador")
        self.assertIsNone(m(pres, "prefeitura"))
        self.assertIsNone(m({"cargo": "PRESIDENTE", "lotacao": "SERVIDORES", "vinculo": "CONTRATO"}, "camara"))
        self.assertEqual(m({"cargo": "VEREADOR", "lotacao": "", "vinculo": ""}, "camara"), "vereador")

    def test_coleta_da_camara(self):
        s = SessaoFalsa()
        linhas, resumo = softcam.coletar(CAMARA, 3, s)
        self.assertEqual([(x.competencia, x.nome, x.cargo, x.mandato, x.bruto, x.liquido) for x in linhas], [
            ("2026-11", "ANELISE MANSAN", "PRESIDENTE", "vereador", 5086.04, 3381.95),
            ("2026-11", "CLAUDIO ADAMATTI", "VEREADOR", "vereador", 4068.82, 2584.9),
            ("2026-10", "ANELISE MANSAN", "PRESIDENTE", "vereador", 5086.04, 3381.95),
            # sem a folha "Salário" na página da pessoa: o bruto da lista, sem líquido
            ("2025-12", "ANELISE MANSAN", "VEREADOR", "vereador", 3916.09, None)])
        self.assertTrue(all(x.empresa == "softcam" and x.orgao == "camara" and x.ibge == 4311775 for x in linhas))
        self.assertEqual(linhas[0].fonte, DB + "/folha_pagamentos")
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 3)   # setembro/2026 está listado, mas vazio
        self.assertEqual(resumo["cargos"], "PRESIDENTE; VEREADOR")
        self.assertIn("CAMARA DE VEREADORES DE MAQUINÉ", resumo["consulta"])
        # só os eleitos têm a página aberta; o ano que vem (2099) não é consultado; o CPF nunca vai para a linha
        abertas = [u.rsplit("/", 1)[1] for u, _ in s.pedidos if "/view/" in u]
        self.assertEqual(abertas, ["235451", "165953", "136011", "129584"])
        self.assertFalse(any("2099" in u for u, _ in s.pedidos))
        self.assertNotIn("222", " ".join(str(v) for x in linhas for v in vars(x).values()))

    def test_sem_a_camara_entre_as_instituicoes(self):
        s = SessaoFalsa(paginas={DB + "/folha_pagamentos": (200, INDEX.replace("CAMARA DE VEREADORES", "FUNDO"))})
        with self.assertRaisesRegex(SemConsulta, "não tem a camara"):
            softcam.coletar(CAMARA, 3, s)

    def test_formulario_da_pesquisa(self):
        s = SessaoFalsa()
        softcam.coletar(CAMARA, 1, s)
        form = next(f for u, f in s.pedidos if u.endswith("/pesquisar"))
        self.assertEqual(urlencode(form), "instituicao=2&ano=2026&mes=11&demitidos=0&cargo=&lotacao=&vinculo="
                         "&matricula=&nome=&_search=false&rows=100&page=1&sidx=Servidor.nome&sord=asc")


if __name__ == "__main__":
    unittest.main()
