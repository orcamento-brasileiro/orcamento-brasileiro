"""Robô da Habeas Data sem rede: páginas falsas do transparencia-hd.com.br."""

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import habeasdata as hd

ORGAO = {"ibge": "3122009", "uf": "MG", "municipio": "Divino", "orgao": "prefeitura",
         "empresa": "outra:habeasdata.com.br", "link": "https://apps.habeasdata.com.br/t_pref_div_remse"}


def formulario(nome="Prefeitura Municipal De Divino", vinculos=("AG.POLITICO", "COMISSIONADO", "Prefeito/Vice",
                                                               "CARGO ELETIVO CONSELHEIRO TUTELAR", "Terceiros(4W-&gt;Win)")):
    ops = "".join(f"<option>{v}</option>" for v in vinculos)
    return f"""<html><form id='frmConsulta' action="{hd.RESULTADO}">
<select class="form-control"
   name="ano" id="ano"><option value="2026">2026</option><option value="2025">2025</option></select>
<select class="form-control" name="vinculo" id="vinculo"><option value="">Sem Filtro</option>{ops}</select>
</form><footer><h5>{nome}	</h5></footer></html>"""


CABECALHO = """<table><thead><tr>
<th></th><th>Data<br>Referência</th><th>Matrícula</th><th>Nome</th><th>Cargo</th><th>Data<br>Admissão</th>
<th>Data<br>Desligamento</th><th>Vínculo</th><th>Lotação</th><th>Carga Horária</th><th>Tipo de<br> folha</th>
<th>Valor<br>Bruto</th><th>Valor<br>Líquido</th></tr></thead><tbody>"""


def linha(mes, ano, nome, cargo, vinculo, bruto, liquido):
    return f"""<tr name='details' data-data_ref="{ano}-{mes:02d}-28" data-matri_servd="60" data-toggle="collapse">
<td><i class="fa"></i></td><td>{mes:02d}/{ano}</td><td name="matri_servd"><b>60</b></td><td>{nome}</td>
<td>{cargo}</td><td>01/01/2021</td><td></td><td>{vinculo}</td><td>PREFEITURA</td><td>40</td>
<td>Folha Mensal</td><td style='text-align:right'>R$ {bruto}</td><td style='text-align:right'>R$ {liquido}</td></tr>
<tr class="collapse"><td colspan="15"><table><thead><tr><th>Cargo</th><th>Nível</th></tr></thead></table></td></tr>"""


def resultado(linhas, pagina, ultima):
    links = "".join(f'<li><a href="{hd.RESULTADO}?ano=2026&amp;vinculo=X&amp;page={p}">{p}</a></li>'
                    for p in range(1, ultima + 1) if p != pagina)
    return CABECALHO + "".join(linhas) + f"</tbody></table><ul class='pagination'>{links}</ul>"


