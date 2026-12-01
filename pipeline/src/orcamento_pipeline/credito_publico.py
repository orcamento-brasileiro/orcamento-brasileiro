"""Crédito público (página /credito-publico): quanto do crédito do país tem regra do governo, quem empresta e quanto custa.

    uv run credito-publico               # baixa tudo, monta site/public/data/federal/credito-publico.json e a cópia de referência
    uv run credito-publico --sem-baixar  # só copia pipeline/referencia/credito-publico.json (publicação)

Fontes (todas públicas, sem chave):

- Banco Central, séries do SGS (mensais, desde 2007 as de saldo e desde 2011 as de juro e de atraso):
    saldo da carteira de crédito, R$ milhões
      20539 total, 20542 com recursos livres, 20593 com recursos direcionados
      20606 direcionado a pessoas físicas: 20609 rural, 20612 imobiliário, 20616 com recursos do BNDES
      20594 direcionado a pessoas jurídicas: 20597 rural, 20600 imobiliário, 20604 com recursos do BNDES
    saldo por dono do banco, R$ milhões
      2007 instituições sob controle público, 2043 sob controle privado, 12106 privado nacional
    taxa média de juros das concessões do mês, % ao ano
      20714 total, 20717 livres, 20756 direcionados, 20774 imobiliário de pessoas, 20771 rural de pessoas,
      20760 rural de empresas, 20767 BNDES de empresas
    inadimplência (operações com pelo menos uma parcela atrasada há mais de 90 dias), % da carteira
      21082 total, 21085 livres, 21132 direcionados
    432 meta da taxa Selic
- Banco Central, IF.data (API Olinda, balanços trimestrais): a carteira de crédito do conglomerado da Caixa, do
  Banco do Brasil e do BNDES, no relatório "Resumo". Sai com meses de atraso; vale o trimestre mais recente.
- Banco Central, Relatório de Economia Bancária 2023, anexo C (digitado em MERCADOS): em cada mercado onde
  predomina o crédito direcionado, a parte dos bancos públicos. É a última edição com essa tabela.
- Ministério do Planejamento, Orçamento de Subsídios da União (o mesmo anexo que bndes.py lê): o custo estimado
  de cada benefício financeiro (pago pelo orçamento) e creditício (o fundo empresta por menos do que o Tesouro
  paga para se financiar). A conta de sete fundos mudou de método em 2025: só o último ano entra aqui.

Calculados aqui: o destino do crédito direcionado (imobiliário, rural, BNDES e o resto), a parte direcionada, a
dos bancos públicos e a do crédito com recursos do BNDES em cada dezembro, e a lista dos subsídios de crédito: as linhas do orçamento de
subsídios com nome simples, juntando as duas linhas do mesmo programa (PROGRAMAS) e separando o que não é
crédito (NAO_E_CREDITO).

Valores em R$ bilhões; juros em % ao ano; atraso e partes em % (de cada R$ 100).
"""

from __future__ import annotations

import argparse
import json
import shutil
import urllib.error
import urllib.parse
from datetime import date, datetime, timezone

from . import cidades as c
from .divida_federal import SGS, _get, sgs, ultimo_do_mes

SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "credito-publico.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "credito-publico.json"
PRIMEIRO_ANO = 2007
FONTE = ("Banco Central, séries do SGS de saldo, juros e inadimplência do crédito, IF.data e Relatório de Economia "
         "Bancária 2023; Ministério do Planejamento, Orçamento de Subsídios da União")
PAGINA_SGS = "https://www3.bcb.gov.br/sgspub/"
PAGINA_SUBSIDIOS = "https://www.gov.br/planejamento/pt-br/assuntos/avaliacao-de-politicas-publicas/orcamento-de-subsidios-da-uniao"

SALDO = {"total": 20539, "livre": 20542, "direcionado": 20593, "pessoas": 20606, "empresas": 20594,
         "rural_pf": 20609, "imobiliario_pf": 20612, "bndes_pf": 20616,
         "rural_pj": 20597, "imobiliario_pj": 20600, "bndes_pj": 20604}
BANCOS = {"publico": 2007, "privado": 2043, "privado_nacional": 12106}
JUROS = {"total": 20714, "livre": 20717, "direcionado": 20756, "imobiliario": 20774, "rural_pessoas": 20771,
         "rural_empresas": 20760, "bndes_empresas": 20767}
ATRASO = {"total": 21082, "livre": 21085, "direcionado": 21132}
SELIC = 432
# IF.data: o relatório "Resumo" (1) dos conglomerados prudenciais (tipo 1) numa data-base trimestral.
IFDATA = ("https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/IfDataValores(AnoMes=@AnoMes,"
          "TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)?@AnoMes={anomes}&@TipoInstituicao=1&@Relatorio='1'"
          "&$format=json&$filter={filtro}")
