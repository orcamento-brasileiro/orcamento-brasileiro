"""Robô da JP Sistemas sem rede: páginas falsas no formato do portal (registros no flight do Next.js)."""

import json
import unittest
import urllib.parse

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import jpsistemas as jp

BASE = "https://www.camaradeexemplo.al.gov.br/recursos-humanos/folha-de-pagamento"
NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
             "Novembro", "Dezembro", "13º"]


def registro(i, ano, mes, nome, cargo, bruto, liquido, vinculo="VEREADORES (ELETIVO)"):
    return {"id_folha_pagamento": i, "ano": str(ano), "mes": NOMES_MES[mes - 1], "matricula": str(i), "nome": nome,
            "cpf": "***.123.456-**", "cargo": cargo, "vinculo": vinculo, "orgao": "CAMARA MUNICIPAL DE EXEMPLO",
            "data_admissao": "2025-01-02", "valor_bruto": str(bruto), "valor_desconto": "100",
            "valor_liquido": str(liquido), "mes_n": mes, "carga_horaria": None, "salario_base": None}


def html(regs, n_total=None):
    """Como o portal: os registros dentro de um texto JSON (escapado) passado ao self.__next_f.push, em dois pedaços,
    e o total da busca no texto da página."""
    flight = '5:["$","div",null,{"data":' + json.dumps(regs, ensure_ascii=False) + "}]\n"
    meio = len(flight) // 2
    partes = [flight[:meio], flight[meio:]]
    rodape = f"<p>Mostrando de 1 até 10 de {n_total} registros encontrados.</p>" if n_total else ""
    if n_total == 0:   # a busca de fato não achou nada (a página vazia por falha do portal não traz o aviso)
        rodape = "<span>Nenhum resultado encontrado!</span>"
    return "<html><body>" + rodape + "".join(
        f"<script>self.__next_f.push([1,{json.dumps(p, ensure_ascii=False)}])</script>" for p in partes) + "</body></html>"


def folha():
    """Câmara de exemplo: 3 vereadores e 1 assessor por mês, de 01/2025 a 10/2026, mais o 13º de 2025."""
    regs, i = [], 0
    meses = [(2025, m) for m in range(1, 13)] + [(2025, 13)] + [(2026, m) for m in range(1, 11)]
    for ano, mes in meses:
        for nome, cargo, bruto in [("ANA", "VEREADORA PRESIDENTE", 9000), ("BETO", "VEREADOR", 6500),
                                   ("CAIO", "VEREADOR", 6500), ("DUDA", "ASSESSOR DE VEREADOR", 1600)]:
            i += 1
            regs.append(registro(i, ano, mes, nome, cargo, bruto, bruto * 0.8,
                                 "COMISSIONADO" if cargo.startswith("ASSESSOR") else "VEREADORES (ELETIVO)"))
    # do mais novo para o mais velho, como o portal (13º antes de dezembro)
    return sorted(regs, key=lambda r: (int(r["ano"]), r["mes_n"], r["nome"]), reverse=True)


class PortalFalso(jp.Jp):
    def __init__(self, final=BASE + "?mes=Abril&anos=2026", regs=None, falhas=None):
        super().__init__(http=object())
        self.final, self.regs, self.pedidos = final, folha() if regs is None else regs, []
        self.falhas = dict(falhas or {})   # (cargo, página) -> quantas vezes a página vem vazia

    def endereco(self, link):
        self.pedidos.append(link)
        return self.final

    def pagina(self, url):
        self.pedidos.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        sel = [r for r in self.regs if q.get("cargo", "") in r["cargo"]]
        p = int(q.get("page", 1))
        if self.falhas.get((q.get("cargo"), p)):
            self.falhas[(q.get("cargo"), p)] -= 1
            return html([])
        return html(sel[(p - 1) * 10:p * 10], len(sel))


ORGAO = {"uf": "AL", "municipio": "Exemplo", "orgao": "camara", "ibge": "2700607", "empresa": "jp-sistemas",
         "link": "https://exemplo.al.leg.br/gestao-de-pessoal/folha-de-pagamento/busca?mes=Abril&anos=2026"}


