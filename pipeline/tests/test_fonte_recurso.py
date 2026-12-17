"""A fonte do recurso de cada pagamento (fonte_recurso.py): a tabela da STN e os códigos de emenda."""

from __future__ import annotations

import unittest
from unittest import mock

from orcamento_pipeline import fonte_recurso as fr
from orcamento_pipeline import pagamentos_qlik as pq
from orcamento_pipeline import pagamentos_to as to

CNPJ = "04368898000106"


class TesteFonteDoRecurso(unittest.TestCase):
    def test_codigo_da_stn(self):
        self.assertEqual(fr.classe("500"), fr.PROPRIO)
        self.assertEqual(fr.classe("1540"), fr.FUNDEB)
        self.assertEqual(fr.classe("2600"), fr.UNIAO)            # o 2 na frente é dinheiro de anos anteriores
        self.assertEqual(fr.classe("1621"), fr.ESTADO)
        self.assertEqual(fr.classe("1706"), fr.EMENDA_UNIAO)     # transferência especial, a "emenda Pix"
        self.assertEqual(fr.classe("710"), fr.EMENDA_ESTADO)
        self.assertEqual(fr.classe("754"), fr.CREDITO)
        self.assertEqual(fr.classe("757"), fr.OUTRAS)            # depósito judicial
        self.assertEqual(fr.classe(""), fr.OUTRAS)

    def test_codigo_de_acompanhamento_vale_mais(self):
        self.assertEqual(fr.classe("600", "3110"), fr.EMENDA_UNIAO)
        self.assertEqual(fr.classe("700", "3120"), fr.EMENDA_UNIAO)
        self.assertEqual(fr.classe("701", "3210"), fr.EMENDA_ESTADO)
        self.assertEqual(fr.classe("500", "1002"), fr.PROPRIO)   # marcador da saúde, não de emenda
        self.assertEqual(fr.classe("600", "3101"), fr.UNIAO)     # calamidade, sem emenda

    def test_pela_descricao(self):
        self.assertEqual(fr.classe(descricao="Transferência Especial da União"), fr.EMENDA_UNIAO)
        self.assertEqual(fr.classe(descricao="TRANSFERÊNCIA ESPECIAL DOS ESTADOS"), fr.EMENDA_ESTADO)
        self.assertEqual(fr.classe(descricao="Recursos não Vinculados de Impostos"), fr.PROPRIO)
        self.assertEqual(fr.classe(descricao="Transferencia Especial - Estado"), fr.EMENDA_ESTADO)

    def test_tocantins_rec_vinculado(self):
        self.assertEqual(to.fonte("16003110000000 - Emenda Parl. Individual Manutencao SUS"), (fr.EMENDA_UNIAO, "3110"))
        self.assertEqual(to.fonte("15001002000000 - ASPS - Acoes e Servicos Publicos de Saud"), (fr.PROPRIO, "1002"))
        self.assertEqual(to.fonte("27060000000000 - Transferencia Especial da Uniao"), (fr.EMENDA_UNIAO, "0000"))

    def test_resumo_com_fonte(self):
        def l(chave, pago, fontes, doc=CNPJ, pf=False):
            return pq.Linha(chave=chave, unidade="PM", doc=doc, nome="EMPRESA X", pessoa_fisica=pf, grupo="3",
                            modalidade="90", elemento="39", empenhado=pago, pago=pago, fontes=fontes)
        resumo, _ = pq.resumir([l("1", 100.0, {fr.EMENDA_UNIAO: 60.0, fr.PROPRIO: 40.0}),
                                l("2", 50.0, {fr.EMENDA_ESTADO: 50.0}, doc="PF 123", pf=True)])
        self.assertEqual(resumo["fontes"][fr.EMENDA_UNIAO], 60)
        self.assertEqual(resumo["fontes"][fr.EMENDA_ESTADO], 50)
        self.assertEqual(sum(resumo["fontes"]), resumo["pago"])
        # A pessoa física paga com emenda entra na soma, mas nunca na lista de quem recebeu.
        self.assertEqual(resumo["deEmenda"], [["EMPRESA X", CNPJ, 60]])

    def test_sem_fonte_nao_grava(self):
        resumo, _ = pq.resumir([pq.Linha(chave="1", unidade="PM", doc=CNPJ, nome="X", pessoa_fisica=False, grupo="3",
                                         modalidade="90", elemento="39", empenhado=1.0, pago=1.0)])
        self.assertNotIn("fontes", resumo)
        self.assertNotIn("deEmenda", resumo)

    def test_rotulos_so_no_site_quando_aprovado(self):
        mun = {"1": {"fontes": [1] * len(fr.FONTES)}}
        self.assertEqual(fr.rotulos("XX", mun), {})

    def test_no_site_poe_e_tira_os_rotulos(self):
        mun = {"1": {"fontes": [1] * len(fr.FONTES)}}
        with mock.patch.object(fr, "NO_SITE", {"XX"}):
            doc = fr.no_site({"uf": "XX", "ano": 2025, "mun": mun})
            self.assertEqual(doc["fontes"], fr.FONTES)
            self.assertEqual(list(doc)[-1], "mun")
        self.assertNotIn("fontes", fr.no_site({"uf": "XX", "fontes": fr.FONTES, "mun": mun}))
        for uf in ("SP", "RJ"):   # gravam os rótulos sozinhos; a cópia não pode tirá-los
            self.assertIn("fontes", fr.no_site({"uf": uf, "fontes": fr.FONTES, "mun": mun}))


    def test_codigo_com_acompanhamento_e_descricao(self):
        """O que veio do classificador do PR #302 (pagamentos_fontes_stn.py), que agora só repassa para cá."""
        casos = [
            ("1500000100", "", "RECURSOS NAO VINCULADOS DE IMPOSTOS", fr.PROPRIO),
            ("2706000124", "", "", fr.EMENDA_UNIAO),
            ("16003110", "", "SUS - BLOCO DE MANUTENCAO", fr.EMENDA_UNIAO),   # CO no mesmo número
            ("1701000139", "", "CONVENIOS DOS ESTADOS ORIGINARIAS DE EMENDAS PARLAMENTARES", fr.EMENDA_ESTADO),
            ("1500", "", "RECURSOS ORDINARIOS - EMENDA IMPOSITIVA", fr.EMENDA_VEREADOR),
            ("", "", "Transferências Federais", fr.UNIAO),
            ("", "", "Recursos de Operações de Crédito Internas", fr.CREDITO),
            ("", "", "Saúde - Emenda Constitucional 29", fr.OUTRAS),   # não é emenda parlamentar
            ("", "", "Recursos não decorrentes de emendas", fr.OUTRAS),
            ("572", "", "", fr.OUTRAS),   # convênio de outro município, não empréstimo
        ]
        for codigo, co, descricao, esperado in casos:
            with self.subTest(codigo=codigo, descricao=descricao):
                self.assertEqual(fr.classe(codigo, co, descricao), esperado)

    def test_modulo_antigo_repassa(self):
        from orcamento_pipeline import pagamentos_fontes_stn as stn
        self.assertEqual(stn.classificar("1701000139", "CONVENIOS DOS ESTADOS ORIGINARIAS DE EMENDAS PARLAMENTARES"),
                         fr.EMENDA_ESTADO)
        self.assertEqual(stn.classificar("600", "", co="3120"), fr.EMENDA_UNIAO)
        self.assertEqual(stn.partes("15003110"), (500, "3110"))
        self.assertEqual(stn.partes("abc"), (None, ""))

if __name__ == "__main__":
    unittest.main()
