"""Quem recebeu as emendas de comissão da saúde que o Portal da Transparência mostra como pagas ao Banco do Brasil.

    uv run comissao-destino                # baixa a lista de apoio da CGU (~4 MB) e refaz a cópia de referência
    uv run comissao-destino --sem-baixar   # refaz com o que já foi baixado

Até 2024, o repasse do Fundo Nacional de Saúde (FNS) aparece no Portal pago ao Banco do Brasil, que é só o banco pagador.
fns.py reparte esse dinheiro entre as cidades por estimativa: o peso de cada fundo nas propostas daquele ano. Para as emendas
de comissão há coisa melhor: a lista de apoio da CGU (emendas_apoio.py) traz cada empenho com o fundo que recebeu.

A conta, por emenda e ano do pagamento:
1. O destino certo é o que a lista diz que foi pago a cada fundo, menos o que o Portal já mostra no nome dele. Só entram os
   empenhos do FNS (unidade 36901), mesmo quando a emenda aparece no Portal com a área "Múltiplo": três delas, de 2024, somam
   R$ 632 mi que ficavam em Brasília.
2. O que a lista não explica continua sendo estimativa. Vai para os fundos que o FNS diz que receberam e a lista não tem,
   pelo que falta a cada um.

O ano: a emenda paga pelo banco num ano só é daquele ano. A 202260000004, a única da saúde em 2022 e 2023, foi paga nos dois:
o empenho (ou a portaria) de dezembro foi pago no ano seguinte. As portarias de dezembro de 2022 somam R$ 44.140.782, exatamente
o que o Portal pagou em 2023.

Conferido em 31/12/2026 com os pagamentos que o FNS publica com data (recursos/consulta-detalhada/detalhe-pagamento).

O passado não muda: a cópia em pipeline/referencia/comissao-destinos.json.gz é o que emendas.py e explorador_emendas.py leem, e a
publicação automática não baixa nem a lista nem as planilhas do FNS. Só é preciso refazer se a CGU corrigir a lista ou os
pagamentos de 2022 a 2024 (o programa avisa). Precisa do zip das emendas (`uv run emendas`) e das planilhas (`uv run fns`).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from functools import cache

from . import cidades as c
from . import fns      # emendas.py e emendas_apoio.py entram dentro das funções: os dois usam este arquivo

REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "comissao-destinos.json.gz"
FONTE = ("Controladoria-Geral da União, Portal da Transparência: apoiamento de emendas parlamentares; no que falta, "
         "Ministério da Saúde, Fundo Nacional de Saúde: propostas de emenda parlamentar")
ANOS = range(2022, 2025)     # antes a lista não traz as emendas de comissão; de 2025 em diante, o Portal já mostra o fundo
FNS = "36901"                # a unidade orçamentária do Fundo Nacional de Saúde
FOLGA = 1.0                  # reais: arredondamento entre os arquivos

Lugar = tuple[str, str]      # (IBGE, "M" da prefeitura ou "E" do governo do estado)


# ---------------------------------------------------------------- a leitura, para emendas.py e explorador_emendas.py

class Destinos:
    """Os destinos de cada (emenda, ano) paga pelo banco: o certo, da lista, e o estimado, do que ela não explica."""

    def __init__(self, doc: dict):
        natureza = {v: k for k, v in fns.NATUREZA.items()}
        fundos = [(*f[:5], natureza[f[5]]) for f in doc["fundos"]]
        self.banco: dict[tuple[str, int], float] = {}
        self._partes: dict[tuple[str, int], list[fns.Parte]] = {}
        for chave, (banco, certos) in doc["pagos"].items():
            emenda, ano = chave.split("|")
            valores: dict[int, float] = defaultdict(float)
            for i, v in certos:
                valores[i] += v
            resto, sobra = banco - sum(valores.values()), doc["sobra"].get(ano, [])
            soma = sum(v for _, v in sobra)
            if resto > 0 and soma > 0:
                for i, v in sobra:
                    valores[i] += resto * v / soma
            total = sum(valores.values())
            self.banco[(emenda, int(ano))] = banco
            self._partes[(emenda, int(ano))] = [fns.Parte(*fundos[i], v / total) for i, v in sorted(valores.items(), key=lambda x: -x[1])]

    def partes(self, emenda: str, ano: int) -> list[fns.Parte] | None:
        """Os destinos de um pagamento desta emenda ao banco, ou None quando a lista não diz nada sobre ela."""
        return self._partes.get((emenda, ano))

    def conferir(self, lido: dict[tuple[str, int], float]) -> None:
        """Avisa se o Portal corrigiu o que foi pago ao banco: a cópia de referência ficou velha."""
        velhas = [f"{em} em {ano}" for (em, ano), v in self.banco.items() if abs(lido.get((em, ano), 0.0) - v) > FOLGA]
        if velhas:
            print(f"::warning::a CGU mudou o que foi pago ao Banco do Brasil ({', '.join(velhas)}): refazer com `uv run comissao-destino`")


@cache
def ler() -> Destinos:
    return Destinos(json.loads(gzip.decompress(REFERENCIA.read_bytes())))


# ---------------------------------------------------------------- a conta

@dataclass(frozen=True, slots=True)
class Empenho:
    """Um empenho do FNS na lista de apoio."""
    emenda: str
    cnpj: str
    data: dt.date | None
    pago: float


@dataclass(frozen=True, slots=True)
class Proposta:
    """Uma proposta paga nas planilhas do FNS. `ano` é o da proposta, o mesmo da emenda."""
    ano: int
    cnpj: str
    portaria: dt.date | None
    pago: float


def ano_pago(data: dt.date | None, anos: set[int]) -> int | None:
    """O ano em que o banco pagou, entre os anos possíveis: um só, ou pela data (o que é de dezembro foi pago no ano seguinte)."""
    if len(anos) == 1:
        return next(iter(anos))
    ano = data and data.year + (data.month == 12)
    return ano if ano in anos else None


def certos(empenhos: list[Empenho], banco: dict[tuple[str, int], float],
           direto: dict[tuple[str, str], dict[int, float]]) -> dict[tuple[str, int], dict[str, float]]:
    """(emenda, ano) → {CNPJ: valor}: o que a lista diz que cada fundo recebeu e o Portal não mostra no nome dele."""
    anos_de: dict[str, set[int]] = defaultdict(set)
    for emenda, ano in banco:
        anos_de[emenda].add(ano)
    lista: dict[tuple[str, str], dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for x in empenhos:
        ano = ano_pago(x.data, anos_de[x.emenda]) if x.emenda in anos_de else None
        if ano:
            lista[(x.emenda, x.cnpj)][ano] += x.pago
    saida: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for (emenda, cnpj), por_ano in lista.items():
        # O que já aparece no nome do fundo não passou pelo banco: sai do mesmo ano e, se não houver, do que tiver.
        for ano, v in direto.get((emenda, cnpj), {}).items():
            for a in sorted(por_ano, key=lambda a: a != ano):
                tira = min(v, por_ano[a])
                por_ano[a] -= tira
                v -= tira
        for ano, v in por_ano.items():
            if v > FOLGA:
                saida[(emenda, ano)][cnpj] = v
    for chave, destinos in saida.items():      # nunca mais do que passou pelo banco
        soma = sum(destinos.values())
        if soma > banco[chave] + FOLGA:
            print(f"aviso: {chave}: a lista soma R$ {soma:,.0f} e o banco pagou R$ {banco[chave]:,.0f}; valem as proporções")
            saida[chave] = {k: v * banco[chave] / soma for k, v in destinos.items()}
    return dict(saida)


def sobras(propostas: list[Proposta], empenhos: list[Empenho], banco: dict[tuple[str, int], float],
           lugar_de) -> dict[int, dict[str, float]]:
    """ano → {CNPJ: valor}: o que o FNS diz que pagou e a lista não tem. A comparação é por lugar, e não por CNPJ, porque o
    mesmo fundo às vezes tem um número em cada fonte. Só serve de peso para repartir o que a lista não explica."""
    anos_de: dict[int, set[int]] = defaultdict(set)      # ano da emenda → anos em que o banco pagou
    for emenda, ano in banco:
        anos_de[int(emenda[:4])].add(ano)
    saldo: dict[tuple[int, Lugar], float] = defaultdict(float)
    fundos: dict[tuple[int, Lugar], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for p in propostas:
        ano = ano_pago(p.portaria, anos_de[p.ano]) if p.ano in anos_de else None
        if ano:
            saldo[(ano, lugar_de(p.cnpj))] += p.pago
            fundos[(ano, lugar_de(p.cnpj))][p.cnpj] += p.pago
    for x in empenhos:
        ano = ano_pago(x.data, anos_de[int(x.emenda[:4])]) if int(x.emenda[:4]) in anos_de else None
        if ano:
            saldo[(ano, lugar_de(x.cnpj))] -= x.pago
    saida: dict[int, dict[str, float]] = defaultdict(dict)
    for (ano, lugar), v in saldo.items():
        if v > FOLGA:
            saida[ano][max(fundos[(ano, lugar)].items(), key=lambda x: x[1])[0]] = v
    return dict(saida)


# ---------------------------------------------------------------- ler as fontes

def data_br(s) -> dt.date | None:
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(s or "").strip())
    return dt.date(int(m[3]), int(m[2]), int(m[1])) if m else None


def ler_portal():
    """As emendas de comissão no arquivo dos pagamentos: ao banco, direto a cada CNPJ, e quem é cada CNPJ."""
    from . import emendas as e

    banco: dict[tuple[str, int], float] = defaultdict(float)
    direto: dict[tuple[str, str], dict[int, float]] = defaultdict(lambda: defaultdict(float))
    quem: dict[str, dict] = {}
    with zipfile.ZipFile(e.PASTA / "EmendasParlamentares.zip") as z:
        for r in e.linhas(z, "EmendasParlamentares_PorFavorecido.csv"):
            cnpj, ano = r["Código do Favorecido"].strip(), r["Ano/Mês"][:4]
            if len(cnpj) != 14 or not cnpj.isdigit() or not ano.isdigit():
                continue
            if "Fundo" in r["Natureza Jurídica"]:
                quem[cnpj] = r
            if "Comiss" not in r["Tipo de Emenda"]:
                continue
            emenda, v = r["Código da Emenda"].strip(), e.numero(r["Valor Recebido"])
            if cnpj != fns.BANCO_DO_BRASIL:
                direto[(emenda, cnpj)][int(ano)] += v
            elif int(ano) in ANOS:
                banco[(emenda, int(ano))] += v
    return dict(banco), direto, quem


def ler_lista():
    """Os empenhos do FNS pagos pelas emendas de comissão, uma vez cada, quem é cada CNPJ e a data da lista."""
    from . import emendas as e
    from . import emendas_apoio as ea

    linhas, carga = ea.linhas_da_lista()
    empenhos: dict[str, Empenho] = {}
    quem: dict[str, dict] = {}
    for r in linhas:
        emenda, cnpj = ea.numero_emenda(r["Código da Emenda"]), r["Código favorecido"].strip()
        pago = e.numero(r["Valor Pago"])
        if not emenda or r["Tipo de Emenda"].strip() != "RP8" or r["Código Unidade Orçamentária"].strip() != FNS or pago <= 0:
            continue
        empenhos[r["Empenho"]] = Empenho(emenda, cnpj, data_br(r["Data última movimentação Empenho"]), pago)
        quem[cnpj] = r
    return list(empenhos.values()), quem, carga


def ler_propostas():
    """As propostas de comissão pagas, das planilhas do FNS. É a mesma conta de fns.propostas(), com a data da portaria."""
    propostas, quem = [], {}
    for ano in ANOS:
        for uf in fns.UFS:
            caminho = fns.arquivo("COMISSAO", uf, ano)
            if not caminho.exists() or caminho.stat().st_size < fns.VAZIA:
                continue
            for r in fns._linhas_da_planilha(caminho):
                total, pago = fns.reais(r.get("valor_proposta")), fns.reais(r.get("valor_pago"))
                if pago <= 0:
                    continue
                v = (fns.reais(r.get("valor_ind_objeto")) or pago) * (pago / total if total > 0 else 1.0)
                cnpj = re.sub(r"\D", "", str(r.get("cnpj") or ""))
                propostas.append(Proposta(ano, cnpj, data_br(r.get("data_portaria")), v))
                quem[cnpj] = r | {"uf": uf}
    return propostas, quem


def fundo(cnpj: str, portal: dict, lista: dict, planilha: dict, ibge_de) -> list[str]:
    """[ibge, uf, município, nome, CNPJ, "M" ou "E"]. O Portal, que desde 2025 mostra cada fundo, diz se ele é da prefeitura ou do
    estado; o nome não basta: o "Fundo Especial de Saúde", de Campo Grande, é do governo de Mato Grosso do Sul."""
    from .emendas import grupo

    p, x, f = portal.get(cnpj), lista.get(cnpj), planilha.get(cnpj)
    lugares = [(r[m], r[u]) for r, m, u in ((x, "Município Favorecido", "UF Favorecido"), (p, "Município Favorecido", "UF Favorecido"),
                                           (f, "municipio", "uf")) if r]
    achados = [(i, uf.strip(), mun.strip()) for mun, uf in lugares if (i := ibge_de(mun.strip(), uf.strip()))]
    if not achados or len(cnpj) != 14:
        raise SystemExit(f"parei: fundo sem cidade reconhecida: {cnpj} {lugares}")
    ibge, uf, municipio = achados[0]
    nome = " ".join(str((p or x or {}).get("Favorecido") or (f or {}).get("entidade") or "").split())
    natureza = p["Natureza Jurídica"] if p else fns._natureza(nome)
    return [ibge, uf, municipio, nome, cnpj, "E" if grupo(natureza) == 3 else "M"]


def montar() -> dict:
    from .rfb import casador

    banco, direto, no_portal = ler_portal()
    empenhos, na_lista, carga = ler_lista()
    propostas, na_planilha = ler_propostas()
    if not propostas:
        raise SystemExit("faltam as planilhas do FNS (uv run fns)")
    # Só as emendas com empenho do FNS: a comissão também paga convênio e assistência social pelo banco.
    do_fns = {x.emenda for x in empenhos}
    banco = {k: v for k, v in sorted(banco.items()) if k[0] in do_fns and v > FOLGA}
    ibge_de = casador()
    ficha = cache(lambda cnpj: tuple(fundo(cnpj, no_portal, na_lista, na_planilha, ibge_de)))
    da_lista = certos(empenhos, banco, direto)
    da_sobra = sobras(propostas, empenhos, banco, lambda cnpj: (ficha(cnpj)[0], ficha(cnpj)[5]))
    fundos = sorted({ficha(k) for d in (*da_lista.values(), *da_sobra.values()) for k in d})
    indice = {f[4]: i for i, f in enumerate(fundos)}
    lista = lambda d: sorted([indice[k], round(v, 2)] for k, v in d.items())
    return {"fonte": FONTE, "lista": carga, "fundos": [list(f) for f in fundos],
            "pagos": {f"{em}|{ano}": [round(v, 2), lista(da_lista.get((em, ano), {}))] for (em, ano), v in banco.items()},
            "sobra": {str(ano): lista(d) for ano, d in sorted(da_sobra.items())}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="usa a lista de apoio que já está em data/raw")
    if not p.parse_args().sem_baixar:
        from . import emendas_apoio as ea
        ea.baixar(dt.date.today().year)
    doc = montar()
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    REFERENCIA.write_bytes(gzip.compress(texto, mtime=0))   # mtime fixo: o arquivo só muda quando o dado muda
    for ano in ANOS:
        do_ano = [x for k, x in doc["pagos"].items() if k.endswith(f"|{ano}")]
        total, certo = sum(x[0] for x in do_ano), sum(v for x in do_ano for _, v in x[1])
        if total:
            print(f"{ano}: R$ {total / 1e6:,.1f} mi pagos ao banco; R$ {certo / 1e6:,.1f} mi ({certo / total:.1%}) com o destino da lista, "
                  f"R$ {(total - certo) / 1e6:,.1f} mi estimados (sobra do FNS: R$ {sum(v for _, v in doc['sobra'].get(str(ano), [])) / 1e6:,.1f} mi)")
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} ({REFERENCIA.stat().st_size / 1e3:.0f} kB, {len(doc['fundos'])} fundos)")


if __name__ == "__main__":
    main()
