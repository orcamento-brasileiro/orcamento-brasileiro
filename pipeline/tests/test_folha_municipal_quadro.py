"""Testes do quadro de pessoal (contagens por vínculo), sem rede.

    uv run -q python -m unittest tests.test_folha_municipal_quadro
"""

from __future__ import annotations

import json
import unittest

from orcamento_pipeline.folha_municipal import comum
from orcamento_pipeline.folha_municipal.quadro import (Folha, achar_campo, area, contar, escolher_mes, grupo, mes_de,
                                                       um_orgao)


class Grupo(unittest.TestCase):
    def test_nao_efetivo_pelo_cargo(self):
        v = "Servidor Público não Efetivo"
        self.assertEqual(grupo(v, cargo="1037 - PROFESSOR - ACT."), "temporario")
        self.assertEqual(grupo(v, cargo="146 - TECNICO DE ENFERMAGEM - PSF."), "temporario")
        self.assertEqual(grupo(v, cargo="ASSESSOR ESPECIAL"), "comissionado")
        self.assertEqual(grupo(v, cargo="DIRETOR DE DEPARTAMENTO"), "comissionado")
        self.assertEqual(grupo(v, cargo="SECRETARIO ESCOLAR"), "temporario")
        self.assertEqual(grupo(v, cargo=""), "indistinto")
        self.assertEqual(grupo(v, cargo="CAS -3"), "comissionado")
        self.assertEqual(grupo(v, cargo="CARGO EM COMISSAO"), "comissionado")
        self.assertEqual(grupo(v, cargo="DIR. TÉCNICO DE ESTRADAS"), "comissionado")
        self.assertEqual(grupo(v, cargo="COORD PEDAGOGICO UNID ENSINO"), "comissionado")
        self.assertEqual(grupo("34 - Comissionado não Efetivo", cargo="MOTORISTA"), "comissionado")
        self.assertEqual(grupo(v), "comissionado")                  # só o valor, sem a pessoa
        self.assertEqual(grupo("Comissionado", cargo="PROFESSOR"), "comissionado")

    def test_valores_vistos_nos_portais(self):
        casos = {
            "Estatutário": "efetivo", "2-Estatutário": "efetivo", "Estatutário(INSS)": "efetivo", "CONCURSADO": "efetivo",
            "Processo seletivo público (E.C. Nº 51/06) ACS/ACE": "efetivo",
            "9 - AGENTES COMBATE ENDEMIAS": "efetivo", "ACE CONTRATADO - COMBATE A ENDEMIAS": "temporario", "Estabilitario": "efetivo", "REDA": "temporario",
            "AGENTE HONORÍFICO": "conselho",
            # abreviações do censo de 20/12/2026
            "C.L.T.": "clt", "Serv Efet Prev Cap": "efetivo", "Reg.Jur.Unico (F)": "indistinto",
            "Reg.Jur.Unico/Ef (F)": "efetivo", "Reg.Jur.Unico/Ipasem": "efetivo", "Estatutario (Reg. Jur. Unico)": "efetivo",
            "30 - SERVIDOR REG JUR UNICO - RPPS": "efetivo", "CONT. PRAZO DETER": "temporario",
            "Cont. Temp. Professores": "temporario", "CARGO COMIS": "comissionado", "Comis. Cargo Efetivo": "efetivo_comissao",
            "ESTABILIZADO": "efetivo", "Função Publica": "temporario", "CONVOCADO PROFESSOR": "temporario",
            "Bolsa Atleta": "prestador", "Profes.Apos.Paridade": "aposentado",
            # prazo indeterminado não é temporário
            "Contrato Indeterminado": "clt", "Contrato Tempo Indeterminado (CLT)": "clt", "Contrato Indetermindo": "clt",
            "Cont. P.Ind.1491/08-Estatutári": "efetivo", "Contrato Prazo Indeterm ACSACE": "efetivo",
            "Cont.Prazo Deter.(Estatutario)": "temporario",
            "Comissionado SEM Vinc Efetivo": "comissionado", "Comissionado COM Vinc Efetivo": "efetivo_comissao",
            "11 - Estatutário(Conc.)Comissi": "efetivo_comissao", "Celetista (Ex.Fun.Confiança)": "clt", "CARGO COMISSAO - REC INTERNO": "efetivo_comissao",
            "CARGO COMISSAO - REC AMPLO": "comissionado",
            "admissão anterior a 05/10/83 (não comissionado)": "efetivo",
            "Efetivo em Comissão": "efetivo_comissao",
            "Comissionados": "comissionado", "21-Cargo Comissionado": "comissionado",
            "Servidor Público não Efetivo": "comissionado",
            "CONTRATO": "temporario", "Contrato Prazo Determ. (CLT)": "temporario",
            "Tempo determinado/Processo seletivo simplificado": "temporario", "Contrato Emergencial": "temporario",
            "Celetista": "clt",
            "Agente Político": "politico", "Prefeito": "politico", "Vice-Prefeito": "politico", "Secretário": "politico",
            "ELEITO": "politico",
            "Conselheiro Tutelar": "conselho", "ESTAGIÁRIOS": "estagiario",
            "Aposentado/Inativo": "aposentado", "Pensionista Mercê": "aposentado",
            "RECEB. EM CEDÊNCIA": "cedido", "Disposição com ônus Destino": "cedido",
            "Credenciados/Prestação de Serviço": "prestador", "Contrib. Indiv./Trab. autônomo": "prestador",
            "SERVIDOR REGIDO PELO REGIME JURIDICO UNICO FEDERAL ESTADUAL E MUNICIPAL E MILITA": "indistinto",
            "Especial / Administrativo": "outros",
        }
        for valor, esperado in casos.items():
            with self.subTest(valor=valor):
                self.assertEqual(grupo(valor), esperado)

    def test_seletivo_nao_e_eletivo(self):
        # "processo sELETIVo" contém ELETIV: não pode virar agente político
        self.assertEqual(grupo("Processo Seletivo Simplificado"), "temporario")

    def test_secretario_escolar_nao_e_politico(self):
        self.assertNotEqual(grupo("SECRETARIO ESCOLAR"), "politico")

    def test_traducao_a_mao_vence(self):
        self.assertEqual(grupo("Especial / Administrativo", {("", "ESPECIAL / ADMINISTRATIVO"): "comissionado"}),
                         "comissionado")
        so_apiuna = {("4201000", "ESPECIAL"): "temporario"}
        self.assertEqual(grupo("ESPECIAL", so_apiuna, "4201000"), "temporario")
        self.assertEqual(grupo("ESPECIAL", so_apiuna, "4200000"), "outros")

    def test_cargo_eletivo_abreviado_e_agente_comunitario(self):
        self.assertEqual(grupo("CARGO ELET."), "politico")
        self.assertEqual(grupo("AGENTE COMUN. SAÚDE / ENDEMIAS"), "efetivo")

    def test_vazio(self):
        self.assertEqual(grupo("  "), "")