class SessaoFalsa:
    """Prefeitura com prefeito e vice em 'Prefeito/Vice' e um chefe de gabinete em 'AG.POLITICO'."""

    def __init__(self, form=None, meses_2026=11):
        self.form = form or formulario()
        self.meses_2026 = meses_2026
        self.pedidos = []

    def destino(self, url):
        return url + " https://transparencia-hd.com.br/consulta/remuneracao/?cod_empre=34"

    def dados(self, ano, vinculo):
        meses = range(self.meses_2026, 0, -1) if ano == "2026" else range(12, 0, -1)
        out = []
        for m in meses:
            if vinculo == "Prefeito/Vice":
                out.append(linha(m, ano, "MARIA DA SILVA", "PREFEITO", vinculo, "16.634,18", "12.252,16"))
                out.append(linha(m, ano, "JOSE SOUZA", "VICE PREFEITO", vinculo, "8.316,45", "6.237,95"))
            elif vinculo == "AG.POLITICO":
                out.append(linha(m, ano, "ANA LIMA", "CHEFE DE GABINETE-CC1", vinculo, "5.147,59", "4.760,09"))
        return out

    def pedir(self, url):
        self.pedidos.append(url)
        if url.startswith(hd.FORMULARIO.format(cod="")):
            return 200, url, self.form
        assert url.startswith(hd.RESULTADO), url
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))
        assert q["folha"] == "1" and q["mes"] == ""
        assert q["vinculo"] in ("AG.POLITICO", "Prefeito/Vice"), q["vinculo"]
        todas = self.dados(q["ano"], q["vinculo"])
        n = int(q.get("page", "1"))
        ultima = max(1, -(-len(todas) // 10))
        return 200, url, resultado(todas[(n - 1) * 10:n * 10], n, ultima)


class TestLeitura(unittest.TestCase):
    def test_vinculos_politicos(self):
        self.assertEqual(hd.vinculos_politicos(formulario()), ["AG.POLITICO", "Prefeito/Vice"])
        f = formulario(vinculos=("CARGO ELETIVO", "CARGO ELETIVO - PRESIDENTE DA CÂMARA", "AGENTE POLÍTICO",
                                 "EFETIVO", "Conselheiros Tutelares"))
        self.assertEqual(hd.vinculos_politicos(f),
                         ["CARGO ELETIVO", "CARGO ELETIVO - PRESIDENTE DA CÂMARA", "AGENTE POLÍTICO"])

    def test_opcoes_desfaz_entidades(self):
        self.assertIn("Terceiros(4W->Win)", hd.opcoes(formulario(), "vinculo"))
        self.assertEqual(hd.opcoes(formulario(), "ano"), ["2026", "2025"])

    def test_linhas_da_tabela_descarta_o_resto(self):
        p = resultado([linha(10, "2026", "MARIA", "PREFEITO", "Prefeito/Vice", "16.634,18", "12.252,16")], 1, 1)
        (r,) = hd.linhas_da_tabela(p)
        self.assertEqual(r, {"competencia": "2026-10", "nome": "MARIA", "cargo": "PREFEITO",
                             "vinculo": "Prefeito/Vice", "tipo": "Folha Mensal", "bruto": 16634.18,
                             "liquido": 12252.16})

    def test_vice_presidente_da_camara(self):
        self.assertEqual(hd.mandato_hd("VICE PRESIDENTE CÂMARA", camara=True), "vereador")
        self.assertIsNone(hd.mandato_hd("VICE PRESIDENTE CÂMARA", camara=False))
        self.assertIsNone(hd.mandato_hd("VICE DIRETOR ESCOLAR", camara=True))
        self.assertEqual(hd.mandato_hd("VICE PREFEITO", camara=False), "vice-prefeito")

    def test_codigo_e_confere(self):
        self.assertEqual(hd.codigo("x https://transparencia-hd.com.br/?cod_empre=62"), "62")
        self.assertTrue(hd.confere("Prefeitura Municipal De Divino", ORGAO))
        self.assertFalse(hd.confere("Câmara Municipal De Divino", ORGAO))
        self.assertFalse(hd.confere("Prefeitura Municipal De Matutina", ORGAO))
        # o portal escreve "Abadias Dos Dourados": uma letra a mais ainda é a cidade; outra cidade parecida não é
        abadia = {"orgao": "prefeitura", "municipio": "Abadia dos Dourados"}
        self.assertTrue(hd.confere("Prefeitura Municipal De Abadias Dos Dourados", abadia))
        self.assertFalse(hd.confere("Prefeitura Municipal De Monte Alegre", {"orgao": "prefeitura",
                                                                            "municipio": "Monte Carmelo"}))

    def test_proxima_pagina(self):
        self.assertTrue(hd.tem_proxima(resultado([], 1, 3), 1))
        self.assertFalse(hd.tem_proxima(resultado([], 3, 3), 3))


class TestColetar(unittest.TestCase):
    def test_doze_meses_em_dois_anos(self):
        s = SessaoFalsa()
        linhas, resumo = hd.coletar(ORGAO, 12, s)
        self.assertEqual(resumo["ultimo_mes"], "2026-11")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "PREFEITO; VICE PREFEITO")
        self.assertIn("cod_empre=34", resumo["consulta"])
        self.assertEqual(len(linhas), 24)   # o chefe de gabinete fica de fora
        self.assertEqual({l.competencia for l in linhas} >= {"2026-11", "2025-12"}, True)
        self.assertNotIn("2025-11", {l.competencia for l in linhas})
        p = next(l for l in linhas if l.mandato == "prefeito" and l.competencia == "2026-11")
        self.assertEqual((p.nome, p.bruto, p.liquido, p.situacao), ("MARIA DA SILVA", 16634.18, 12252.16,
                                                                    "Prefeito/Vice"))
        self.assertEqual(p.empresa, "habeasdata")
        # 2026 tem 22 linhas de Prefeito/Vice: 3 páginas
        self.assertEqual(sum("vinculo=Prefeito%2FVice" in u and "ano=2026" in u for u in s.pedidos), 3)

    def test_ano_completo_nao_pede_o_anterior(self):
        s = SessaoFalsa(meses_2026=12)
        linhas, resumo = hd.coletar(ORGAO, 12, s)
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertFalse(any("ano=2025" in u for u in s.pedidos))

    def test_buraco_nao_puxa_meses_velhos(self):
        """Ano anterior vazio: a janela fica nos meses corridos até o último, sem buscar meses mais velhos."""
        s = SessaoFalsa(meses_2026=10)
        s.dados_orig = s.dados
        s.dados = lambda ano, v: s.dados_orig(ano, v) if ano == "2026" else []
        linhas, resumo = hd.coletar(ORGAO, 12, s)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 10)
        self.assertEqual(min(l.competencia for l in linhas), "2026-01")

    def test_seletivo_nao_e_politico(self):
        f = formulario(vinculos=("CONT.PROC. SELETIVO", "CARGO ELETIVO"))
        self.assertEqual(hd.vinculos_politicos(f), ["CARGO ELETIVO"])

    def test_sem_vinculo_politico(self):
        s = SessaoFalsa(form=formulario(vinculos=("EFETIVO", "COMISSIONADO")))
        with self.assertRaises(SemConsulta):
            hd.coletar(ORGAO, 12, s)

    def test_orgao_trocado(self):
        s = SessaoFalsa(form=formulario(nome="Câmara Municipal De Divino"))
        with self.assertRaises(SemConsulta):
            hd.coletar(ORGAO, 12, s)


if __name__ == "__main__":
    unittest.main()
