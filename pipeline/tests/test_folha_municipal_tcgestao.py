"""Robô da TC Gestão Pública sem rede: um portal falso que responde ao formulário e à exportação em CSV."""

import unittest
from datetime import date
from unittest import mock

from orcamento_pipeline.folha_municipal.comum import SemConsulta
from orcamento_pipeline.folha_municipal.robos import tcgestao

CAB = ("Órgão;Nome;CPF;Vínculo;Cargo;Salário;Benefícios/Outras Vantagens/Comissão;Previdência;I.R.R.F.;"
       "Outros Descontos;Total dos Proventos;Total dos Descontos;Salário Líquido")


def linha(nome, cargo, bruto, liquido, vinculo="Eletivo"):
    return (f"GABINETE;{nome};123.456.-;{vinculo};{cargo};{bruto};R$ 0,00;R$ 951,62;R$ 0,00;R$ 0,00;{bruto};"
            f"R$ 0,00;{liquido}")


FOLHA = [linha("ANA PREFEITA", "PREFEITO", "R$ 20.025,00", "R$ 14.736,93"),
         linha("BETO VICE", "VICE PREFEITO", "R$ 15.000,00", "R$ 8.877,60"),
         linha("CARLA CHEFE", "CHEFE DE GABINETE PREFEITO", "R$ 4.500,00", "R$ 3.860,03", "Comissionado"),
         linha("DANI VEREADORA", "VEREADOR PRESIDENTE", "R$ 12.000,00", "R$ 9.000,00"),
         linha("EDU GARI", "GARI", "R$ 1.518,00", "R$ 1.400,00", "Efetivo")]


class PortalFalso(tcgestao.Portal):
    """Folha publicada até 10/2026, sem 08/2026. Guarda os pedidos; a exportação usa o filtro do último POST."""

    def __init__(self, pagina="<form>name=\"Ano\" ExportToCSV</form>", ultimo=(2026, 10), vazios=((2026, 8),)):
        super().__init__("https://portalanadia.tcgestaopublica.com.br")
        self.pagina, self.ultimo, self.vazios = pagina, ultimo, set(vazios)
        self.pedidos, self.filtro = [], None

    def chamar(self, caminho, form=None):
        self.pedidos.append((caminho, dict(form) if form else None))
        if caminho == "/Folha" and form is None:
            return 200, "text/html", self.pagina.encode()
        if caminho == "/Folha":
            self.filtro = form
            return 200, "text/html", b"<html/>"
        assert caminho == "/Folha/ExportToCSV", caminho
        f = self.filtro
        mes = tcgestao.MESES.index(f["Mes"]) + 1
        chave = (int(f["Ano"]), mes)
        corpo = [CAB]
        if chave <= self.ultimo and chave not in self.vazios:
            corpo += [x for x in FOLHA if f["Cargo"].upper() in x.split(";")[4]]
        return 200, "text/csv", "\r\n".join(corpo).encode("cp1252")


ANADIA = {"uf": "AL", "municipio": "Anadia", "orgao": "prefeitura", "ibge": "2700201",
          "empresa": "outra:tcgestaopublica.com.br", "link": "http://portalanadia.tcgestaopublica.com.br/Folha"}