class Auxiliares(unittest.TestCase):
    def test_area(self):
        self.assertEqual(area("SECRETARIA MUNICIPAL DE EDUCAÇÃO - FUNDEB"), "educacao")
        self.assertEqual(area("CENTRO DA SAÚDE"), "saude")
        self.assertEqual(area("CRAS"), "assistencia")
        self.assertEqual(area("Secretaria de Obras e Viação"), "obras_cidade")
        self.assertEqual(area("GABINETE DO PREFEITO"), "administracao")
        self.assertEqual(area("ESPORTES"), "outras")
        self.assertEqual(area(""), "")

    def test_mes_de(self):
        self.assertEqual(mes_de("2017-03-06"), "2017-03")
        self.assertEqual(mes_de("2017-03-06T00:00:00"), "2017-03")
        self.assertEqual(mes_de("06/03/2017"), "2017-03")
        self.assertEqual(mes_de("03/2017"), "2017-03")
        self.assertIsNone(mes_de(""))
        self.assertIsNone(mes_de("32/13/2017"))

    def test_achar_campo_na_ordem_dos_padroes(self):
        chaves = ["centroCusto", "localTrabalho", "regime"]
        self.assertEqual(achar_campo(chaves, [r"LOTAC", r"LOCALTRAB", r"CENTROCUSTO"]), "localTrabalho")
        self.assertEqual(achar_campo(["vinculoEmpregaticio"], r"VINCUL"), "vinculoEmpregaticio")
        self.assertEqual(achar_campo(["x1"], r"VINCUL", {"x1": "Vínculo empregatício"}), "x1")
        self.assertIsNone(achar_campo(chaves, r"VINCUL"))
        # coluna de valor não é vínculo (Capixaba-AC, Betha)
        self.assertIsNone(achar_campo(["valorGeralRegimeGeral"], r"REGIME"))
        self.assertIsNone(achar_campo(["x2"], r"REGIME", {"x2": "Regime geral R$"}))

    def test_escolher_mes(self):
        # o mês corrente pela metade fica de fora
        self.assertEqual(escolher_mes([((2026, 12), 1), ((2026, 11), 800), ((2026, 10), 790)]), ((2026, 11), 800))
        # o mês do estado vence, se não estiver pela metade
        self.assertEqual(escolher_mes([((2026, 12), 612), ((2026, 11), 645)], "2026-11"), ((2026, 11), 645))
        self.assertEqual(escolher_mes([((2026, 12), 612), ((2026, 11), 100)], "2026-11"), ((2026, 12), 612))
        with self.assertRaises(comum.SemConsulta):
            escolher_mes([((2026, 12), 0)])

    def test_dezembro_por_ultimo(self):
        # o bruto de dezembro traz 13º e férias: novembro completo vence, mesmo sendo o mês do estado dezembro
        self.assertEqual(escolher_mes([((2026, 12), 900), ((2026, 11), 880)], "2026-12"), ((2026, 11), 880))
        self.assertEqual(escolher_mes([((2026, 12), 900), ((2026, 11), 10)]), ((2026, 12), 900))


