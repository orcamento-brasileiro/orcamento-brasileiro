"""Testes do robô do portal io.org.br, sem rede: uma API falsa que responde como a de verdade (10 linhas por página).

    uv run -q python -m unittest tests.test_folha_municipal_ioorg
"""

from __future__ import annotations

import json
import unittest
from dataclasses import asdict
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import ioorg

INFOS = {
    "ba/camaragloria": {"cod_orgao_org": 2245, "des_nome_org": "Câmara Municipal de Glória", "des_nome_mun": "Glória",
                        "des_uf_est": "BA", "cod_tipo_orgao_tor": 2},
    "ba/gloria": {"cod_orgao_org": 2598, "des_nome_org": "Prefeitura Municipal de Glória", "des_nome_mun": "Glória",
                  "des_uf_est": "BA", "cod_tipo_orgao_tor": 1},
    # Um domínio que a API casa com outro órgão (como www.gloria.ba.leg.br, que devolve a prefeitura).
    "www.gloria.ba.leg.br": {"cod_orgao_org": 2598, "des_nome_org": "Prefeitura Municipal de Glória",
                             "des_nome_mun": "Glória", "des_uf_est": "BA", "cod_tipo_orgao_tor": 1},
    "ba/camaracaravelas": {"cod_orgao_org": 3675, "des_nome_org": "Câmara Municipal de Caravelas",
                           "des_nome_mun": "Caravelas", "des_uf_est": "BA", "cod_tipo_orgao_tor": 2},
}


def _r(nome, comp, tipo="Agente Político", base=10432.39, decimo=0.0, grat=0.0):
    # Como a API: o CPF mascarado na tela e o inteiro em "toSend" (o robô não pode guardar nenhum dos dois).
    return {"des_nome_servidor_sa2": nome, "des_cpf_servidor_sa2": "123.***.***-**",
            "des_cpf_servidor_sa2toSend": "12345678901", "num_competencia_sa2": comp,
            "num_valor_salario_base_sa2": base, "num_valor_salario_gratificacao_sa2": grat,
            "num_valor_salario_vantagens_sa2": 0.0, "num_valor_salario_familia_sa2": 0.0,
            "num_valor_salario_ferias_sa2": 0.0, "num_valor_salario_horas_extras_sa2": 0.0,
            "num_valor_salario_13_sa2": decimo, "des_tipo_cargo_tca": tipo, "num_carga_horaria_trabalhada_sa2": 40,
            "num_valor_desconto_inss_sa2": 0.0,
            "num_tipo_funcao_atual_servidor_sa2": "Agente Politico" if tipo == "Agente Político" else "Demais",
            "des_cargo_emprego_pec": tipo}


class HttpFalso:
    """Responde orgao/info pelo gov-path e FolhaPagamento/Listar pela folha de cada órgão, 10 por página."""

    def __init__(self, folhas, infos=None):
        self.folhas = folhas   # {cod: [linhas]}
        self.infos = INFOS if infos is None else infos
        self.pedidos = []

    def chamar(self, url, corpo=None, cabecalhos=None):
        gov = (cabecalhos or {}).get("gov-path")
        self.pedidos.append((url, corpo, gov))
        if url.endswith("orgao/info"):
            info = self.infos.get(gov)
            return 200, json.dumps(info or {"cod_orgao_org": 0}).encode()
        assert url.endswith("FolhaPagamento/Listar"), url
        assert self.infos[gov]["cod_orgao_org"] == corpo["cod_orgao_org"]
        linhas = self.folhas.get(corpo["cod_orgao_org"], [])
        ano, mes = corpo["num_competencia_sa2"], corpo["num_competencia_mes_sa2"]
        nome = corpo["des_nome_servidor_sa2"].upper()   # como a API: "começa com", sem diferença de maiúsculas
        sel = [r for r in linhas if (not ano or r["num_competencia_sa2"].startswith(ano))
               and (not mes or r["num_competencia_sa2"].endswith("/" + mes))
               and r["des_nome_servidor_sa2"].upper().startswith(nome)]
        sel.sort(key=lambda r: (-int(r["num_competencia_sa2"].replace("/", "")), r["des_nome_servidor_sa2"]))
        p = corpo["pagina"]
        if p < 1:
            return 400, b'{"message":"Bad Request"}'
        pag = [r | {"count": len(sel)} for r in sel[(p - 1) * 10:p * 10]]
        return 200, json.dumps(pag).encode()


def _camara_gloria():
    linhas = []
    vereadores = [f"VEREADOR {i:02d}" for i in range(11)]
    for comp in ["2026/04", "2026/03", "2026/01", "2025/12"]:   # fevereiro sem folha (buraco)
        for v in vereadores:
            linhas.append(_r(v, comp, decimo=10432.39 if comp == "2025/12" else 0.0))
        linhas += [_r(f"SERVIDOR {i}", comp, tipo="Cargo Comissionado", base=2000) for i in range(7)]
    return linhas