PAGINA_IFDATA = "https://www3.bcb.gov.br/ifdata/"
# Os três maiores bancos públicos: o código do conglomerado no IF.data e o nome. Os bancos do Nordeste e da
# Amazônia ficam de fora: o que eles emprestam dos fundos constitucionais não está no balanço do banco.
BANCOS_PUBLICOS = [("C0080738", "Caixa"), ("C0080329", "Banco do Brasil"), ("C0081847", "BNDES")]
COLUNA_CARTEIRA = "Carteira de Crédito"   # até 12/2024 a coluna era "Carteira de Crédito Classificada"

# Relatório de Economia Bancária 2023, anexo C, tabelas A, B e C (estoque de crédito em dezembro de 2023), em %:
# [mercado, de bancos públicos, com recursos direcionados, a maior instituição, a parte dela].
MERCADOS = {
    "ano": 2023,
    "fonte": "Banco Central, Relatório de Economia Bancária 2023, anexo C",
    "pagina": "https://www.bcb.gov.br/content/publicacoes/relatorioeconomiabancaria/reb2023p.pdf",
    "linhas": [["Casa própria e construção", 73.8, 99.2, "Caixa", 67.4],
               ["Agricultura", 63.5, 83.2, "Banco do Brasil", 48.7],
               ["Infraestrutura e desenvolvimento", 95.6, 97.7, "BNDES", 61.3]],
}
FOLGA = 1.0   # R$ bilhões: as séries vêm em R$ milhões inteiros e as somas fecham; a folga é do arredondamento

# Linhas do Orçamento de Subsídios: (começo do nome oficial, chave do programa, nome simples). As duas linhas do
# mesmo programa (a financeira e a creditícia) têm a mesma chave e somam. O que não está aqui fica com o nome oficial.
PROGRAMAS = [
    ("Fundos Constitucionais de Financiamento", "fundos-regionais", "Fundos do Norte, do Nordeste e do Centro-Oeste"),
    ("Fundo de Amparo ao Trabalhador", "fat", "FAT, o fundo do trabalhador, no BNDES"),
    ("Fundo de Compensação das Variações Salariais", "fcvs", "FCVS, dívida antiga da casa própria"),
    ("PRONAF", "pronaf", "Pronaf, agricultura familiar"),
    ("Minha Casa Minha Vida", "mcmv", "Minha Casa Minha Vida"),
    ("FNDCT", "fndct", "Inovação (FNDCT)"),
    ("Operações de Investimento Rural", "investimento-rural", "Investimento rural e agroindústria"),
    ("Custeio Agropecuário", "custeio", "Custeio da safra"),
    ("Fundo da Marinha Mercante", "fmm", "Marinha mercante"),
    ("Fundo de Financiamento ao Estudante", "fies", "Fies, o financiamento estudantil"),
    ("Programa Emergencial para o Rio Grande do Sul", "rs", "Crédito de emergência para o Rio Grande do Sul"),
    ("Fundo de Garantia à Exportação", "fge", "Garantia às exportações"),
    ("Empréstimos da União ao BNDES", "tesouro-bndes", "Empréstimos do Tesouro ao BNDES"),
    ("PROEX", "proex", "Financiamento às exportações (Proex)"),
    ("FDNE", "fdne", "Fundo de Desenvolvimento do Nordeste"),
    ("FDA", "fda", "Fundo de Desenvolvimento da Amazônia"),
    ("FDCO", "fdco", "Fundo de Desenvolvimento do Centro-Oeste"),
]
# Linhas dos benefícios financeiros que não são crédito: desconto em conta, seguro e compra de produção.
NAO_E_CREDITO = [
    ("Subvenção a Consumidores de Energia Elétrica", "Desconto na conta de luz de famílias de baixa renda"),
    ("Subvenção Econômica ao Prêmio do Seguro Rural", "Seguro rural"),
    ("Garantia e Sustentação de Preços", "Garantia de preço para o produtor rural"),
    ("AGF e Estoques", "Compra de estoques de alimentos"),
    ("Subvenção ao Preço do Óleo Diesel", "Diesel de barcos de pesca"),
    ("Subvenção à Comercialização de Óleo Diesel", "Diesel rodoviário"),
    ("Subv. aos Produtores de Borracha", "Borracha natural"),
]


