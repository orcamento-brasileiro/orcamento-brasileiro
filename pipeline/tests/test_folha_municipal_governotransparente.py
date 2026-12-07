"""Robô do Governo Transparente, sem rede: páginas falsas no formato do portal."""

import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import governotransparente as gt

FOLHA = "https://folha.governotransparente.com.br"


def _form(titulo: str, cargos: dict[str, str], ano: int, meses: list[str], anos: list[int]) -> str:
    """O formulário (nome que não existe): título, selects, links dos anos e dos meses, cabeçalho da tabela."""
    ops = "".join(f'<option  value="{v}">{t}</option>' for v, t in cargos.items())
    links = "".join(f'<li><a href="/X/foff/listar-por/funcionariosresumo/{a}01">{a}</a></li>' for a in anos)
    links += "".join(f'<li><a href="/X/foff/listar-por/funcionariosresumo/{ano}{m}">{m}</a></li>' for m in meses)
    return f"""<html><h2 class="acessibilidade">{titulo}</h2>
<!-- <a href="/X/foff/listar-por/funcionariosresumo/201712">comentário não conta</a> -->
<form><select id="tipo_vinculo" name="tipo_vinculo"><option value="">SELECIONE</option>
<option value="7">AGENTE POLITICO</option></select>
<select id="tipo_cargo" name="tipo_cargo"><option value="">SELECIONE O CARGO</option>{ops}</select>
<select name="tipo_setor"><option value="3">SETOR: VEREADORES</option></select></form>
{links}
<table id="thetable"><thead><tr><th class="details-control"></th><th>Matr&iacute;cula</th><th>Nome</th><th>CPF</th>
<th>Cargo</th><th>Situação</th><th>Remuneração Bruta</th><th>Descontos</th><th>Líquido</th></tr></thead><tbody>
</tbody></table></html>"""


def _tabela(pessoas: list[tuple], com_valores=True) -> str:
    cab = "<th>Matrícula</th><th>Nome</th><th>CPF</th><th>Cargo</th><th>Situação</th>"
    if com_valores:
        cab += "<th>Remuneração Bruta</th><th>Descontos</th><th>Líquido</th>"
    linhas = ""
    for mat, nome, cargo, bruto, liq in pessoas:
        det = (f'<div class="row"><div class="col-lg-3">Total Proventos : {bruto}</div>'
               f'<div class="col-lg-3">Total Descontos : R$ 1,00</div><div class="col-lg-3">Líquidio : {liq}</div></div>')
        valores = f"<td>{bruto}</td><td>R$ 1,00</td><td>{liq}</td>" if com_valores else ""
        linhas += (f'<tr><td class="details-control"><div style="display:none">{det}</div></td>'
                   f"<td>{mat}</td><td>{nome}</td><td>123.XXX.XXX-00</td><td>{cargo}</td><td>ATIVO</td>{valores}</tr>")
    return (f'<table id="thetable"><thead><tr><th class="details-control"></th>{cab}</tr></thead>'
            f"<tbody>{linhas}</tbody></table>")


class HttpFalso:
    """Responde pela URL: {trecho: html} (o primeiro trecho que aparece na URL ganha); o resto é 500."""

    def __init__(self, paginas: list[tuple[str, str]]):
        self.paginas, self.pedidos = paginas, []

    def chamar(self, url, corpo=None, cabecalhos=None):
        self.pedidos.append(url)
        for trecho, h in self.paginas:
            if trecho in url:
                return 200, h.encode()
        return 500, b"erro"


CAMARA = {"ibge": "2300200", "uf": "CE", "municipio": "Acaraú", "orgao": "camara",
          "link": f"{FOLHA}/230020002/foff/listar-por/funcionarios/202604"}
CARGOS_CAMARA = {"1": "AGENTE ADMINISTRATIVO", "2": "VEREADOR", "4": "PRESIDENTE DA CAMARA",
                 "9": "ASSESSOR DE VEREADOR", "11": "VEREADOR PRESIDENTE           "}


