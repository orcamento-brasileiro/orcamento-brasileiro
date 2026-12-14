"""Robô da Ágape, sem rede: respostas falsas dos dois modelos de portal (SE e ES)."""

import json
import unittest

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import agape


class AgapeFalso(agape.Agape):
    """Responde pelo começo do endereço; o que não estiver na lista é um site fora do ar."""

    def __init__(self, respostas):
        super().__init__()
        self.respostas, self.pedidos = respostas, []

    def pagina(self, url, csv_=False):
        self.pedidos.append(url)
        for prefixo, resp in self.respostas:
            if url.startswith(prefixo):
                return resp(url) if callable(resp) else resp
        raise ConnectionError(f"timeout {url}")


def pagina_se(bases, meses, alias="pmcidade"):
    ops = "".join(f'<option value="{b}" {"selected" if sel else ""} data-base="{t}"> {n} </option>'
                  for b, t, n, sel in bases)
    return (f'<form id="consulta"><input type="hidden" name="alias" value="{alias}" />'
            f'<select data-control="select2" name="base" id="base" class="form-select" required>{ops}</select></form>'
            f'<script>AG_PORTAL_COMPETENCIAS = {{\n mesesPorAno: {json.dumps(meses)},\n }};</script>')


# Desenho A: o cargo numa linha, a pessoa na seguinte, 4 valores (salário base, bruto, descontos, líquido).
CSV_A = """Recursos Humanos - Relação de Servidores;;;;;;;;;;;;;;;;;;;;;;;
;* Apresentados apenas os descontos obrigatórios (INSS, IRRF).;;;;;;;;;;;;;;;;;;;;;;
;;CPF;Matrícula;Nome;Admissão;Vínculo;;Secretaria;;Cargo;Função;;;H. Semanal;Mês;Ano;Salário Base;Remun. Bruta;;;Desc. Legais ;Valor Liq. ;
;;;;;;;;;;VICE-PREFEITO SUBSIDIO;;VICE-PREFEITO SUBSIDIO;;;;;;;;;;;
;;696.***.***-**;20250002;BELTRANO DE TAL;01/01/2025;;Agente Político;;GABINETE DO PREFEITO;;;;;40;{mes};{ano};R$ 26.405,09;R$ 26.405,09;;;R$ 7.069,02;R$ 19.336,07;
;;;;;;;;;;PREFEITO MUNICIPAL SUBSIDIO(303);;PREFEITO MUNICIPAL SUBSIDIO(303);;;;;;;;;;;
;;888.***.***-**;20250001;FULANO DA SILVA;01/01/2025;;Agente Político;;GABINETE DO PREFEITO;;;;;40;{mes};{ano};R$ 39.607,64;R$ 39.607,64;;;R$ 10.699,72;R$ 28.907,92;
;;;;;;;;;;;;;Total de Registros Encontrados: ;;;;;;2;;;;
;;;;;;;;;;;;;;;;;;;;Página 1 de;;; 1
"""

# Desenho B: tudo numa linha, as horas numa linha só delas, sem o salário base.
CSV_B = """Recursos Humanos - Relação de Servidores;;;;;;;;;;;;;;;;;;;
;CPF;Matrícula;Nome;Admissão;Vínculo;Secretaria;;Cargo;;Função;;H. Semanal;;Mês;Ano;Remun. Bruta;;Descontos;Valor Liq.
;;;;;;;;;;;;;30;;;;;;
;***.***.***-**;000023;ASSESSORA QUALQUER;02/01/2025;Comissionado;;SERVIDORES;;ASSESSOR PARLAMENTAR;ASSESSOR PARLAMENTAR;;;;{mes};{ano};R$ 3.242,00;;R$ 277,62;R$ 2.964,38
;;;;;;;;;;;;;30;;;;;;
;***.***.***-**;000020;VEREADORA UM;02/01/2025;Agente Político;;VEREADORES;;VEREADOR(A);VEREADOR(A);;;;{mes};{ano};R$ 6.601,27;;R$ 1.280,91;R$ 5.320,36
;;;;;;;;;;;;;30;;;;;;
;***.***.***-**;000021;PARLAMENTAR DOIS;02/01/2025;Agente Político;;VEREADORES;;PARLAMENTAR;PARLAMENTAR;;;;{mes};{ano};R$ 6.601,27;;R$ 1.333,05;R$ 5.268,22
;;;;;;;;;;;Total de Registros Encontrados: ;;;;;;3;;
"""