def serie(codigo: int) -> dict[str, float]:
    """Uma série mensal do SGS desde PRIMEIRO_ANO, como {'2026-10': valor}."""
    saida = ultimo_do_mes(json.loads(_get(SGS.format(serie=codigo, ano=PRIMEIRO_ANO, fim=2099))))
    if not saida:
        raise ValueError(f"a série {codigo} do SGS veio vazia")
    return saida


def baixar() -> dict[int, dict[str, float]]:
    codigos = [*SALDO.values(), *BANCOS.values(), *JUROS.values(), *ATRASO.values()]
    return {**{cod: serie(cod) for cod in codigos}, SELIC: sgs(SELIC, diaria=True)}


def _bi(series: dict[int, dict[str, float]], codigo: int, mes: str) -> float:
    return series[codigo][mes] / 1000


def saldo_do_mes(series: dict[int, dict[str, float]], mes: str) -> dict:
    """O crédito do mês: total, livre, direcionado, por tomador e por destino (R$ bilhões)."""
    v = {nome: _bi(series, cod, mes) for nome, cod in SALDO.items()}
    destino = {"imobiliario": v["imobiliario_pf"] + v["imobiliario_pj"], "rural": v["rural_pf"] + v["rural_pj"],
               "bndes": v["bndes_pf"] + v["bndes_pj"]}
    destino["outros"] = v["direcionado"] - sum(destino.values())
    return {**{k: round(v[k], 1) for k in ("total", "livre", "direcionado", "pessoas", "empresas")},
            "destino": {k: round(x, 1) for k, x in destino.items()}}


def _parte(series: dict[int, dict[str, float]], codigo: int | tuple[int, ...], mes: str) -> float | None:
    """A série (ou a soma de várias) como % do crédito total do mês."""
    codigos = codigo if isinstance(codigo, tuple) else (codigo,)
    partes, total = [series[cod].get(mes) for cod in codigos], series[SALDO["total"]].get(mes)
    return round(100 * sum(partes) / total, 1) if None not in partes and total else None


def carteiras(linhas: list[dict], anomes: str) -> dict | None:
    """A carteira de crédito dos bancos de BANCOS_PUBLICOS numa data-base do IF.data (R$ bilhões), do maior para
    o menor. None se faltar algum deles: a data-base ainda não foi publicada."""
    saldo = {l.get("CodInst"): l.get("Saldo") for l in linhas if l.get("NomeColuna") == COLUNA_CARTEIRA}
    if any(not saldo.get(cod) for cod, _ in BANCOS_PUBLICOS):
        return None
    bancos = sorted(([nome, round(saldo[cod] / 1e9, 1)] for cod, nome in BANCOS_PUBLICOS), key=lambda b: -b[1])
    return {"mes": f"{anomes[:4]}-{anomes[4:]}", "pagina": PAGINA_IFDATA, "bancos": bancos}


def trimestres(hoje: date, quantos: int = 6) -> list[str]:
    """As últimas datas-base trimestrais já fechadas, da mais nova para a mais velha: '202609', '202606', …"""
    ano, tri = hoje.year, (hoje.month - 1) // 3
    saida = []
    for _ in range(quantos):
        if tri == 0:
            ano, tri = ano - 1, 4
        saida.append(f"{ano}{3 * tri:02d}")
        tri -= 1
    return saida


def baixar_carteiras(hoje: date | None = None) -> dict | None:
    """A carteira dos três bancos na data-base mais recente que o IF.data já publicou."""
    filtro = urllib.parse.quote(" or ".join(f"CodInst eq '{cod}'" for cod, _ in BANCOS_PUBLICOS))
    for anomes in trimestres(hoje or date.today()):
        achou = carteiras(json.loads(_get(IFDATA.format(anomes=anomes, filtro=filtro)))["value"], anomes)
        if achou:
            return achou
    return None


def _programa(nome: str) -> tuple[str, str]:
    """A chave e o nome simples de uma linha do orçamento de subsídios."""
    for comeco, chave, simples in PROGRAMAS:
        if nome.startswith(comeco):
            return chave, simples
    return nome, nome