def _r(vinculo, bruto=None, cargo="AUXILIAR", id=None, admissao=None, lotacao="", liquido=None, **x):
    return {"vinculo": vinculo, "bruto": bruto, "liquido": liquido, "cargo": cargo, "id": id, "admissao": admissao,
            "lotacao": lotacao, **x}


class Contar(unittest.TestCase):
    def test_contagens_e_somas(self):
        f = Folha("2026-11", [
            _r("Estatutário", 3000, id=1, admissao="2010-01-01", lotacao="EDUCAÇÃO", liquido=2500),
            _r("Estatutário", 500, id=1, liquido=400),   # a mesma matrícula de novo: soma, não conta duas vezes
            _r("Comissionado", 9000, id=2, admissao="2026-02-10", lotacao="GABINETE", liquido=7000),
            _r("Contrato", 2000, id=3, admissao="2024-01-15", lotacao="SAÚDE", liquido=1800),
            _r("Agente Político", 25000, cargo="PREFEITO", id=4, liquido=20000),
            _r("Agente Político", 26000, cargo="SECRETÁRIO DE SAÚDE", id=5, liquido=21000),
            _r("Estatutário", 30000, cargo="MÉDICO", id=6, liquido=24000),
            _r("", 1000, id=7),
        ], campos={"vinculo": "regime"})
        out = contar(f)
        self.assertEqual(f.registros, [])   # a lista some depois da contagem
        self.assertEqual(out["registros"], 7)
        self.assertEqual((out["efetivo"], out["comissionado"], out["temporario"], out["politico"], out["sem_vinculo"]),
                         (2, 1, 1, 2, 1))
        self.assertEqual(out["bruto_soma"], 3500 + 9000 + 2000 + 25000 + 26000 + 30000 + 1000)
        self.assertEqual(out["liquido_soma"], 2900 + 7000 + 1800 + 20000 + 21000 + 24000)
        self.assertEqual(out["subsidio_prefeito"], 25000)
        self.assertEqual(out["acima_prefeito"], 1)   # o médico; o secretário é agente político
        self.assertEqual(json.loads(out["admitidos_12m"]), {"comissionado": 1})
        self.assertEqual(json.loads(out["admissoes_mes"]), {"2024-01": 1, "2026-02": 1})
        self.assertEqual(json.loads(out["areas"])["educacao"], 1)
        self.assertEqual(json.loads(out["valores_vinculo"])["Agente Político"], 2)
        self.assertEqual(out["campo_vinculo"], "regime")

    def test_sem_prefeito_nao_conta_acima(self):
        out = contar(Folha("2026-11", [_r("Estatutário", 50000)]))
        self.assertEqual((out["subsidio_prefeito"], out["acima_prefeito"]), ("", ""))

    def test_efetivo_em_comissao_pelo_filtro(self):
        out = contar(Folha("2026-11", [_r("Estatutário"), _r("Estatutário"), _r("Estatutário")], efetivo_comissao=2))
        self.assertEqual((out["efetivo"], out["efetivo_comissao"]), (1, 2))

    def test_faltando_entra_como_sem_vinculo(self):
        out = contar(Folha("2026-11", [_r("Estatutário")], faltando=4))
        self.assertEqual((out["registros"], out["sem_vinculo"]), (5, 4))

    def test_valores_demais_nao_sao_gravados(self):
        out = contar(Folha("2026-11", [_r(f"VALOR {i}") for i in range(80)]))
        self.assertEqual(json.loads(out["valores_vinculo"]), {"(valores demais)": 80})

    def test_saida_so_tem_numeros_e_categorias(self):
        out = contar(Folha("2026-11", [_r("Estatutário", 3000, cargo="PREFEITO", id="123", nome="FULANO DE TAL",
                                          cpf="***.123.456-**")]))
        texto = json.dumps(out, ensure_ascii=False)
        self.assertNotIn("FULANO", texto)
        self.assertNotIn("123.456", texto)