class TestJpSistemas(unittest.TestCase):
    def test_registros_le_so_os_campos_guardados(self):
        regs = jp.registros(html([registro(7, 2026, 10, "ANA", "VEREADORA", 6500, "5270.71")]))
        self.assertEqual(regs, [{"id": 7, "ano": 2026, "mes": 10, "nome": "ANA", "cargo": "VEREADORA",
                                 "vinculo": "VEREADORES (ELETIVO)", "bruto": 6500.0, "liquido": 5270.71}])
        self.assertEqual(jp.registros("<html>sem flight</html>"), [])

    def test_coleta_os_ultimos_meses_sem_o_13o_e_sem_assessor(self):
        portal = PortalFalso()
        linhas, resumo = jp.coletar(ORGAO, 12, portal)
        self.assertEqual(resumo["consulta"], BASE)
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 12)
        self.assertEqual(resumo["cargos"], "VEREADOR; VEREADORA PRESIDENTE")
        self.assertEqual(len(linhas), 36)
        comps = sorted({x.competencia for x in linhas})
        self.assertEqual((comps[0], comps[-1]), ("2025-11", "2026-10"))   # 12 meses, sem o 13º (mes_n 13)
        self.assertNotIn("DUDA", {x.nome for x in linhas})
        ana = next(x for x in linhas if x.nome == "ANA" and x.competencia == "2026-10")
        self.assertEqual((ana.mandato, ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         ("vereador", 9000.0, 7200.0, "VEREADORES (ELETIVO)", "jp-sistemas"))
        self.assertEqual(ana.ibge, 2700607)
        self.assertEqual(ana.fonte, BASE + "?ano=2026&mes=10&cargo=VEREAD")
        self.assertNotIn("cpf", vars(ana))

    def test_para_de_paginar_ao_passar_da_janela(self):
        portal = PortalFalso()
        jp.coletar(ORGAO, 3, portal)
        paginas = [u for u in portal.pedidos if "cargo=VEREAD" in u]
        # 3 meses x 4 registros com VEREAD = 12 registros; a 3ª página já é toda de antes da janela
        self.assertEqual(len(paginas), 3)
        self.assertTrue(all(u.startswith(BASE + "?") for u in portal.pedidos[1:]))

    def test_pagina_vazia_no_meio_e_pedida_de_novo(self):
        portal = PortalFalso(falhas={("VEREAD", 2): 1})
        linhas, _ = jp.coletar(ORGAO, 12, portal)
        self.assertEqual(len(linhas), 36)
        self.assertEqual(sum(u.endswith("cargo=VEREAD&page=2") for u in portal.pedidos), 2)

    def test_primeira_pagina_vazia_sem_aviso_e_pedida_de_novo(self):
        portal = PortalFalso(falhas={("VEREAD", 1): 2})
        linhas, _ = jp.coletar(ORGAO, 12, portal)
        self.assertEqual(len(linhas), 36)
        with self.assertRaises(ConnectionError):
            jp.coletar(ORGAO, 12, PortalFalso(falhas={("VEREAD", 1): 3}))

    def test_pagina_vazia_de_novo_vira_erro(self):
        with self.assertRaises(ConnectionError):
            jp.coletar(ORGAO, 12, PortalFalso(falhas={("VEREAD", 2): 3}))

    def test_total(self):
        self.assertEqual(jp.total("Mostrando de 1 até 10 de 1030 registros encontrados."), 1030)
        self.assertIsNone(jp.total("<html></html>"))

    def test_sem_eleitos(self):
        regs = [registro(1, 2026, 10, "DUDA", "MOTORISTA", 2000, 1800, "EFETIVO")]
        linhas, resumo = jp.coletar(ORGAO, 12, PortalFalso(regs=regs))
        self.assertEqual((linhas, resumo["ultimo_mes"]), ([], ""))

    def test_link_que_nao_leva_a_folha(self):
        with self.assertRaises(SemConsulta):
            jp.coletar(ORGAO, 12, PortalFalso(final="https://exemplo.al.gov.br/"))


if __name__ == "__main__":
    unittest.main()