def csv_do_pedido(modelo):
    def resp(url):
        q = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        return 200, modelo.format(mes=q["mes"], ano=q["ano"])
    return resp


class Numeros(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(agape._num("R$ 10.432,39"), 10432.39)
        self.assertEqual(agape._num("R$ 10,000.00"), 10000.0)   # o ES às vezes usa o formato americano
        self.assertEqual(agape._num("7494.52"), 7494.52)
        self.assertEqual(agape._num("R$ 0,00"), 0.0)
        self.assertEqual(agape._num("1.234"), 1234.0)
        self.assertIsNone(agape._num(""))

    def test_parlamentar_so_na_camara(self):
        self.assertEqual(agape.eleito("PARLAMENTAR", "", "camara"), "vereador")
        self.assertIsNone(agape.eleito("PARLAMENTAR", "", "prefeitura"))
        self.assertIsNone(agape.eleito("ASSESSOR PARLAMENTAR", "", "camara"))
        self.assertEqual(agape.eleito("VEREADOR ( MDB )"), "vereador")
        self.assertEqual(agape.eleito("PRESIDENTE CMG LOM 01 1990", "", "camara"), "vereador")
        self.assertIsNone(agape.eleito("CHEFE DE GABINETE DA PRESIDENCIA", "", "camara"))
        self.assertIsNone(agape.eleito("PRESIDENTE CMG", "", "prefeitura"))


# Desenho A sem bruto nem líquido: só salário base e descontos (Câmara de Cumbe/SE).
CSV_SO_BASE = """;;CPF;Matrícula;Nome;Admissão;Vínculo;;Secretaria;;Cargo;Função;;;H. Semanal;Mês;Ano;Salário Base;;;Desc. Legais ;
;;;;;;;;;;VEREADOR;;VEREADOR;;;;;;;;;
;;590.231.***-**;01;VEREADORA TRES;01/01/2025;;Agente Político;;GABINETE DO VEREADOR;;;;;40;11;2026;R$ 6.600,00;;;R$ 1.332,40;
"""


class LerCsv(unittest.TestCase):
    def test_so_salario_base(self):
        r = list(agape.ler_csv(CSV_SO_BASE))
        self.assertEqual((r[0]["nome"], r[0]["bruto"], r[0]["liquido"], r[0]["so_base"]),
                         ("VEREADORA TRES", 6600.0, None, True))

    def test_desenho_a(self):
        r = list(agape.ler_csv(CSV_A.format(mes=10, ano=2026)))
        self.assertEqual([x["nome"] for x in r], ["BELTRANO DE TAL", "FULANO DA SILVA"])
        self.assertEqual(r[1]["cargo"], "PREFEITO MUNICIPAL SUBSIDIO(303)")
        self.assertEqual((r[1]["bruto"], r[1]["liquido"], r[1]["vinculo"]), (39607.64, 28907.92, "Agente Político"))
        self.assertEqual((r[0]["mes"], r[0]["ano"]), (10, 2026))

    def test_desenho_b(self):
        r = list(agape.ler_csv(CSV_B.format(mes=11, ano=2026)))
        self.assertEqual(len(r), 3)
        self.assertEqual((r[1]["nome"], r[1]["cargo"], r[1]["bruto"], r[1]["liquido"]),
                         ("VEREADORA UM", "VEREADOR(A)", 6601.27, 5320.36))
        self.assertFalse(any("*" in str(v) for x in r for v in x.values()))  # o CPF não sai daqui

    def test_nome_partido_na_virada_de_pagina(self):
        # Câmara de Tobias Barreto/SE, abr/2026: a pessoa repete na página seguinte com o resto do nome
        r = list(agape.ler_csv(CSV_QUEBRA))
        self.assertEqual([x["nome"] for x in r], ["VEREADORA COMPRIDA DE MACEDO", "OUTRO VEREADOR"])
        self.assertEqual(r[0]["bruto"], 13909.85)
        self.assertNotIn("matricula", r[0])

    def test_nome_cortado_sem_linha_de_pagina(self):
        # Laranjeiras/SE, out/2026: desenho B, a página nova só muda o número de colunas
        texto = (";CPF;Matrícula;Nome;Admissão;Vínculo;Secretaria;;Cargo;;Função;;H. Semanal;;Mês;Ano;"
                 "Salário Base;Remun. Bruta;Desc. Legais\n"
                 "111.***.***-**;010585;RUSTON LUIZ ZUZARTE DOS ;02/01/2025;Agente Político;VEREADORES;VEREADOR;"
                 "VEREADOR;;10;2026;R$ 9.901,91;R$ 9.901,91;R$ 1.647,32\n"
                 ";;;;;;;;;30;;;;;;\n"
                 "111.***.***-**;010585;SANTOS;02/01/2025;Agente Político;VEREADORES;VEREADOR;VEREADOR;;;10;2026;"
                 "R$ 9.901,91;R$ 9.901,91;;R$ 1.647,32\n")
        r = list(agape.ler_csv(texto))
        self.assertEqual([x["nome"] for x in r], ["RUSTON LUIZ ZUZARTE DOS SANTOS"])
        self.assertNotIn("cortado", r[0])

    def test_mesma_matricula_sem_quebra_continua_duas_linhas(self):
        # sem a linha de página e sem o nome cortado (espaço no fim): são duas linhas mesmo
        r = list(agape.ler_csv(CSV_QUEBRA.replace(";;;;;;;;;;;;;;;;;;Página 2 de;;; 3\n", "")
                               .replace("COMPRIDA DE ;", "COMPRIDA DE;")))
        self.assertEqual(len(r), 3)


CSV_QUEBRA = """;;CPF;Matrícula;Nome;Admissão;Vínculo;;Secretaria;;Cargo;Função;;;H. Semanal;Mês;Ano;Salário Base;Remun. Bruta;;Desc. Legais ;Valor Liq. ;
;;;;;;;;;;VEREADOR;;VEREADOR;;;;;;;;;
;;111.***.***-**;000086;VEREADORA COMPRIDA DE ;01/01/2025;;Eletivo ;;PLENARIO;;;;30;4;2026;R$ 13.909,85;R$ 13.909,85;;R$ 3.632,83;R$ 10.277,02;
;;;;;;;;;;;;;;;;;;Página 2 de;;; 3
Recursos Humanos - Relação de Servidores;;;;;;;;;;;;;;;;;;;;;;;
;* Apresentados apenas os descontos obrigatórios (INSS, IRRF).;;;;;;;;;;;;;;;;;;;;;;
;;CPF;Matrícula;Nome;Admissão;Vínculo;;Secretaria;;Cargo;Função;;;H. Semanal;Mês;Ano;Salário Base;Remun. Bruta;;Desc. Legais ;Valor Liq. ;
;;;;;;;;;;VEREADOR;;VEREADOR;;;;;;;;;
;;111.***.***-**;000086;MACEDO;01/01/2025;;Eletivo ;;PLENARIO;;;;30;4;2026;R$ 13.909,85;R$ 13.909,85;;R$ 3.632,83;R$ 10.277,02;
;;;;;;;;;;VEREADOR;;VEREADOR;;;;;;;;;
;;222.***.***-**;000036;OUTRO VEREADOR;01/01/2021;;Eletivo ;;PLENARIO;;;;30;4;2026;R$ 13.909,85;R$ 13.909,85;;R$ 3.632,83;R$ 10.277,02;
"""


ORGAO_SE = {"ibge": "2800670", "uf": "SE", "municipio": "Cidade", "orgao": "prefeitura", "empresa": "agape",
            "link": "https://cidade.se.gov.br/portal/RecursosHumanos/FolhaPagamento", "site": "https://cidade.se.gov.br/"}


class ModeloSE(unittest.TestCase):
    def test_prefeitura_pelo_portal(self):
        pag = pagina_se([("462", "FM", "FUNDO MUN DE SAUDE", False), ("378", "PM", "PREFEITURA MUN. DE CIDADE", True)],
                        {"2026": {"9": "Setembro", "10": "Outubro"}, "2025": {"12": "Dezembro"}})
        a = AgapeFalso([(ORGAO_SE["link"], (200, pag)),
                        ("https://agtransparenciarhserviceprd.agapesistemas.com.br/378/", csv_do_pedido(CSV_A))])
        linhas, resumo = agape.coletar(ORGAO_SE, 2, a)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(len(linhas), 4)
        self.assertEqual({l.competencia for l in linhas}, {"2026-10", "2026-09"})
        self.assertEqual({l.mandato for l in linhas}, {"prefeito", "vice-prefeito"})
        pedidos_csv = [p for p in a.pedidos if "relacao_vinculos" in p]
        self.assertTrue(all("funcao=PREFEIT" in p for p in pedidos_csv))  # só os cargos de prefeito
        self.assertEqual(linhas[0].empresa, "agape")
        self.assertEqual(linhas[0].ibge, 2800670)

    def test_folha_13_vai_para_dezembro_sem_ocupar_vaga(self):
        # dez/2026: o portal passou a publicar o 13º como a folha "mês 13"
        pag = pagina_se([("378", "PM", "PREFEITURA MUN. DE CIDADE", True)],
                        {"2026": {"13": "13º Salário", "11": "Novembro", "10": "Outubro"}})
        a = AgapeFalso([(ORGAO_SE["link"], (200, pag)),
                        ("https://agtransparenciarhserviceprd.agapesistemas.com.br/378/", csv_do_pedido(CSV_A))])
        linhas, resumo = agape.coletar(ORGAO_SE, 2, a)
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-11", 2))
        self.assertEqual({l.competencia for l in linhas}, {"2026-12", "2026-11", "2026-10"})
        dez = [l for l in linhas if l.competencia == "2026-12"]
        self.assertTrue(dez and all("13º salário" in l.situacao for l in dez))

    def test_camara_por_iframe(self):
        org = ORGAO_SE | {"orgao": "camara", "link": "https://camaracidade.se.gov.br/folha-de-pagamento/",
                          "site": "https://camaracidade.se.gov.br/"}
        iframe = ('<iframe src="https://portal.sitesagapesistemas.com.br/agape2/portal/ext/folha/?alias=cmcidade" '
                  'width="100%"></iframe>')
        emb = pagina_se([("690", "", "CAMARA MUNICIPAL DE VEREADORES DE CIDADE", False)],
                        {"2026": {"11": "Novembro"}}, alias="cmcidade")
        a = AgapeFalso([(org["link"], (200, iframe)), ("https://camaracidade.se.gov.br/portal/", (404, "")),
                        (org["site"], (200, "<html></html>")),
                        ("https://agportal.prd.sitesagapesistemas.com.br/embed/v1/cmcidade/folha", (200, emb)),
                        ("https://agtransparenciarhserviceprd.agapesistemas.com.br/690/", csv_do_pedido(CSV_B))])
        linhas, resumo = agape.coletar(org, 12, a)
        self.assertEqual(sorted(l.nome for l in linhas), ["PARLAMENTAR DOIS", "VEREADORA UM"])
        self.assertTrue(all(l.mandato == "vereador" for l in linhas))
        self.assertIn("embed/v1/cmcidade", resumo["consulta"])
        self.assertTrue(any("funcao=&" in p for p in a.pedidos))  # a Câmara vem inteira

    def test_iframe_para_outro_dominio(self):
        org = ORGAO_SE | {"orgao": "camara", "link": "https://camaradecidade.se.gov.br/folha-de-pagamento/",
                          "site": "https://camaradecidade.se.gov.br/"}
        outra = "https://cmcidade.se.gov.br/portal/RecursosHumanos/FolhaPagamento"
        pag = pagina_se([("9", "", "CAMARA MUNICIPAL DE CIDADE", True)], {"2026": {"11": "Novembro"}})
        a = AgapeFalso([(org["link"], (200, f'<iframe src="{outra}" width="100%"></iframe>')),
                        ("https://camaradecidade.se.gov.br/", (404, "")), (outra, (200, pag)),
                        ("https://agtransparenciarhserviceprd.agapesistemas.com.br/9/", csv_do_pedido(CSV_B))])
        linhas, resumo = agape.coletar(org, 1, a)
        self.assertEqual(len(linhas), 2)
        self.assertTrue(resumo["consulta"].startswith(outra))

    def test_so_pdf(self):
        a = AgapeFalso([("https://cidade.se.gov.br/", (200, "<a href='folha/10.pdf'>Outubro</a>"))])
        with self.assertRaises(SemConsulta):
            agape.coletar(ORGAO_SE | {"link": "https://cidade.se.gov.br/transparencia/portal/folhax"}, 12, a)

    def test_site_fora_do_ar(self):
        with self.assertRaises(ConnectionError):
            agape.coletar(ORGAO_SE, 12, AgapeFalso([]))

    def test_alias_do_diario_precisa_bater_com_a_cidade(self):
        org = ORGAO_SE | {"link": "https://cidade.se.gov.br/transparencia/portal/folhax"}
        diario = "<a href='https://agdiariowebprd.agapesistemas.com.br/publico/pmoutra'>Diário</a>"
        emb = pagina_se([("1", "PM", "PREFEITURA MUNICIPAL DE OUTRA", True)], {"2026": {"1": "Janeiro"}})
        a = AgapeFalso([("https://cidade.se.gov.br/", (200, diario)),
                        ("https://agportal.prd.sitesagapesistemas.com.br/embed/v1/pmoutra/", (200, emb))])
        with self.assertRaises(SemConsulta):
            agape.coletar(org, 12, a)


# --- modelo ES ---

RAIZ = "https://www.cmcidade.es.gov.br/transparencia/rh"
LISTA_INICIAL = """<form action="{raiz}/servidores/" method="get"><select class="form-control" id="cargo" name="cargo">
<option></option><option value='Todas' >Todas</option><option value='VEREADOR' >VEREADOR</option>
<option value='ASSESSOR DE VEREADOR' >ASSESSOR DE VEREADOR</option><option value='PRESIDENTE DA CAMARA' >PRESIDENTE DA CAMARA</option>
</select></form>""".format(raiz=RAIZ)


def lista(pessoas, proxima=False):
    cab = ("<table><thead><tr><th>MATRÍCULA</th><th>DATA DE ADMISSÃO</th><th>NOME</th><th>CARGO/FUNÇÃO</th>"
           "<th>REMUNERAÇÃO</th></tr></thead><tbody>")
    trs = "".join(
        f'<tr class="treegrid-{m}"><td>{m}</td><td>01/01/2025</td><td><a class="no-link" '
        f'href="{RAIZ}/rendimento/{m}/1?comp_ano={ano}&contrato=1" data-content=" <a href=\'{RAIZ}/ficha/{m}/1\' '
        f'class=\'popup\'>Ficha</a> "> {nome} </a></td><td> {cargo} </td><td>1.000,00</td></tr>'
        for m, nome, cargo, ano in pessoas)
    nav = '<ul class="pagination"><li class="next page"><a href="x" rel="next">></a></li></ul>' if proxima else ""
    return cab + trs + "</tbody></table>" + nav


def rendimento(brutos, liquidos, decimo=None):
    def linha(rotulo, vals):
        return f"<tr><td>{rotulo}:</td>" + "".join(f"<td>{v}</td>" for v in vals) + "<td>999,99</td></tr>"
    corpo = linha("Subsídio", brutos)
    if decimo:
        corpo += linha("13&deg; Salário", decimo)
    return ("<table><tr><th>Proventos</th><th>Janeiro</th></tr>" + corpo + linha("Total de Vencimentos", brutos)
            + "<tr><th>Descontos</th></tr>" + linha("Total Líquido", liquidos) + "</table>")


class ModeloES(unittest.TestCase):
    def test_camara_virada_de_ano(self):
        org = {"ibge": "3205309", "uf": "ES", "municipio": "Cidade", "orgao": "camara", "empresa": "agape",
               "link": RAIZ + "/servidores/?csrf_site_name=x&comp_ano=2026&cargo=VEREADOR", "site": ""}
        zeros = ["0,00"] * 12
        r2026 = rendimento(["17.681,99"] * 2 + zeros[2:], ["11.125,11"] * 2 + zeros[2:])
        r2025 = rendimento(["15.000,00"] * 12, ["10.000,00"] * 12, decimo=zeros[:11] + ["7.500,00"])
        a = AgapeFalso([
            (RAIZ + "/servidores/2?", (200, lista([("1", "VEREADORA UM", "VEREADOR", 2026)]))),
            (RAIZ + "/servidores/", lambda u: (200, LISTA_INICIAL if "cargo=" not in u else
                                                lista([("1", "VEREADORA UM", "VEREADOR", 2026),
                                                       ("2", "VEREADOR ANTIGO", "VEREADOR", 2020)], proxima=True)
                                                if "VEREADOR" in u and "PRESIDENTE" not in u else
                                                lista([("3", "PRESIDENTA", "PRESIDENTE DA CAMARA", 2026)]))),
            (RAIZ + "/rendimento/1/1?comp_ano=2026", (200, r2026)),
            (RAIZ + "/rendimento/3/1?comp_ano=2026", (200, r2026)),
            (RAIZ + "/rendimento/1/1?comp_ano=2025", (200, r2025)),
            (RAIZ + "/rendimento/3/1?comp_ano=2025", (200, r2025)),
        ])
        linhas, resumo = agape.coletar(org, 3, a)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(sorted({l.competencia for l in linhas}), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(sorted({l.nome for l in linhas}), ["PRESIDENTA", "VEREADORA UM"])  # o antigo fica de fora
        self.assertEqual(len(linhas), 6)  # a mesma pessoa na página 2 não se repete
        dez = [l for l in linhas if l.competencia == "2025-12"][0]
        self.assertEqual((dez.bruto, dez.liquido), (15000.0, 10000.0))
        self.assertIn("13º", dez.situacao)
        self.assertFalse(any("/rendimento/2/" in p for p in a.pedidos))  # quem saiu em 2020 nem é pedido
        self.assertTrue(all(l.mandato == "vereador" for l in linhas))
        self.assertNotIn("ASSESSOR", resumo["cargos"])

    def test_cargo_por_codigo(self):
        org = {"ibge": "1", "uf": "ES", "municipio": "Cidade", "orgao": "prefeitura", "empresa": "agape",
               "link": RAIZ + "/servidores/", "site": ""}
        inicial = ('<select class="form-control" id="cargo" name="cargo"><option value=""></option>'
                   "<option value='555'> CHEFE DA ASSESSORIA DA VICE PREFEITURA </option>"
                   "<option value='35'> PREFEITO </option></select>")
        um = ("<table><thead><tr><th>MATRÍCULA</th><th>NOME</th></tr></thead><tbody>"
              f'<tr class="treegrid-9"><td>9</td><td><a href="{RAIZ}/rendimento/9">PREFEITO DE TAL</a></td></tr>'
              "</tbody></table>")
        zeros = ["0,00"] * 11
        a = AgapeFalso([(RAIZ + "/servidores/?cargo=35", (200, um)), (RAIZ + "/servidores/", (200, inicial)),
                        (RAIZ + "/rendimento/9", (200, rendimento(["23.100,00"] + zeros, ["16.939,88"] + zeros)))])
        linhas, resumo = agape.coletar(org, 12, a)
        self.assertEqual([(l.nome, l.cargo, l.mandato, l.bruto) for l in linhas],
                         [("PREFEITO DE TAL", "PREFEITO", "prefeito", 23100.0)])
        self.assertFalse(any("cargo=555" in p for p in a.pedidos))

    def test_filtro_ignorado_nao_vira_eleito(self):
        org = {"ibge": "1", "uf": "ES", "municipio": "Cidade", "orgao": "prefeitura", "empresa": "agape",
               "link": RAIZ + "/servidores/", "site": ""}
        sem_cargo = ("<table><thead><tr><th>MATRÍCULA</th><th>NOME</th></tr></thead><tbody>"
                     f'<tr class="treegrid-9"><td>9</td><td><a href="{RAIZ}/rendimento/9">QUALQUER UM</a></td></tr>'
                     "</tbody></table>")
        a = AgapeFalso([(RAIZ + "/servidores/", (200, sem_cargo))])
        with self.assertRaises(SemConsulta):
            agape.coletar(org, 12, a)
        self.assertFalse(any("/rendimento/" in p for p in a.pedidos))

    def test_portal_sem_filtro_de_cargo(self):
        org = {"ibge": "1", "uf": "ES", "municipio": "Cidade", "orgao": "prefeitura", "empresa": "agape",
               "link": RAIZ + "/servidores/", "site": ""}
        vazio = "<table><thead><tr><th>MATRÍCULA</th><th>NOME</th></tr></thead><tbody></tbody></table>"
        a = AgapeFalso([(RAIZ + "/servidores/", (200, vazio))])
        with self.assertRaises(SemConsulta):
            agape.coletar(org, 12, a)


if __name__ == "__main__":
    unittest.main()