class TestTcGestao(unittest.TestCase):
    def test_coleta_eleitos_dos_ultimos_meses(self):
        p = PortalFalso()
        linhas, resumo = tcgestao.coletar(ANADIA, 3, p, hoje=date(2026, 12, 5))
        self.assertEqual(resumo["consulta"], "https://portalanadia.tcgestaopublica.com.br/Folha")
        self.assertEqual(resumo["ultimo_mes"], "2026-10")
        self.assertEqual(resumo["meses_publicados"], 2)   # 10 e 09/2026; 08/2026 veio vazio
        self.assertEqual(resumo["cargos"], "PREFEITO; VEREADOR PRESIDENTE; VICE PREFEITO")
        self.assertEqual(sorted((x.competencia, x.mandato) for x in linhas),
                         sorted((c, m) for c in ("2026-10", "2026-09")
                                for m in ("prefeito", "vice-prefeito", "vereador")))
        ana = next(x for x in linhas if x.nome == "ANA PREFEITA" and x.competencia == "2026-10")
        self.assertEqual((ana.bruto, ana.liquido, ana.situacao, ana.empresa),
                         (20025.0, 14736.93, "Eletivo", "tcgestao"))
        self.assertEqual(ana.ibge, 2700201)
        self.assertNotIn("cpf", vars(ana))

    def test_pede_so_os_cargos_de_mandato(self):
        p = PortalFalso()
        tcgestao.coletar(ANADIA, 1, p, hoje=date(2026, 10, 5))
        filtros = {f["Cargo"] for c, f in p.pedidos if c == "/Folha" and f}
        self.assertNotIn("", filtros)
        self.assertIn("PREFEIT", filtros)
        self.assertIn("VEREAD", filtros)

    def test_vereador_presidente_vem_uma_vez(self):
        # casa com VEREAD e com PRESIDENTE, mas é uma linha só
        linhas = tcgestao.folha_eleitos(PortalFalso(), 2026, 10)
        self.assertEqual([r["nome"] for r in linhas].count("DANI VEREADORA"), 1)

    def test_csv_descarta_cpf(self):
        corpo = "\r\n".join([CAB, FOLHA[0]]).encode("cp1252")
        r = tcgestao.ler_csv_folha(corpo, "text/csv")
        self.assertEqual(set(r[0]), {"orgao", "nome", "vinculo", "cargo", "salario", "vantagens", "bruto", "liquido"})
        self.assertEqual(r[0]["cargo"], "PREFEITO")

    def test_csv_sem_colunas_esperadas_e_erro(self):
        with self.assertRaises(ValueError):
            tcgestao.ler_csv_folha(b"a;b;c\r\n1;2;3")

    def test_sem_publicacao(self):
        linhas, resumo = tcgestao.coletar(ANADIA, 3, PortalFalso(ultimo=(2020, 1)), hoje=date(2026, 12, 5))
        self.assertEqual(linhas, [])
        self.assertEqual(resumo["ultimo_mes"], "")

    def test_pagina_sem_consulta(self):
        with self.assertRaises(SemConsulta):
            tcgestao.coletar(ANADIA, 3, PortalFalso(pagina="<html>Em manutenção</html>"), hoje=date(2026, 12, 5))

    def test_link_de_outro_portal(self):
        with self.assertRaises(SemConsulta):
            tcgestao.base_do_link("https://outro.com.br/Folha")
        self.assertEqual(tcgestao.base_do_link("http://portalcmroteiro.tcgestaopublica.com.br/Folha"),
                         "https://portalcmroteiro.tcgestaopublica.com.br")

    def test_total_zerado_usa_salario_e_vantagens(self):
        # Canapi desde 06/2025: Total dos Proventos em zero, valor só em Salário
        cru = ("PREFEITURA;JOSE;123.456.-;AGENTE POLITICO;PREFEITO;R$ 26.000,00;R$ 500,00;R$ 951,62;R$ 5.979,57;"
               "R$ 0,00;R$ 0,00;R$ 0,00;R$ 19.068,81")
        r = tcgestao.ler_csv_folha("\r\n".join([CAB, cru]).encode("cp1252"))[0]
        self.assertEqual(tcgestao.bruto(r), 26500.0)
        self.assertEqual(tcgestao.bruto({"bruto": "R$ 20.025,00", "salario": "R$ 1,00"}), 20025.0)
        self.assertEqual(tcgestao.bruto({"bruto": "R$ 0,00", "salario": "R$ 0,00"}), 0.0)

    def test_exportacao_com_500_manda_o_formulario_de_novo(self):
        class Instavel(PortalFalso):
            falhas = 1

            def chamar(self, caminho, form=None):
                if caminho == "/Folha/ExportToCSV" and self.falhas:
                    self.falhas -= 1
                    self.pedidos.append((caminho, form))
                    return 500, "text/html", b"erro"
                return super().chamar(caminho, form)

        p = Instavel()
        with mock.patch.object(tcgestao.time, "sleep"):
            r = p.folha(2026, 10, "PREFEIT")
        self.assertEqual(len(r), 3)   # PREFEITO, VICE PREFEITO e CHEFE DE GABINETE PREFEITO
        self.assertEqual([c for c, _ in p.pedidos].count("/Folha/ExportToCSV"), 2)

    def test_numero(self):
        self.assertEqual(tcgestao._num("R$ 20.025,00"), 20025.0)
        self.assertIsNone(tcgestao._num(""))


if __name__ == "__main__":
    unittest.main()