GLORIA = {"ibge": "2911402", "uf": "BA", "municipio": "Glória", "orgao": "camara",
          "link": "https://portal.io.org.br/folha-pagamento", "site": "https://www.gloria.ba.leg.br/"}
CARAVELAS = {"ibge": "2906907", "uf": "BA", "municipio": "Caravelas", "orgao": "camara",
             "link": "https://portal.io.org.br/ba/camaracaravelas/homepage", "site": "https://camaradecaravelas.ba.gov.br/"}


class TestAcharOrgao(unittest.TestCase):
    def test_link_com_orgao(self):
        self.assertEqual(ioorg.candidatos(CARAVELAS), ["ba/camaracaravelas"])

    def test_link_sem_orgao_tenta_pelo_nome_e_confere_o_tipo(self):
        cands = ioorg.candidatos(GLORIA)
        self.assertEqual(cands[0], "ba/camaragloria")
        self.assertIn("www.gloria.ba.leg.br", cands)
        api = ioorg.Api(HttpFalso({}))
        gov, info = ioorg.achar_orgao(api, GLORIA)
        self.assertEqual((gov, info["cod_orgao_org"]), ("ba/camaragloria", 2245))

    def test_link_em_dominio_proprio_entra_nos_candidatos(self):
        # Câmaras da Bahia com o portal io.org.br no próprio domínio (transparencia.<câmara>.ba.gov.br)
        o = {"ibge": "2925303", "uf": "BA", "municipio": "Porto Seguro", "orgao": "camara",
             "link": "https://transparencia.cmexemplo.ba.gov.br/folha", "site": "https://www.cmexemplo.ba.gov.br/"}
        cands = ioorg.candidatos(o)
        self.assertEqual(cands[0], "ba/camaraportoseguro")
        self.assertEqual(cands[-2:], ["transparencia.cmexemplo.ba.gov.br", "www.cmexemplo.ba.gov.br"])
        # o domínio do próprio io.org.br não é candidato
        self.assertNotIn("portal.io.org.br", ioorg.candidatos(GLORIA))

    def test_grafia_antiga_do_municipio_vale(self):
        # O portal escreve "Lagedo do Tabocal" e "Santa Teresinha"; o orgaos.csv, "Lajedo" e "Santa Terezinha".
        infos = {"transparencia.cmlagedo.ba.gov.br": {
            "cod_orgao_org": 2475, "des_nome_org": "Câmara Municipal de Lagedo do Tabocal",
            "des_nome_mun": "Lagedo do Tabocal", "des_uf_est": "BA", "cod_tipo_orgao_tor": 2}}
        o = {"ibge": "2919108", "uf": "BA", "municipio": "Lajedo do Tabocal", "orgao": "camara",
             "link": "https://transparencia.cmlagedo.ba.gov.br/servidores", "site": ""}
        gov, info = ioorg.achar_orgao(ioorg.Api(HttpFalso({}, infos)), o)
        self.assertEqual(info["cod_orgao_org"], 2475)
        self.assertEqual(ioorg._grafia("Santa Teresinha"), ioorg._grafia("Santa Terezinha"))
        self.assertNotEqual(ioorg._grafia("Glória"), ioorg._grafia("Caravelas"))

    def test_dominio_que_aponta_outro_orgao_nao_vale(self):
        # Sem ba/camaragloria, só o domínio do site responde, e com a prefeitura: não serve para a Câmara.
        infos = {k: v for k, v in INFOS.items() if k != "ba/camaragloria"}
        with self.assertRaises(SemConsulta) as e:
            ioorg.achar_orgao(ioorg.Api(HttpFalso({}, infos)), GLORIA)
        self.assertIn("Prefeitura Municipal de Glória", str(e.exception))