def _camara():
    base = f"{FOLHA}/230020002/foff/listar-por/funcionariosresumo"
    form = _form("CÂMARA MUNICIPAL DE ACARAÚ - CE", CARGOS_CAMARA, 2026, ["01", "02", "13", "99"], [2025, 2026])
    form_2025 = _form("CÂMARA MUNICIPAL DE ACARAÚ - CE", CARGOS_CAMARA, 2025, ["11", "12", "13"], [2025, 2026])
    ver = _tabela([("0680", "FULANO DE TAL", "1-VEREADOR", "R$ 13.900,00", "R$ 6.923,00"),
                   ("0681", "BELTRANA", "1-VEREADOR", "R$ 13.900,00", "R$ 10.269,88")])
    pres = _tabela([("0001", "CICLANO", "4-PRESIDENTE DA CAMARA", "R$ 13.900,00", "R$ 592,12")])
    return HttpFalso([
        (f"{base}/202501?", form_2025), (f"{base}?nome=", form),
        ("tipo_cargo=2", ver), ("tipo_cargo=4", pres), ("tipo_cargo=11", _tabela([])),
    ])


class GovernoTransparente(unittest.TestCase):
    def test_camara(self):
        http = _camara()
        linhas, resumo = gt.coletar(CAMARA, 3, gt.Portal(http, http))
        self.assertEqual(resumo["meses_publicados"], 3)
        self.assertEqual(resumo["ultimo_mes"], "2026-02")
        self.assertEqual(resumo["cargos"], "PRESIDENTE DA CAMARA; VEREADOR; VEREADOR PRESIDENTE")
        # 13º (13) e adiantamento (99) ficam de fora; dezembro de 2025 vem da página do ano.
        self.assertEqual(sorted({l.competencia for l in linhas}), ["2025-12", "2026-01", "2026-02"])
        self.assertEqual(len(linhas), 9)   # 3 pessoas × 3 meses
        f = next(l for l in linhas if l.nome == "FULANO DE TAL" and l.competencia == "2026-02")
        self.assertEqual((f.mandato, f.cargo, f.bruto, f.liquido, f.situacao),
                         ("vereador", "VEREADOR", 13900.0, 6923.0, "ATIVO"))
        self.assertEqual(f.empresa, "governo-transparente")
        self.assertIn("tipo_cargo=2", f.fonte)
        # Só os cargos de mandato são pedidos (nada de "ASSESSOR DE VEREADOR" nem a folha inteira).
        self.assertFalse([u for u in http.pedidos if "tipo_cargo=1&" in u + "&" or "tipo_cargo=9" in u])
        self.assertTrue(all("tipo_cargo=" in u or "nome=" in u for u in http.pedidos))

    def test_sem_cpf(self):
        http = _camara()
        linhas, _ = gt.coletar(CAMARA, 1, gt.Portal(http, http))
        self.assertNotIn("123.", repr(linhas))

    def test_valores_so_nos_detalhes(self):
        """Portal que não mostra os valores na tabela: vêm do bloco de detalhes (Total Proventos, Líquidio)."""
        org = {"ibge": "2104305", "uf": "MA", "municipio": "Godofredo Viana", "orgao": "prefeitura",
               "link": f"{FOLHA}/210430501/foff"}
        form = _form("PREFEITURA MUNICIPAL DE GODOFREDO VIANA (MA)",
                     {"33": "PREFEITO", "46": "SECRETARIA DE GABINETE DO PREFEITO", "53": "VICE PREFEITO"},
                     2026, ["09", "10"], [2026])
        http = HttpFalso([("nome=", form),
                          ("tipo_cargo=33", _tabela([("1", "PREFEITO X", "137-PREFEITO", "R$ 19.000,00",
                                                      "R$ 13.967,38")], com_valores=False)),
                          ("tipo_cargo=53", _tabela([], com_valores=False))])
        linhas, resumo = gt.coletar(org, 12, gt.Portal(http, http))
        self.assertEqual(resumo["meses_publicados"], 2)
        self.assertEqual([(l.competencia, l.mandato, l.bruto, l.liquido) for l in linhas],
                         [("2026-10", "prefeito", 19000.0, 13967.38), ("2026-09", "prefeito", 19000.0, 13967.38)])
        self.assertFalse([u for u in http.pedidos if "tipo_cargo=46" in u])

    def test_codigo_pelo_portal_antigo(self):
        """Link do portal antigo (www.../transparencia/folha/<id>): o código da folha vem do iframe."""
        org = {"ibge": "2303956", "uf": "CE", "municipio": "Chorozinho", "orgao": "prefeitura",
               "link": "https://chorozinho.ce.gov.br/link?link=https:%2F%2Fwww.governotransparente.com.br"
                       "%2F12229487?clean=true"}
        form = _form("PREFEITURA MUNICIPAL DE CHOROZINHO", {"5": "PREFEITO(A) MUNICIPAL"}, 2026, ["11"], [2026])
        http = HttpFalso([
            ("www.governotransparente.com.br/transparencia/folha/12229487",
             '<iframe src="https://folha.governotransparente.com.br/230395601/fon"></iframe>'),
            ("230395601/fon/listar-por/funcionariosresumo?nome=", form),
            ("tipo_cargo=5", _tabela([("1", "PREFEITA Y", "137-PREFEITO(A) MUNICIPAL", "R$ 16.527,00", "-")]))])
        linhas, resumo = gt.coletar(org, 12, gt.Portal(http, http))
        self.assertIn("230395601/fon", resumo["consulta"])
        self.assertEqual([(l.nome, l.bruto, l.liquido) for l in linhas], [("PREFEITA Y", 16527.0, None)])

    def test_codigo_pelo_ibge_e_outro_orgao(self):
        """Site próprio sem link da folha: tenta o código do IBGE. Se a página for de outro órgão, não serve."""
        org = {"ibge": "2509701", "uf": "PB", "municipio": "Monteiro", "orgao": "prefeitura",
               "link": "https://www.monteiro.pb.gov.br/portal-da-transparencia/quadro-funcional/"}
        http = HttpFalso([("monteiro.pb.gov.br", "<a href='https://folha.governotransparente.com.br//fon'>folha</a>"),
                          ("250970101/foff/listar-por/funcionariosresumo?nome=",
                           _form("CÂMARA MUNICIPAL DE MONTEIRO", {"2": "VEREADOR"}, 2026, ["01"], [2026]))])
        with self.assertRaises(SemConsulta) as e:
            gt.coletar(org, 12, gt.Portal(http, http))
        self.assertIn("outro órgão", str(e.exception))

    def test_titulo_de_outro_orgao_com_cargos_do_orgao(self):
        """Título errado (diz Câmara), mas os cargos são de prefeitura: vale a folha (Chaval/CE, 230390701)."""
        org = {"ibge": "2303907", "uf": "CE", "municipio": "Chaval", "orgao": "prefeitura",
               "link": f"{FOLHA}/230390701/foff"}
        form = _form("CÂMARA MUNICIPAL DE CHAVAL - CE",
                     {"3": "AUX. SECRETARIA", "8": "PREFEITO MUNICIPAL", "9": "VICE-PREFEITO"}, 2026, ["10"], [2026])
        http = HttpFalso([("nome=", form),
                          ("tipo_cargo=8", _tabela([("1", "PREFEITO Z", "8-PREFEITO MUNICIPAL", "R$ 15.000,00",
                                                     "R$ 11.000,00")])),
                          ("tipo_cargo=9", _tabela([]))])
        linhas, _ = gt.coletar(org, 12, gt.Portal(http, http))
        self.assertEqual([(l.mandato, l.competencia, l.bruto) for l in linhas], [("prefeito", "2026-10", 15000.0)])
        # Título de prefeitura com cargos de Câmara também passa; cargos misturados não desfazem a dúvida.
        self.assertTrue(gt.cargos_do_orgao(["VEREADOR"], "camara"))
        self.assertFalse(gt.cargos_do_orgao(["VEREADOR", "PREFEITO"], "prefeitura"))

    def test_titulo_generico(self):
        """Portal cujo título é só "ENTIDADE": vale o código do IBGE do órgão."""
        org = dict(CAMARA, municipio="Crato", ibge="2304202",
                   link=f"{FOLHA}/230420202/foff/listar-por/funcionarios/202604")
        form = _form("ENTIDADE", {"2": "VEREADOR"}, 2026, ["03"], [2026])
        http = HttpFalso([("nome=", form), ("tipo_cargo=2", _tabela([("1", "X", "VEREADOR", "R$ 1,00", "R$ 1,00")]))])
        linhas, _ = gt.coletar(org, 12, gt.Portal(http, http))
        self.assertEqual(len(linhas), 1)

    def test_presidente_so_com_vinculo_de_eleito(self):
        """Na Câmara, o cargo "PRESIDENTE" é pedido; conta como vereador só quem tem vínculo de eleito."""
        org = dict(CAMARA, municipio="Barroquinha", ibge="2301950",
                   link=f"{FOLHA}/230195002/foff/listar-por/funcionarios/202611")
        form = _form("CÂMARA MUNICIPAL DE BARROQUINHA", {"2": "VEREADOR", "7": "PRESIDENTE",
                                                         "8": "ASSESSOR DA PRESIDENCIA"}, 2026, ["11"], [2026])
        pres = ('<table><thead><tr><th class="details-control"></th><th>Nome</th><th>Vínculo</th><th>Cargo</th>'
                '<th>Remuneração Bruta</th></tr></thead><tbody>'
                '<tr><td class="details-control"></td><td>PRESIDENTE ELEITO</td><td>22-AGENTE POLITICO</td>'
                '<td>7-PRESIDENTE</td><td>R$ 9.000,00</td></tr>'
                '<tr><td class="details-control"></td><td>PRESIDENTE DE COMISSAO</td><td>23-COMISSIONADO</td>'
                '<td>7-PRESIDENTE</td><td>R$ 3.000,00</td></tr></tbody></table>')
        http = HttpFalso([("nome=", form), ("tipo_cargo=7", pres), ("tipo_cargo=2", _tabela([]))])
        linhas, _ = gt.coletar(org, 12, gt.Portal(http, http))
        self.assertEqual([(l.nome, l.mandato, l.cargo, l.bruto) for l in linhas],
                         [("PRESIDENTE ELEITO", "vereador", "PRESIDENTE", 9000.0)])
        self.assertFalse([u for u in http.pedidos if "tipo_cargo=8" in u])
        # Na prefeitura, "PRESIDENTE" não é pedido.
        self.assertFalse(gt.cargo_pedido("PRESIDENTE", camara=False))
        self.assertTrue(gt.cargo_pedido("VICE-PRESIDENTE", camara=True))
        self.assertFalse(gt.cargo_pedido("PRESIDENTE DA COMISSAO DE LICITACAO", camara=True))

    def test_sem_folha(self):
        org = {"ibge": "2100000", "uf": "MA", "municipio": "X", "orgao": "camara",
               "link": f"{FOLHA}/210000002/foff/listar-por/funcionarios/202401"}
        http = HttpFalso([])
        with self.assertRaises(SemConsulta):
            gt.coletar(org, 12, gt.Portal(http, http))

    def test_mandato(self):
        self.assertEqual(gt.mandato_gt("1-VEREADOR"), "vereador")
        self.assertEqual(gt.mandato_gt("137-PREFEITO(A) MUNICIPAL"), "prefeito")
        self.assertEqual(gt.mandato_gt("AGENTE POLITICO (PREFEITO)"), "prefeito")
        self.assertEqual(gt.mandato_gt("AGENTE POLÍTICO - VICE-PREFEITO"), "vice-prefeito")
        self.assertEqual(gt.mandato_gt("VEREADOR(A)                   "), "vereador")
        self.assertIsNone(gt.mandato_gt("SECRETARIO DO VICE PREFEITO"))
        self.assertIsNone(gt.mandato_gt("ASSESSOR DE VEREADOR"))
        self.assertIsNone(gt.mandato_gt("AGENTE POLITICO"))


if __name__ == "__main__":
    unittest.main()