def subsidios(osu: dict) -> dict:
    """O último ano do Orçamento de Subsídios: os dois tipos, os programas de crédito e o que não é crédito."""
    ano = osu["anos"][-1]
    programas: dict[str, dict] = {}
    fora: dict[str, float] = {}
    for tipo in ("financeiros", "crediticios"):
        for nome, *valores in osu[tipo]:
            valor = valores[-1] / 1e9
            nao = next((simples for comeco, simples in NAO_E_CREDITO if str(nome).startswith(comeco)), None) if tipo == "financeiros" else None
            if nao:
                fora[nao] = fora.get(nao, 0.0) + valor
                continue
            chave, simples = _programa(str(nome))
            p = programas.setdefault(chave, {"nome": simples, "financeiro": 0.0, "crediticio": 0.0})
            p["financeiro" if tipo == "financeiros" else "crediticio"] += valor
    lista = [[p["nome"], round(p["financeiro"], 2), round(p["crediticio"], 2)] for p in programas.values()]
    lista = sorted((p for p in lista if abs(p[1] + p[2]) >= 0.005), key=lambda p: -(p[1] + p[2]))
    return {
        "edicao": osu["edicao"], "ano": ano, "pagina": PAGINA_SUBSIDIOS,
        "financeiros": round(osu["tipos"]["financeiros"][-1] / 1e9, 1), "crediticios": round(osu["tipos"]["crediticios"][-1] / 1e9, 1),
        # [nome, pago pelo orçamento, fora do orçamento], do maior para o menor
        "programas": lista,
        # linhas dos benefícios financeiros que não são crédito: [nome, valor]
        "nao_credito": sorted(([nome, round(v, 2)] for nome, v in fora.items() if abs(v) >= 0.005), key=lambda f: -f[1]),
    }


def montar(series: dict[int, dict[str, float]], osu: dict | None = None, bancos_publicos: dict | None = None) -> dict:
    """`osu`: o Orçamento de Subsídios como bndes.subsidios_osu() devolve, quando houver. `bancos_publicos`: a
    carteira dos três maiores, como baixar_carteiras() devolve."""
    bndes = (SALDO["bndes_pf"], SALDO["bndes_pj"])
    obrigatorias = [*SALDO.values(), *BANCOS.values(), *JUROS.values(), *ATRASO.values()]
    mes = min(max(series[cod]) for cod in obrigatorias)
    anos = sorted(int(m[:4]) for m in series[SALDO["total"]] if m.endswith("-12") and m <= mes and m in series[SALDO["direcionado"]])
    dez = [f"{a}-12" for a in anos]
    selic = [m for m in series[SELIC] if m <= mes]
    publico, privado = _bi(series, BANCOS["publico"], mes), _bi(series, BANCOS["privado"], mes)
    nacional = _bi(series, BANCOS["privado_nacional"], mes)
    return {
        "fonte": FONTE,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pagina": PAGINA_SGS,
        "mes": mes,
        "saldo": saldo_do_mes(series, mes),
        "bancos": {"publico": round(publico, 1), "privado": round(privado, 1), "privado_nacional": round(nacional, 1),
                   "estrangeiro": round(privado - nacional, 1)},
        "juros": {**{nome: series[cod][mes] for nome, cod in JUROS.items()}, "selic": series[SELIC][max(selic)] if selic else None},
        "atraso": {nome: series[cod][mes] for nome, cod in ATRASO.items()},
        # dezembro de cada ano; None onde a série ainda não existia
        "anos": anos,
        "serie": {
            "direcionado": [_parte(series, SALDO["direcionado"], m) for m in dez],
            "publico": [_parte(series, BANCOS["publico"], m) for m in dez],
            "bndes": [_parte(series, bndes, m) for m in dez],
            "juro_direcionado": [series[JUROS["direcionado"]].get(m) for m in dez],
            "juro_livre": [series[JUROS["livre"]].get(m) for m in dez],
            "atraso_direcionado": [series[ATRASO["direcionado"]].get(m) for m in dez],
            "atraso_livre": [series[ATRASO["livre"]].get(m) for m in dez],
        },
        # o mês do balanço, na mesma medida das séries
        "agora": {"direcionado": _parte(series, SALDO["direcionado"], mes), "publico": _parte(series, BANCOS["publico"], mes),
                  "bndes": _parte(series, bndes, mes)},
        # a carteira de crédito dos três maiores bancos públicos, no último balanço trimestral
        "carteiras": bancos_publicos,
        # quem empresta em cada mercado de crédito com regra (tabela anual do Banco Central, digitada)
        "mercados": MERCADOS,
        "subsidios": subsidios(osu) if osu else None,
    }