class TestColetar(unittest.TestCase):
    def coletar(self, orgao, folhas, meses=3):
        http = HttpFalso(folhas)
        p = ioorg.Portal(orgao, ioorg.Api(http))
        return ioorg.coletar(orgao, meses, p), http

    def test_camara_so_agentes_politicos_com_paginas_e_buraco(self):
        (linhas, resumo), http = self.coletar(GLORIA, {2245: _camara_gloria()})
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["ultimo_mes"], "2026-04")
        self.assertEqual(sorted({ln.competencia for ln in linhas}), ["2026-01", "2026-03", "2026-04"])
        self.assertEqual(len(linhas), 33)
        self.assertTrue(all(ln.mandato == "vereador" and ln.cargo == "Agente Político" for ln in linhas))
        self.assertTrue(all(ln.bruto == 10432.39 and ln.liquido is None for ln in linhas))
        self.assertEqual(resumo["consulta"], "https://portal.io.org.br/ba/camaragloria/folha-pagamento")
        # 18 linhas por mês: duas páginas em cada mês pedido.
        paginas = [c["pagina"] for u, c, g in http.pedidos if c and c["num_competencia_sa2"] == "2026"
                   and c["num_competencia_mes_sa2"] == "04"]
        self.assertEqual(paginas, [1, 2])

    def test_decimo_terceiro_em_linha_propria(self):
        (linhas, resumo), _ = self.coletar(GLORIA, {2245: _camara_gloria()}, meses=4)
        dez = [ln for ln in linhas if ln.competencia == "2025-12"]
        self.assertEqual(len(dez), 22)
        self.assertEqual({ln.situacao for ln in dez}, {"mensal", "13º salário"})
        self.assertTrue(all(ln.bruto == 10432.39 for ln in dez))

    def test_nada_de_cpf(self):
        (linhas, _), _ = self.coletar(GLORIA, {2245: _camara_gloria()})
        texto = json.dumps([asdict(ln) for ln in linhas], ensure_ascii=False)
        self.assertNotIn("12345678901", texto)
        self.assertNotIn("123.***", texto)

    def test_folha_vazia_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            self.coletar(CARAVELAS, {})

    def test_prefeitura_sem_cargo_nao_adivinha(self):
        # Prefeito, vice e secretários vêm todos como "Agente Político": sem o nome do TSE na folha, sem consulta,
        # e sem varrer a folha.
        pref = GLORIA | {"orgao": "prefeitura"}
        folha = [_r(f"SECRETARIO {i}", "2026/09", base=21000.0) for i in range(24)] + [_r("FULANO", "2026/09", base=34774.64)]
        tse = [("PREFEITO", "CICRANO DE TAL"), ("VICE-PREFEITO", "BELTRANA DE TAL")]
        with mock.patch.object(ioorg, "eleitos_2024", return_value=tse), self.assertRaises(SemConsulta) as e:
            (_, _), http = self.coletar(pref, {2598: folha})
        self.assertIn("Agente Político", str(e.exception))

    def test_prefeitura_com_folha_vazia_diz_que_esta_vazia(self):
        pref = GLORIA | {"orgao": "prefeitura"}
        with mock.patch.object(ioorg, "eleitos_2024", return_value=[("PREFEITO", "CICRANO DE TAL")]), \
                self.assertRaises(SemConsulta) as e:
            self.coletar(pref, {})
        self.assertIn("vazia", str(e.exception))

    def test_prefeitura_pelo_nome_do_tse(self):
        # Barro Preto e Piatã: o prefeito vem como "Agente Político" sem cargo; o vice também tem um cargo efetivo
        # (não conta), um homônimo mais longo não conta, e antes de 2025 (outro mandato) não conta. O TSE escreve
        # "JOÃO" e a folha "JOAO": a segunda busca, sem acento, acha.
        pref = GLORIA | {"orgao": "prefeitura"}
        folha = [_r("SECRETARIO 1", c, base=9000.0) for c in ("2026/09", "2026/08")]
        folha += [_r("JOAO DA SILVA", c, base=20000.0) for c in ("2026/09", "2026/08", "2026/07", "2024/12")]
        folha += [_r("JOAO DA SILVA SOBRINHO", "2026/09", base=5000.0)]
        folha += [_r("MARIA SOUZA", c, base=10000.0) for c in ("2026/09", "2026/08")]
        folha += [_r("MARIA SOUZA", "2026/09", tipo="Cargo Efetivo", base=2026.25)]
        tse = [("PREFEITO", "JOÃO DA SILVA"), ("VICE-PREFEITO", "MARIA SOUZA"), ("VEREADOR", "SECRETARIO 1")]
        with mock.patch.object(ioorg, "eleitos_2024", return_value=tse):
            (linhas, resumo), http = self.coletar(pref, {2598: folha}, meses=2)
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual(resumo["ultimo_mes"], "2026-09")
        par = sorted((ln.mandato, ln.competencia, ln.bruto) for ln in linhas)
        self.assertEqual(par, [("prefeito", "2026-08", 20000.0), ("prefeito", "2026-09", 20000.0),
                               ("vice-prefeito", "2026-08", 10000.0), ("vice-prefeito", "2026-09", 10000.0)])
        self.assertEqual({ln.cargo for ln in linhas},
                         {"PREFEITO (pelo nome, TSE 2024)", "VICE-PREFEITO (pelo nome, TSE 2024)"})
        # Só buscas pelo nome, com o ano vazio: a folha inteira nunca é varrida.
        buscas = [c for u, c, g in http.pedidos if c]
        self.assertTrue(buscas and all(c["des_nome_servidor_sa2"] and c["num_competencia_sa2"] == "" for c in buscas))

    def test_orgao_desconhecido(self):
        orgao = {"ibge": "1", "uf": "BA", "municipio": "Nenhures", "orgao": "camara",
                 "link": "https://portal.io.org.br/folha-pagamento", "site": ""}
        with self.assertRaises(SemConsulta):
            ioorg.Portal(orgao, ioorg.Api(HttpFalso({})))


if __name__ == "__main__":
    unittest.main()