class ExtrasPortalTP(unittest.TestCase):
    def test_diarias_confianca_e_frota(self):
        from html import escape
        from urllib.parse import parse_qs, urlsplit

        from orcamento_pipeline.folha_municipal.quadro import extras_portaltp

        respostas = {
            ("json_diarias", "2026", "11"): [{"valor": 300.0, "especie": "Original"}, {"valor": 200.0, "especie": "Original"}],
            ("json_diarias", "2026", "10"): [{"valor": 100.0, "especie": "Original"}, {"valor": 100.0, "especie": "Anulação"}],
            ("json_cargos_confianca", "2026", "11"): [{"matricula": "1"}, {"matricula": "2"}, {"matricula": "2"}],
            ("json_frota_veiculos", "", ""): [
                {"ano_fabricacao": "2016", "propriedade": "Compõe o Patrimônio do Município (Veículo ou Equipamento)"},
                {"ano_fabricacao": "2020", "propriedade": "Locado"},
                {"ano_fabricacao": "2024", "propriedade": "Compõe o Patrimônio do Município (Veículo ou Equipamento)"}],
        }

        class Http:
            def chamar(self, url, corpo=None, cabecalhos=None):
                u = urlsplit(url)
                q = parse_qs(u.query)
                chave = (u.path.rsplit("/", 1)[1], q.get("ano", [""])[0], q.get("mes", [""])[0])
                regs = respostas.get(chave, [])
                return 200, ('<string xmlns="http://tempuri.org/">' + escape(json.dumps(regs)) + "</string>").encode()

        class P:
            host, http = "x-es.portaltp.com.br", Http()

        out = extras_portaltp(P(), 2026, 11)
        self.assertEqual((out["diarias_12m_n"], out["diarias_12m_soma"]), (3, 500.0))
        self.assertEqual(out["confianca_lista"], 2)
        self.assertEqual((out["frota_n"], out["frota_de_terceiros"], out["frota_idade_mediana"]), (3, 1, 6))


class MesPortalTP(unittest.TestCase):
    def test_folha_avulsa_nao_vale_pelo_mes(self):
        from unittest import mock

        from orcamento_pipeline.folha_municipal import quadro
        from orcamento_pipeline.folha_municipal.robos import portaltp

        pessoas = {(2026, 10): 6, (2026, 9): 900}
        lidos = []

        class P:
            host = "x-ba.portaltp.com.br"

            def __init__(self, host):
                pass

            def mes(self, ano, mes):
                lidos.append((ano, mes))
                return [{"nome": "A", "regime": "Efetivo", "matricula": str(i)} for i in range(pessoas.get((ano, mes), 0))]

        with mock.patch.object(portaltp, "PortalTP", P), mock.patch.object(quadro, "extras_portaltp", lambda *a: {}):
            f = quadro.ler_portaltp({"link": "https://x-ba.portaltp.com.br/", "ultimo_mes": "2026-10"})
        self.assertEqual((f.mes, len(f.registros)), ("2026-09", 900))
        self.assertEqual(lidos[0], (2026, 10))
        self.assertEqual(len([m for m in lidos if pessoas.get(m)]), 2)


class OrgaosNucleoGov(unittest.TestCase):
    def test_prefeitura_le_os_fundos_e_deixa_a_camara(self):
        from orcamento_pipeline.folha_municipal.quadro import orgaos_nucleogov

        class NG:
            def um(self, acao, **_):
                return [{"id": "1", "valor": "CÂMARA MUNICIPAL DE X"}, {"id": "3", "valor": "Prefeitura Municipal de X"},
                        {"id": "5", "valor": "Fundo Municipal de Gestão dos Rec do FUNDEB"}]

        self.assertEqual(orgaos_nucleogov(NG(), "servidores_cnt", "prefeitura"), ["3", "5"])
        self.assertEqual(orgaos_nucleogov(NG(), "servidores_cnt", "camara"), ["1"])
        self.assertEqual(orgaos_nucleogov(NG(), "sgservidores", "prefeitura"), [None])


