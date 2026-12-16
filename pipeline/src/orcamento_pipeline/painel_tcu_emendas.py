"""Protótipo: quem foi pago com dinheiro de emenda, pelo Painel de Transferências e Emendas do TCU (Controle Social).

    uv run painel-tcu-emendas                      # Pix (transferências especiais), o caso mais limpo
    uv run painel-tcu-emendas --formas pix,voluntaria
    uv run painel-tcu-emendas --amostra 2000       # só as primeiras linhas de cada tabela, para testar

O painel (https://ir.tcu.gov.br/dji) é um Power BI público. O navegador de qualquer visitante pede os dados a
wabi-brazil-south-d-primary-api.analysis.windows.net (o host sai de powerbi.host_do_link), sem login e sem captcha;
aqui é feito o mesmo pedido. Ver docs/levantamento-painel-tcu-emendas.md.

O painel liga três coisas:
- fTransferências: cada repasse da União (2021 em diante) com o código da emenda (12 dígitos, o mesmo do
  Portal da Transparência), o município (código SIAFI), o CNPJ de quem recebeu e a conta bancária (BAC =
  banco + agência + conta) onde o dinheiro caiu;
- fContas Correntes Participantes: o extrato dessa conta (Banco do Brasil e Caixa), somado por ano e por
  participante: quem pôs dinheiro na conta (receita) e quem recebeu dela (despesa);
- dParticipantes: o cadastro de cada CNPJ (nome, cidade, atividade, natureza jurídica).

O painel não diz qual pagamento saiu de qual emenda: diz que a conta recebeu a emenda e pagou tais
fornecedores. Quando a conta só recebe aquela emenda (o caso de quase todas as contas de Pix e de convênio)
isso é a mesma coisa. Quando a conta mistura (fundo a fundo da saúde, por exemplo), o valor de cada fornecedor
é rateado pela parte da emenda no que entrou na conta. As duas colunas saem separadas: "pago_conta" (o que a conta
pagou ao fornecedor, que se repete em cada emenda da mesma conta: não somar) e "pago_emenda" (o rateio).

Só entra fornecedor com CNPJ: os pedidos já filtram "Tipo Participante = CNPJ" e o CPF de pessoa física nem
chega até aqui. Firma individual e MEI têm CNPJ e entram, como entram no Portal da Transparência.

Saída (fora do git): data/painel-tcu-emendas/transferencias.parquet, contas.parquet, fornecedores.parquet.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

import duckdb

from . import cidades as c
from . import powerbi
from .federal import siafi_para_ibge

LINK = "eyJrIjoiZTdjYmQxZmYtNzEwYi00MmRlLWJjYTgtYzM3ZTZkZDY2Njg0IiwidCI6ImJmMTU4MTg4LTlhMTEtNDRjMi1iN2ZjLTIxZTg1NjEzYmEyNyJ9"
PASTA = c.RAIZ / "data" / "painel-tcu-emendas"

T, E, C, P = "fTransferências", "dEmendas Parlamentares", "fContas Correntes Participantes", "dParticipantes"
FORMAS = {"pix": "Transf. Especial", "voluntaria": "Transf. Voluntária", "fundo": "Fundo a Fundo",
          "legal": "Transf. Legal", "outras": "Transf. outras"}


class Consulta:
    """Monta um SemanticQuery: cada tabela usada ganha um apelido; colunas agrupam, somas agregam."""

    def __init__(self):
        self.apelidos: dict[str, str] = {}
        self.select: list[dict] = []
        self.where: list[dict] = []

    def _ref(self, tabela: str, coluna: str) -> dict:
        a = self.apelidos.setdefault(tabela, f"t{len(self.apelidos)}")
        return {"Expression": {"SourceRef": {"Source": a}}, "Property": coluna}

    def coluna(self, tabela: str, coluna: str, nome: str) -> Consulta:
        self.select.append({"Column": self._ref(tabela, coluna), "Name": nome})
        return self

    def soma(self, tabela: str, coluna: str, nome: str) -> Consulta:
        self.select.append({"Aggregation": {"Expression": {"Column": self._ref(tabela, coluna)}, "Function": 0}, "Name": nome})
        return self

    def em(self, tabela: str, coluna: str, valores: list, negar: bool = False) -> Consulta:
        lit = [[{"Literal": {"Value": f"'{v}'" if isinstance(v, str) else f"{v}L"}}] for v in valores]
        cond = {"In": {"Expressions": [{"Column": self._ref(tabela, coluna)}], "Values": lit}}
        self.where.append({"Condition": {"Not": {"Expression": cond}} if negar else cond})
        return self

    def corpo(self, modelo_id: int, janela: int, reinicio) -> dict:
        frm = [{"Name": a, "Entity": t, "Type": 0} for t, a in self.apelidos.items()]
        q = {"Version": 2, "From": frm, "Select": self.select}
        if self.where:
            q["Where"] = self.where
        win: dict = {"Count": janela}
        if reinicio:
            win["RestartTokens"] = reinicio
        cmd = {"SemanticQueryDataShapeCommand": {"Query": q, "Binding": {
            "Primary": {"Groupings": [{"Projections": list(range(len(self.select)))}]},
            "DataReduction": {"DataVolume": 3, "Primary": {"Window": win}}, "Version": 1}}}
        return {"version": "1.0.0", "queries": [{"Query": {"Commands": [cmd]}}], "modelId": modelo_id}


def ler(k: str, host: str, modelo_id: int, consulta: Consulta, amostra: int | None = None, janela: int = 30000) -> list[dict]:
    """Todas as linhas, página a página (RestartTokens), com uma pausa curta entre os pedidos."""
    nomes = [s["Name"] for s in consulta.select]
    linhas: list[list] = []
    reinicio = None
    while True:
        d = powerbi._pedir(k, "/public/reports/querydata?synchronous=true",
                           consulta.corpo(modelo_id, min(janela, amostra or janela), reinicio), host=host)
        res = d["results"][0]["result"]
        dsr = res.get("data", {}).get("dsr", {})
        if "error" in res or "DS" not in dsr or "error" in dsr["DS"][0]:
            raise RuntimeError(f"o Power BI recusou a consulta: {json.dumps(res)[:500]}")
        ds = dsr["DS"][0]
        linhas += powerbi.ler_dsr(ds)
        reinicio = ds.get("RT")
        print(f"  … {len(linhas):,} linhas".replace(",", "."), flush=True)
        if not reinicio or (amostra and len(linhas) >= amostra):
            break
        time.sleep(1)
    return [dict(zip(nomes, l)) for l in linhas]


def so_digitos(s) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())


def main() -> None:
    p = argparse.ArgumentParser(prog="painel-tcu-emendas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--formas", default="pix", help=f"separadas por vírgula: {', '.join(FORMAS)}")
    p.add_argument("--amostra", type=int, help="para de ler cada tabela depois de N linhas")
    args = p.parse_args()
    formas = [FORMAS[f.strip()] for f in args.formas.split(",")]

    k, host = powerbi.chave_do_link(LINK), powerbi.host_do_link(LINK)
    m = powerbi._pedir(k, f"/public/reports/{k}/modelsAndExploration?preferReadOnlySession=true", host=host)["models"][0]
    modelo_id = m["id"]
    print(f"{host}: modelo {modelo_id}, dados de {m.get('LastRefreshTime')}")
    siafi = siafi_para_ibge()

    print("transferências de emenda")
    q = (Consulta().coluna(T, "codigoAutorEmenda", "emenda").coluna(T, "Forma de Execução", "forma")
         .coluna(T, "BAC", "conta").coluna(T, "codigoMunicipioFavorecidoFinal", "siafi")
         .coluna(T, "cpfCnpjFavorecidoFinal", "cnpj_favorecido").coluna("Calendário (Transferência)", "Ano", "ano")
         .soma(T, "valorFavorecidoFinal", "valor")
         .em(T, "Forma de Execução", formas).em(E, "Tipo de Emenda Expandido", ["Não é Emenda"], negar=True))
    transf = ler(k, host, modelo_id, q, args.amostra)
    for r in transf:
        r["ibge"] = siafi.get(so_digitos(r["siafi"]).zfill(4), "")
        if len(so_digitos(r["cnpj_favorecido"])) != 14:  # CPF de pessoa física não é guardado
            r["cnpj_favorecido"] = ""
        r["valor"] = float(r["valor"] or 0)

    # O extrato das contas que receberam essas emendas. Primeiro o total que entrou e saiu de cada conta
    # (todos os participantes, para o rateio), depois só os pagamentos a CNPJ, com o cadastro.
    filtro = lambda q: q.em(T, "Forma de Execução", formas).em(E, "Tipo de Emenda Expandido", ["Não é Emenda"], negar=True)
    print("contas: totais")
    q = filtro(Consulta().coluna(C, "BAC Titular", "conta").soma(C, "Valor da Receita", "receita").soma(C, "Valor da Despesa", "despesa"))
    totais = {r["conta"]: {"conta": r["conta"], "receita": float(r["receita"] or 0), "despesa": float(r["despesa"] or 0)}
              for r in ler(k, host, modelo_id, q, args.amostra)}
    print("contas: pagamentos a CNPJ")
    q = filtro(Consulta().coluna(C, "BAC Titular", "conta").coluna(C, "Ano do Pagamento", "ano")
               .coluna(C, "cpfCnpjParticipanteAnonimizado", "cnpj").coluna(P, "Nome do Participante", "nome")
               .coluna(P, "esferaParticipante", "esfera").coluna(P, "Natureza jurídica", "natureza")
               .coluna(P, "Atividade Econômica Principal do Participante", "atividade")
               .coluna(P, "Município Participante", "municipio_fornecedor").coluna(P, "UF Participante", "uf_fornecedor")
               .soma(C, "Valor da Despesa", "pago")
               .em(C, "Tipo Participante", ["CNPJ"]))
    pagos = [r for r in ler(k, host, modelo_id, q, args.amostra) if float(r["pago"] or 0) > 0 and len(so_digitos(r["cnpj"])) == 14]

    # Rateio: a parte de cada emenda no que entrou na conta.
    emendas_da_conta: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    lugar_da_conta: dict[str, str] = {}
    for r in transf:
        emendas_da_conta[r["conta"]][r["emenda"]] += r["valor"]
        lugar_da_conta.setdefault(r["conta"], r["ibge"])
    fornecedores = []
    for r in pagos:
        tot = totais.get(r["conta"], {})
        entrada = max(tot.get("receita", 0.0), sum(emendas_da_conta[r["conta"]].values()))
        for emenda, v in emendas_da_conta[r["conta"]].items():
            parte = v / entrada if entrada else 0
            fornecedores.append({"emenda": emenda, "conta": r["conta"], "ibge": lugar_da_conta[r["conta"]],
                                 "ano_pagamento": int(r["ano"] or 0), "cnpj": r["cnpj"],
                                 "nome": r["nome"], "esfera": r["esfera"], "natureza": r["natureza"], "atividade": r["atividade"],
                                 "municipio_fornecedor": r["municipio_fornecedor"], "uf_fornecedor": r["uf_fornecedor"],
                                 "pago_conta": round(float(r["pago"]), 2), "parte_emenda": round(parte, 4),
                                 "pago_emenda": round(float(r["pago"]) * parte, 2)})

    PASTA.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for nome, linhas in (("transferencias", transf), ("contas", list(totais.values())), ("fornecedores", fornecedores)):
        destino = PASTA / f"{nome}.parquet"
        temp = _json_temp(linhas, nome)
        con.execute("CREATE OR REPLACE TABLE x AS SELECT * FROM read_json_auto(?, format = 'newline_delimited')", [temp])
        con.execute(f"COPY x TO '{destino}' (FORMAT parquet)")
        Path(temp).unlink()
        print(f"saída: {destino.relative_to(c.RAIZ)} ({len(linhas):,} linhas)".replace(",", "."))
    con.close()


def _json_temp(linhas: list[dict], nome: str) -> str:
    arq = PASTA / f".{nome}.json"
    arq.write_text("\n".join(json.dumps(l, ensure_ascii=False) for l in linhas), encoding="utf-8")
    return str(arq)


if __name__ == "__main__":
    main()
