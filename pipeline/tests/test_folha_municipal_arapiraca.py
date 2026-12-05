"""Robô dos portais da Prefeitura e da Câmara de Arapiraca, sem rede."""

from __future__ import annotations

import json
import unittest
import urllib.parse
from datetime import date

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import arapiraca as ar

PREF = {"uf": "AL", "municipio": "Arapiraca", "orgao": "prefeitura", "ibge": "2700300",
        "link": "https://transparencia.arapiraca.al.gov.br/servidores/30013/55237"}
CAMARA = {**PREF, "orgao": "camara", "link": "https://transparencia.arapiraca.al.leg.br/servidores.php?sec=remuneracao"}
ELEITOS = [("PREFEITO", "JOSE LUCIANO BARBOSA DA SILVA"), ("VICE-PREFEITO", "RUTINEIDE PEREIRA MELO DE LIRA")]


def lista(*pessoas):
    linhas = "".join(f"""<tr data-grid-row><td>0100000000000 - GP - GABINETE DO PREFEITO</td><td>{n}</td>
<td>***.681.7**-**</td><td>129030</td><td><a href="https://transparencia.arapiraca.al.gov.br/servidores/{c}"
class="x">Exibir</a></td></tr>""" for n, c in pessoas)
    return f"<table><tbody>{linhas}</tbody></table>"


CAB = ("Servidor;CPF;Matrícula;Competência;Cargo;Lotação;Vínculo;Jornada Semanal;Afastamento;Salário Base;"
       "Salário Bruto;IRRF;Previdência;Outros Descontos;Total de Descontos;Salário Líquido\n")
CSV_PREFEITO_2026 = (CAB +
                     "JOSE LUCIANO BARBOSA DA SILVA;***;129030;06/2026;PREFEITO;GP;ELETIVO;40;;15000;15000;2954.57;"
                     "951.62;0;3906.19;11093.81\n"
                     "JOSE LUCIANO BARBOSA DA SILVA;***;129030;07/2026;PREFEITO;GP;ELETIVO;40;;15000;15000;2967.3;"
                     "951.62;0;3918.92;11081.08\n")
CSV_PREFEITO_2025 = (CAB +
                     "JOSE LUCIANO BARBOSA DA SILVA;***;129030;12/2025;PREFEITO;GP;ELETIVO;40;;0;15000;0;0;0;0;15000\n"
                     "JOSE LUCIANO BARBOSA DA SILVA;***;129030;12/2025;PREFEITO;GP;ELETIVO;40;;15000;15000;2954.57;"
                     "951.62;0;3906.19;11093.81\n")


class SessaoFalsa:
    def __init__(self, camara="[]"):
        self.camara, self.urls = camara, []

    def texto(self, url, form=None, **kw):
        self.urls.append(url)
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if "arapiraca.al.leg.br" in u.netloc:
            return self.camara
        if u.path == "/servidores":
            if q["nome"] == "JOSE LUCIANO BARBOSA DA SILVA":
                return lista(("JOSE LUCIANO BARBOSA DA SILVA", "12739/13074"), ("JOSE LUCIANO DA SILVA", "1/2"))
            return lista()
        if u.path == "/servidores/12739/13074/exportar/csv":
            return {"2026": CSV_PREFEITO_2026, "2025": CSV_PREFEITO_2025}.get(q["exercicio"], CAB)
        raise AssertionError(url)


class TestArapiraca(unittest.TestCase):
    def test_prefeitura_pelo_nome_exato_dos_eleitos(self):
        s = SessaoFalsa()
        linhas, resumo = ar.coletar(PREF, 3, s, hoje=date(2026, 12, 5), eleitos=ELEITOS)
        self.assertEqual([(x.competencia, x.mandato, x.bruto, x.liquido) for x in linhas],
                         [("2026-07", "prefeito", 15000.0, 11081.08), ("2026-06", "prefeito", 15000.0, 11093.81),
                          ("2025-12", "prefeito", 15000.0, 11093.81)])   # dezembro sem a linha do 13º
        self.assertEqual((resumo["ultimo_mes"], resumo["meses_publicados"]), ("2026-07", 3))
        # o homônimo ("JOSE LUCIANO DA SILVA") não é aberto
        self.assertFalse(any("/servidores/1/2" in u for u in s.urls))

    def test_csv_fica_com_a_folha_mensal_de_dezembro(self):
        linhas = ar.ler_csv(CSV_PREFEITO_2025)
        self.assertEqual([(x["mes"], x["bruto"], x["liquido"]) for x in linhas], [(12, 15000.0, 11093.81)])
        self.assertFalse(any("CPF" in x for x in linhas))

    def test_camara_vazia_fica_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            ar.coletar(CAMARA, 12, SessaoFalsa("[]"), hoje=date(2026, 12, 5))

    def test_camara_com_dados_para_com_erro(self):
        with self.assertRaises(RuntimeError):
            ar.coletar(CAMARA, 12, SessaoFalsa(json.dumps([{"nome": "X"}])), hoje=date(2026, 12, 5))


if __name__ == "__main__":
    unittest.main()