class FolhaGuardada(unittest.TestCase):
    def test_pessoa_e_data(self):
        from orcamento_pipeline.folha_municipal.quadro import data_iso, pessoa

        o = {"ibge": "4200000", "orgao": "prefeitura"}
        p1 = pessoa(o, "12345678901")
        self.assertRegex(p1, r"^[a-z]{10}$")   # só letras: nunca parece CPF
        self.assertEqual(p1, pessoa(o, "12345678901"))
        self.assertNotEqual(p1, pessoa({"ibge": "4200001", "orgao": "prefeitura"}, "12345678901"))
        self.assertEqual(pessoa(o, None), "")
        self.assertEqual(data_iso("06/03/2017"), "2017-03-06")
        self.assertEqual(data_iso("2017-03-06T00:00:00"), "2017-03-06")
        self.assertEqual(data_iso("31/02/2017"), "")

    def test_grava_parquet_sem_cpf(self):
        import tempfile
        from pathlib import Path

        import duckdb

        from orcamento_pipeline.folha_municipal.quadro import gravar_servidores

        o = {"uf": "SC", "municipio": "X", "orgao": "prefeitura", "ibge": "4200000", "empresa": "portaltp"}
        f = Folha("2026-11", [
            _r("Estatutário", 3000.5, cargo="PROFESSOR", id="11122233344", admissao="06/03/2017", lotacao="EDUCAÇÃO",
               liquido=2500, nome="MARIA DA SILVA", situacao="Ativo", unidade="PREFEITURA",
               verbas={"Salario Base": 3000.5}, cpf="111.222.333-44"),
            _r("Comissionado", None, cargo="ASSESSOR\nTÉCNICO", nome="JOÃO"),
        ], fonte="https://x-sc.portaltp.com.br/consultas/pessoal/servidores.aspx")
        with tempfile.TemporaryDirectory() as tmp:
            arq = gravar_servidores("portaltp", o, f, None, Path(tmp), "2026-12-20")
            self.assertEqual(arq, Path(tmp) / "portaltp" / "2026-11" / "4200000-prefeitura.parquet")
            con = duckdb.connect()
            cols = {n: t for n, t, *_ in con.execute(f"DESCRIBE SELECT * FROM '{arq}'").fetchall()}
            self.assertNotIn("cpf", cols)
            self.assertEqual(cols["bruto"], "DOUBLE")
            linhas = con.execute(f"SELECT nome, cargo, grupo, area, admissao, bruto, verbas, pessoa FROM '{arq}' "
                                 "ORDER BY nome DESC").fetchall()
            self.assertEqual(linhas[0][:6], ("MARIA DA SILVA", "PROFESSOR", "efetivo", "educacao", "2017-03-06", 3000.5))
            self.assertEqual(json.loads(linhas[0][6]), {"Salario Base": 3000.5})
            self.assertNotIn("11122233344", linhas[0][7])
            self.assertEqual(linhas[1][:3], ("JOÃO", "ASSESSOR TÉCNICO", "comissionado"))
            self.assertIsNone(linhas[1][5])
            self.assertEqual(list(Path(tmp).rglob("*.tmp")), [])

    def test_cpf_de_digito_valido_vira_marca(self):
        from orcamento_pipeline.folha_municipal.quadro import _limpo, cpf_valido

        self.assertTrue(cpf_valido("52998224725"))       # o CPF de exemplo dos geradores de teste
        self.assertFalse(cpf_valido("52998224726"))
        self.assertFalse(cpf_valido("11111111111"))
        self.assertEqual(_limpo("ASSESSOR  529.982.247-25"), "ASSESSOR [CPF]")
        self.assertEqual(_limpo("33903600000 - ESTAGIARIOS"), "33903600000 - ESTAGIARIOS")   # código da despesa

    def test_sem_registros_nao_grava(self):
        from orcamento_pipeline.folha_municipal.quadro import gravar_servidores
        self.assertIsNone(gravar_servidores("ipm", {"ibge": "1", "orgao": "prefeitura"}, Folha("2026-11", [])))


class UmOrgao(unittest.TestCase):
    def test_erro_do_portal_nao_para_a_rodada(self):
        from orcamento_pipeline.folha_municipal import quadro

        def falha(o):
            raise ConnectionError("fora do ar")

        o = {"uf": "SC", "municipio": "X", "orgao": "prefeitura", "ibge": "1", "empresa": "betha"}
        antigo = quadro.LEITORES["betha"]
        quadro.LEITORES["betha"] = falha
        try:
            linha = um_orgao("betha", o, {})
        finally:
            quadro.LEITORES["betha"] = antigo
        self.assertEqual(linha["situacao"], "erro")
        self.assertIn("fora do ar", linha["detalhe"])


if __name__ == "__main__":
    unittest.main()
