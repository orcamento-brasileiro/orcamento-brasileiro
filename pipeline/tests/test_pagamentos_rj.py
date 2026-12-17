"""Testes do Rio de Janeiro (TCE-RJ e Contas Rio) e do classificador de fontes do Tesouro, com dados de mentira.

    uv run python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from orcamento_pipeline import pagamentos as pb
from orcamento_pipeline import pagamentos_fontes_stn as stn
from orcamento_pipeline import pagamentos_rj as rj
from orcamento_pipeline import pagamentos_sp as sp

CNPJ = "11222333000181"          # empresa (CNPJ válido de exemplo)
CNPJ_MUN = "28521748000159"      # o município (natureza 1244)
CNPJ_PREV = "18531246000155"     # o instituto de previdência do município (autarquia municipal)
CNPJ_MEI = "45723174000110"      # MEI (natureza 2135): conta como pessoa
CPF = "52998224725"              # nunca pode chegar ao resumo

CADASTRO = {
    CNPJ[:8]: ("CONSTRUTORA EXEMPLO LTDA", "2062"),
    CNPJ_MUN[:8]: ("MUNICIPIO DE NITEROI", "1244"),
    CNPJ_PREV[:8]: ("FUNDO NITEROI PREV - FINANCEIRO", "1120"),
    CNPJ_MEI[:8]: ("FULANO DE TAL 52998224725", "2135"),
}


def linha(unidade: str, num: int, doc: str, pago: float, tipo: str = "JURÍDICA") -> dict:
    return {"Ente": "NITEROI", "Unidade": unidade, "Ano": 2025, "Mes": 3, "NumeroEmpenho": num, "TipoPessoa": tipo,
            "CPFCNPJ": doc, "Funcao": "ADMINISTRAÇÃO", "Empenhado": pago, "Liquidado": pago, "Pago": pago}


class FontesStn(unittest.TestCase):
    def test_codigos(self):
        self.assertEqual(stn.classificar("1500000100", "RECURSOS NAO VINCULADOS DE IMPOSTOS"), sp.PROPRIO)
        self.assertEqual(stn.classificar("1540000142", "TRANSFERENCIAS DO FUNDEB"), sp.FUNDEB)
        self.assertEqual(stn.classificar("2706000124", "TRANSFERENCIA ESPECIAL DA UNIAO - ART. 166-A"), sp.EMENDA_UNIAO)
        self.assertEqual(stn.classificar("1710", ""), sp.EMENDA_ESTADO)
        self.assertEqual(stn.classificar("1701000139", "CONVENIOS DOS ESTADOS ORIGINARIAS DE EMENDAS PARLAMENTARES"), sp.EMENDA_ESTADO)
        self.assertEqual(stn.classificar("16003110", "SUS - BLOCO DE MANUTENCAO"), sp.EMENDA_UNIAO)
        self.assertEqual(stn.classificar("1600000181", "SUS PROVENIENTES DO GOVERNO FEDERAL"), sp.UNIAO)
        self.assertEqual(stn.classificar("1621000196", "SUS PROVENIENTES DO GOVERNO ESTADUAL"), sp.ESTADO)
        self.assertEqual(stn.classificar("1754000110", "RECURSOS DE OPERACOES DE CREDITO"), sp.CREDITO)
        self.assertEqual(stn.classificar("", "Transferências Federais"), sp.UNIAO)


class TceRj(unittest.TestCase):
    def test_resumo(self):
        linhas = [
            linha("PREFEITURA NITEROI", 1, CNPJ, 1000.0),
            linha("PREFEITURA NITEROI", 1, CNPJ, 500.0),                 # mesmo empenho, outro mês
            linha("PREFEITURA NITEROI", 2, CNPJ_MUN, 3000.0),            # folha líquida
            linha("PREFEITURA NITEROI", 3, CNPJ_PREV, 400.0),            # contribuição ao instituto: fora do total
            linha("NITEROI PREV", 1, CNPJ_PREV, 700.0),                  # o instituto pagando: aposentadorias
            linha("PREFEITURA NITEROI", 4, CNPJ_MEI, 50.0),              # MEI: pessoa
            linha("PREFEITURA NITEROI", 5, "52*******25", 20.0, "FÍSICA"),
            linha("CONSORCIO INTERMUNICIPAL X", 1, CNPJ, 99.0),         # consórcio: fora
        ]
        r, fora = rj.resumir_tce(linhas, CADASTRO)
        self.assertEqual(r["pago"], 1500 + 3000 + 700 + 50 + 20)
        self.assertEqual(r["intra"], 400)
        self.assertEqual(r["tipos"][pb.EMPRESA], 1500)
        self.assertEqual(r["tipos"][pb.FOLHA], 3000)
        self.assertEqual(r["tipos"][pb.PREVIDENCIA], 700)
        self.assertEqual(r["tipos"][pb.PESSOA], 70)
        self.assertEqual(r["credores"], [["CONSTRUTORA EXEMPLO LTDA", CNPJ, 1500, 1]])
        self.assertEqual(fora["consorcios"], 99)
        texto = json.dumps(r)
        self.assertNotIn(CPF, texto)
        self.assertNotIn("FULANO", texto)


class ContasRio(unittest.TestCase):
    def test_capital(self):
        cab = rj.COLUNAS_RIO
        def l(**k):
            base = dict.fromkeys(cab, "")
            base.update(Exercicio="2025", Codigo_Unidade_Gestora="100001", Descricao_Unidade_Gestora="GABINETE",
                        Valor_Atualizado="0", Valor_Liquido_Pago="0", Valor_Retido_Pago="0")
            base.update(k)
            return ";".join(base[c] for c in cab)
        corpo = "\n".join([";".join(cab),
            l(Codigo_Fonte_Recurso_Detalhada="1706000124", Descricao_Fonte_Recurso_Detalhada="TRANSFERENCIA ESPECIAL DA UNIAO",
              Codigo_Natureza_Despesa="449051", Tipo_Favorecido="PJ", Codigo_Favorecido=CNPJ, Descricao_Favorecido="CONSTRUTORA",
              Nota_Empenho="2025NE1", Forma_Contratacao="Licitação - Dispensa", Valor_Liquido_Pago="900,00", Valor_Retido_Pago="100,00"),
            l(Codigo_Fonte_Recurso_Detalhada="1500000100", Codigo_Natureza_Despesa="339036", Tipo_Favorecido="PF",
              Codigo_Favorecido=CPF, Descricao_Favorecido="FULANO", Nota_Empenho="2025NE2", Valor_Liquido_Pago="50,00"),
            l(Codigo_Fonte_Recurso_Detalhada="1500000100", Codigo_Natureza_Despesa="319011", Tipo_Favorecido="FP",
              Codigo_Favorecido="FP0000001", Descricao_Favorecido="FOLHA DE PAGAMENTO", Nota_Empenho="2025NE3", Valor_Liquido_Pago="2000,00"),
        ]) + "\n"
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "emp.csv"
            arq.write_bytes(corpo.encode("latin-1"))
            r, _ = rj.resumir_rio(arq, 2025)
        self.assertEqual(r["pago"], 3050)
        self.assertEqual(r["tipos"][pb.FOLHA], 2000)
        self.assertEqual(r["fontes"][sp.EMENDA_UNIAO], 1000)
        self.assertEqual(r["deEmenda"], [["CONSTRUTORA", CNPJ, 1000]])
        self.assertEqual(r["semLicitacao"], [["CONSTRUTORA", CNPJ, 1000, 0]])
        texto = json.dumps(r)
        self.assertNotIn(CPF, texto)
        self.assertNotIn("FULANO", texto)


if __name__ == "__main__":
    unittest.main()