def conferir(doc: dict) -> list[str]:
    """Os erros de soma do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    s, b = doc["saldo"], doc["bancos"]
    if abs(s["livre"] + s["direcionado"] - s["total"]) > FOLGA:
        erros.append(f"saldo: livre mais direcionado não dá o total ({s['total']})")
    if abs(s["pessoas"] + s["empresas"] - s["direcionado"]) > FOLGA:
        erros.append(f"saldo: pessoas mais empresas não dá o direcionado ({s['direcionado']})")
    if abs(sum(s["destino"].values()) - s["direcionado"]) > FOLGA:
        erros.append("saldo: os destinos não somam o direcionado")
    if s["destino"]["outros"] < 0:
        erros.append("saldo: imobiliário, rural e BNDES passam do direcionado")
    if abs(b["publico"] + b["privado"] - s["total"]) > 0.005 * s["total"]:
        erros.append(f"bancos: público mais privado ({b['publico'] + b['privado']:.1f}) não dá o crédito total ({s['total']})")
    for nome, lista in doc["serie"].items():
        if len(lista) != len(doc["anos"]):
            erros.append(f"série {nome}: {len(lista)} valores para {len(doc['anos'])} anos")
        if any(v is not None and not 0 <= v <= 100 for v in lista) and nome in ("direcionado", "publico", "bndes"):
            erros.append(f"série {nome}: valor fora de 0 a 100")
    if not 0 < doc["juros"]["direcionado"] < doc["juros"]["livre"]:
        erros.append("juros: o direcionado não está abaixo do livre")
    if cart := doc.get("carteiras"):
        if len(cart["bancos"]) != len(BANCOS_PUBLICOS) or any(not 0 < v < b["publico"] for _, v in cart["bancos"]):
            erros.append("carteiras: falta banco ou a carteira de um deles passa do crédito de todos os bancos públicos")
    for nome, publico, direcionado, _, maior in doc["mercados"]["linhas"]:
        if not (0 <= maior <= 100 and 0 <= publico <= 100 and 0 <= direcionado <= 100):
            erros.append(f"mercados: parte fora de 0 a 100 em {nome}")
    if sub := doc.get("subsidios"):
        soma = sum(f + cr for _, f, cr in sub["programas"]) + sum(v for _, v in sub["nao_credito"])
        if abs(soma - sub["financeiros"] - sub["crediticios"]) > 0.3:
            erros.append(f"subsídios: os programas somam {soma:.1f}, não {sub['financeiros'] + sub['crediticios']:.1f}")
    return erros


def resumo(doc: dict) -> str:
    s, a = doc["saldo"], doc["agora"]
    sub = doc.get("subsidios")
    return (f"{doc['mes']}: crédito de R$ {s['total']:.0f} bi; com regra R$ {s['direcionado']:.0f} bi ({a['direcionado']}%); "
            f"bancos públicos R$ {doc['bancos']['publico']:.0f} bi ({a['publico']}%)\n"
            f"  juro: com regra {doc['juros']['direcionado']}%, livre {doc['juros']['livre']}%; atraso: {doc['atraso']['direcionado']}% e {doc['atraso']['livre']}%\n"
            + (f"  subsídios de {sub['ano']}: R$ {sub['financeiros']} bi no orçamento e R$ {sub['crediticios']} bi fora; maior: {sub['programas'][0][0]}"
               if sub else "  sem o orçamento de subsídios")
            + ("\n  carteiras em " + doc["carteiras"]["mes"] + ": " + ", ".join(f"{n} R$ {v:.0f} bi" for n, v in doc["carteiras"]["bancos"])
               if doc.get("carteiras") else "\n  sem as carteiras dos bancos públicos"))


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def _carteiras() -> dict | None:
    """A carteira dos bancos públicos no IF.data. Se falhar, a página fica com a da cópia versionada."""
    try:
        return baixar_carteiras()
    except Exception as erro:   # API fora do ar ou com outro formato: nada disso derruba as séries
        print(f"  aviso: o IF.data falhou ({erro})", flush=True)
        return None


def _osu() -> dict | None:
    """O Orçamento de Subsídios, pelo leitor de bndes.py. Se falhar, a página fica com o da cópia versionada."""
    try:
        from .bndes import subsidios_osu
        return subsidios_osu()
    except Exception as erro:   # página fora do ar, planilha com outro formato: nada disso derruba as séries
        print(f"  aviso: o orçamento de subsídios falhou ({erro})", flush=True)
        return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    try:
        doc = montar(baixar(), _osu(), _carteiras())
    except (urllib.error.URLError, OSError, ValueError, KeyError) as erro:
        if REFERENCIA.exists():
            print(f"  aviso: download falhou ({erro}); usando a cópia versionada", flush=True)
            copiar_referencia()
            return
        raise
    guardado = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else {}
    for chave, nome in (("subsidios", "subsídios"), ("carteiras", "carteiras dos bancos")):
        if doc[chave] is None and guardado.get(chave):
            doc[chave] = guardado[chave]
            print(f"  aviso: {nome} mantidos da cópia versionada", flush=True)
    if erros := conferir(doc):
        raise SystemExit("credito-publico.json não fecha:\n  " + "\n  ".join(erros))
    print(resumo(doc), flush=True)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
