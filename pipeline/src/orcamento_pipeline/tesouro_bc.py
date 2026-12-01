"""Tesouro e Banco Central (página /tesouro-e-banco-central): o que um tem do outro e o que cada um deve.

    uv run tesouro-bc               # baixa tudo, monta site/public/data/federal/tesouro-bc.json e a cópia de referência
    uv run tesouro-bc --sem-baixar  # só copia pipeline/referencia/tesouro-bc.json (publicação)
    uv run tesouro-bc --saldos arquivo.json   # usa uma cópia local do balancete

Fontes (todas públicas, sem chave):

- Banco Central, saldos contábeis mensais (API Olinda "Saldos_BCB"): o balancete do banco no fim de cada mês,
  desde janeiro de 2020, conta por conta, em reais. Uma consulta traz tudo. Contas usadas:
    0x     ativos em moeda estrangeira (as reservas, o ouro e as cotas em organismos internacionais)
    15-8   títulos do Tesouro na carteira do banco: 1505-7 livres, 1570-3 entregues nas operações
           compromissadas, 1571-0 emprestados, 1572-7 dados em garantia
    6287-3 depósitos à ordem do governo federal: a conta única do Tesouro
    63-9   operações compromissadas (o que o banco toma emprestado dos bancos)
    61-5   depósitos dos bancos; 68-4 dinheiro em circulação
    70-1   reserva de resultados
    3x e 8x despesas e receitas: no balancete de dezembro, a soma é o resultado do ano
  No balancete, o que o banco tem e o que gastou vêm com sinal negativo; o que deve e o que recebeu, positivo.
  Nas datas de balanço (dezembro) cada conta vem duas vezes, e o campo "Origem" diz qual é qual: "a" é a posição
  antes de apurar o resultado (com as receitas e as despesas do ano) e "d", depois (as receitas e despesas
  zeradas e o resultado já distribuído). Nos outros meses só há "d". Os saldos saem de "d"; o resultado, de "a".
- Banco Central, séries do SGS:
    3546   reservas internacionais, em US$ milhões
    3696   dólar no fim do mês
    4151, 4152 e 4154  títulos do Tesouro emitidos, na carteira do Banco Central e em mercado, em R$ milhões
    13761  dívida bruta do governo geral, em R$ milhões
    29723  contratos de swap cambial do Banco Central: valor de referência, em US$ milhões (série diária)
- Banco Central, demonstrações financeiras de cada ano (PDF), copiadas à mão para
  pipeline/referencia/tesouro-bc-manual.json a cada fevereiro, quando sai o balanço: o resultado dividido entre
  as operações com dólar (reservas e swaps) e as outras (nota "Resultado no exercício"); quanto as reservas
  renderam e quanto custou mantê-las (nota "Custo da manutenção das reservas cambiais", com os percentuais só
  dos anos em que o texto dá o número do ano inteiro); e o juro pago sobre a conta única (nota "Custo da
  remuneração das disponibilidades do Tesouro Nacional"). O programa confere se esses números batem com o
  resultado que sai do balancete.

Calculados aqui: o que o banco tem e o que deve (as duas colunas somam o mesmo total), a divisão da carteira de
títulos e das reservas, a série de dezembro de cada ano, o resultado de cada ano e para onde ele foi (o que ficou
no patrimônio do banco, pela diferença entre "a" e "d", e o que foi para o Tesouro ou veio dele). O resultado é anual só desde
2021 (Lei Complementar nº 179/2021); antes era apurado por semestre, e o balancete de dezembro só tinha o
segundo. As regras (REGRAS) são de norma, não de série.

Valores em R$ bilhões, salvo as reservas (US$ bilhões) e o dólar (R$).
"""

from __future__ import annotations

import argparse
import json
import shutil
import urllib.error
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

from . import cidades as c
from .divida_federal import SGS, _get, sgs, ultimo_do_mes

URL_SALDOS = ("https://olinda.bcb.gov.br/olinda/servico/Saldos_BCB/versao/v1/odata/"
              "Saldos_Mensais_BCB(Data_base=@Data_base,Data_fim=@Data_fim)")
PAGINA_SALDOS = "https://dadosabertos.bcb.gov.br/dataset/saldos-contabeis-mensais-bcb"
SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "tesouro-bc.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "tesouro-bc.json"
MANUAL = c.RAIZ / "pipeline" / "referencia" / "tesouro-bc-manual.json"
SERIES = (3546, 3696, 4151, 4152, 4154, 13761)
SWAPS = 29723
PRIMEIRO_MES = "2020-01-01"      # começo dos saldos publicados
PRIMEIRO_RESULTADO = 2021        # o resultado passou a ser anual
FONTE = ("Banco Central, saldos contábeis mensais (balancete), séries 3546, 3696, 4151, 4152, 4154, 13761 e 29723 do SGS "
         "e demonstrações financeiras anuais")

CONTA_UNICA, COMPROMISSADAS, DEPOSITOS, CIRCULACAO, TITULOS, RESERVA_RESULTADO = "6287-3", "63-9", "61-5", "68-4", "15-8", "70-1"
# A carteira de títulos do Tesouro, por uso
CARTEIRA = {"livres": "1505-7", "compromissadas": "1570-3", "emprestimo": "1571-0", "garantia": "1572-7"}
# Os ativos em moeda estrangeira, por tipo (o que não está aqui vai para "outras")
RESERVAS = {"titulos": ("05-5",), "depositos": ("00-0", "01-7"), "ouro": ("07-9",), "organismos": ("08-6",)}
FOLGA = 0.5   # R$ bilhões: as somas do balancete fecham até o centavo; a folga é do arredondamento

REGRAS = {
    "constituicao": "Constituição, artigo 164",
    "constituicao_url": "https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm#art164",
    "lei": "Lei nº 13.820, de 2 de maio de 2019",
    "lei_url": "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/L13820.htm",
    "resultado_anual": "Lei Complementar nº 179, de 24 de fevereiro de 2021",
    "resultado_anual_url": "https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp179.htm",
    "lrf": "Lei Complementar nº 101, de 4 de maio de 2000 (Lei de Responsabilidade Fiscal), artigos 34 e 39",
    "lrf_url": "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp101.htm",
    # o juro que o Banco Central paga sobre a conta única
    "remuneracao": "Medida Provisória nº 2.179-36, de 24 de agosto de 2001, artigo 1º",
    "remuneracao_url": "https://www.planalto.gov.br/ccivil_03/mpv/2179-36.htm",
    # a regra de antes de 2019 para o ganho e a perda com o dólar
    "lei_anterior": "Lei nº 11.803, de 5 de novembro de 2008, artigo 6º",
    "lei_anterior_url": "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11803.htm",
    # Lei 13.820: o patrimônio do banco só cobre prejuízo até sobrar este tanto do que ele tem (art. 4º, § 2º); os
    # títulos livres não podem cair a este tanto da carteira, e o Tesouro repõe até o segundo número (art. 7º)
    "piso_patrimonio": 1.5, "piso_livres": 4, "repoe_livres": 5,
    # LRF, art. 34: dois anos depois da publicação da lei (maio de 2000)
    "sem_titulos_proprios_desde": 2002,
}


def baixar_saldos(de: str = PRIMEIRO_MES) -> list[dict]:
    """Todas as contas de todos os meses desde `de`:
    [{'Data': '2026-10-31', 'Conta': '63-9', 'Valor_Ajustado': …, 'Origem': 'd'}]."""
    consulta = urllib.parse.urlencode({"@Data_base": f"'{de}'", "@Data_fim": "'2099-12-31'", "$format": "json",
                                       "$select": "Data,Conta,Valor_Ajustado,Origem"}, safe="@$',", quote_via=urllib.parse.quote)
    linhas = json.loads(_get(f"{URL_SALDOS}?{consulta}", timeout=300))["value"]
    if not linhas:
        raise ValueError("os saldos contábeis do Banco Central vieram vazios")
    return linhas


def baixar_swaps() -> dict[str, float]:
    """Os contratos de swap cambial no último dia de cada mês, em US$ milhões. A série é diária: bastam o ano
    passado e este."""
    ano = date.today().year
    serie = ultimo_do_mes(json.loads(_get(SGS.format(serie=SWAPS, ano=ano - 1, fim=ano))))
    if not serie:
        raise ValueError(f"série {SWAPS} do SGS veio vazia")
    return serie


def por_mes(linhas: list[dict], origem: str = "d") -> dict[str, dict[str, float]]:
    """As linhas de uma origem ("d": depois de apurar o resultado; "a": antes) como {'2026-10': {'63-9': 1363.5, …}},
    em R$ bilhões."""
    saida: dict[str, dict[str, float]] = {}
    for l in linhas:
        if l.get("Origem", "d") == origem and isinstance(l.get("Valor_Ajustado"), (int, float)):
            contas = saida.setdefault(l["Data"][:7], {})
            contas[l["Conta"]] = contas.get(l["Conta"], 0.0) + l["Valor_Ajustado"] / 1e9
    return saida


def _grupo(contas: dict[str, float], digitos: str) -> float:
    """A soma das contas de dois dígitos (as do primeiro nível) que começam com um dos dígitos."""
    return sum(v for conta, v in contas.items() if len(conta.split("-")[0]) == 2 and conta[0] in digitos)


def resultado(contas: dict[str, float]) -> float:
    """Receitas menos despesas acumuladas no ano até o mês do balancete."""
    return _grupo(contas, "8") + _grupo(contas, "3")


def balanco(contas: dict[str, float]) -> dict:
    """O que o banco tem e o que deve. As duas colunas somam o mesmo total."""
    reservas, em_reais = -_grupo(contas, "0"), -_grupo(contas, "1")
    titulos = -contas.get(TITULOS, 0.0)
    devido = {"conta_unica": contas.get(CONTA_UNICA, 0.0), "compromissadas": contas.get(COMPROMISSADAS, 0.0),
              "depositos": contas.get(DEPOSITOS, 0.0), "circulacao": contas.get(CIRCULACAO, 0.0)}
    passivo = _grupo(contas, "56")
    return {
        "tem": {"titulos": round(titulos, 1), "reservas": round(reservas, 1), "outros": round(em_reais - titulos, 1)},
        "deve": {**{k: round(v, 1) for k, v in devido.items()}, "outros": round(passivo - sum(devido.values()), 1),
                 # o patrimônio do banco mais o resultado do ano em andamento
                 "patrimonio": round(_grupo(contas, "7") + resultado(contas), 1)},
        "total": round(reservas + em_reais, 1),
    }


def carteira(contas: dict[str, float]) -> dict[str, float]:
    """Os títulos do Tesouro na carteira do banco, por uso."""
    partes = {nome: -contas.get(conta, 0.0) for nome, conta in CARTEIRA.items()}
    total = -contas.get(TITULOS, 0.0)
    return {**{k: round(v, 1) for k, v in partes.items()}, "outros": round(total - sum(partes.values()), 1), "total": round(total, 1)}


def reservas_por_tipo(contas: dict[str, float]) -> dict[str, float]:
    """Os ativos em moeda estrangeira, em reais, por tipo."""
    partes = {nome: -sum(contas.get(x, 0.0) for x in lista) for nome, lista in RESERVAS.items()}
    total = -_grupo(contas, "0")
    return {**{k: round(v, 1) for k, v in partes.items()}, "outras": round(total - sum(partes.values()), 1), "total": round(total, 1)}


def _ultimo(serie: dict[str, float], mes: str) -> float:
    """O valor do mês, ou o do mês mais recente antes dele (as séries do SGS podem sair depois do balancete)."""
    anteriores = [m for m in serie if m <= mes]
    if not anteriores:
        raise ValueError(f"série sem valor até {mes}")
    return serie[max(anteriores)]


def destino(antes: dict[str, float], depois: dict[str, float]) -> list[float]:
    """[resultado do ano, o que ficou no banco (ou saiu dele), o que foi para o Tesouro (ou veio dele)].
    O que fica no banco é a variação do patrimônio entre as duas posições do balanço: lucro guardado na reserva
    de resultados (positivo) ou prejuízo coberto com ela e com o patrimônio (negativo)."""
    lucro = resultado(antes)
    no_banco = _grupo(depois, "7") - _grupo(antes, "7")
    return [round(lucro, 1), round(no_banco, 1), round(lucro - no_banco, 1)]


def montar(linhas: list[dict], series: dict[int, dict[str, float]], manual: dict | None = None) -> dict:
    """`manual`: os números anuais das demonstrações financeiras (tesouro-bc-manual.json), quando houver."""
    meses, antes = por_mes(linhas, "d"), por_mes(linhas, "a")
    mes = max(meses)
    atual = meses[mes]
    # anos fechados: dezembro com as duas posições do balanço
    anos = sorted(int(m[:4]) for m in meses if m.endswith("-12") and m in antes)
    dezembro = {a: meses[f"{a}-12"] for a in anos}
    usd = _ultimo(series[3546], mes) / 1000
    dolar = _ultimo(series[3696], mes)
    return {
        "fonte": FONTE,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "saldos": {"url": URL_SALDOS, "pagina": PAGINA_SALDOS},
        "mes": mes,
        "balanco": balanco(atual),
        "carteira": carteira(atual),
        "reservas": {"usd": round(usd, 1), "dolar": round(dolar, 4), "reais": round(usd * dolar, 1), "tipos": reservas_por_tipo(atual)},
        "titulos": {"emitidos": round(_ultimo(series[4151], mes) / 1000, 1), "banco_central": round(_ultimo(series[4152], mes) / 1000, 1),
                    "mercado": round(_ultimo(series[4154], mes) / 1000, 1)},
        "divida_bruta": round(_ultimo(series[13761], mes) / 1000, 1),
        # dezembro de cada ano
        "anos": anos,
        "serie": {
            "conta_unica": [round(dezembro[a].get(CONTA_UNICA, 0.0), 1) for a in anos],
            "compromissadas": [round(dezembro[a].get(COMPROMISSADAS, 0.0), 1) for a in anos],
            "titulos": [round(-dezembro[a].get(TITULOS, 0.0), 1) for a in anos],
            "reserva_resultado": [round(dezembro[a].get(RESERVA_RESULTADO, 0.0), 1) for a in anos],
        },
        # [ano, lucro (positivo) ou prejuízo (negativo), o que ficou no banco, o que foi para o Tesouro]
        "resultado": [[a, *destino(antes[f"{a}-12"], dezembro[a])] for a in anos if a >= PRIMEIRO_RESULTADO],
        # o ano em andamento, até o mês do balancete (sem auditoria)
        "resultado_parcial": round(resultado(atual), 1) if mes not in antes else None,
        # contratos de swap cambial: valor de referência em US$ bilhões (None se a série falhar)
        "swaps": round(_ultimo(series[SWAPS], mes) / 1000, 2) if series.get(SWAPS) else None,
        "anual": manual,
        "regras": REGRAS,
    }


def conferir(doc: dict) -> list[str]:
    """Os erros de soma do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    b = doc["balanco"]
    for lado in ("tem", "deve"):
        soma = sum(b[lado].values())
        if abs(soma - b["total"]) > FOLGA:
            erros.append(f"balanço: o que o banco {lado} soma {soma:.1f}, não {b['total']}")
    ca = doc["carteira"]
    if abs(sum(v for k, v in ca.items() if k != "total") - ca["total"]) > FOLGA:
        erros.append("carteira: as partes não somam o total")
    if abs(ca["total"] - b["tem"]["titulos"]) > FOLGA:
        erros.append("carteira: o total não é o dos títulos do balanço")
    tipos = doc["reservas"]["tipos"]
    if abs(sum(v for k, v in tipos.items() if k != "total") - tipos["total"]) > FOLGA:
        erros.append("reservas: os tipos não somam o total")
    t = doc["titulos"]
    if abs(t["banco_central"] + t["mercado"] - t["emitidos"]) > 1:
        erros.append(f"títulos: carteira do Banco Central mais mercado não dá os emitidos ({t['emitidos']})")
    # duas fontes do mesmo número: o balancete e a série do SGS
    if t["banco_central"] and abs(ca["total"] / t["banco_central"] - 1) > 0.03:
        erros.append(f"títulos na carteira: o balancete ({ca['total']}) e a série 4152 ({t['banco_central']}) não batem")
    if b["deve"]["compromissadas"] > doc["divida_bruta"]:
        erros.append("as compromissadas passam da dívida bruta")
    for ano, lucro, no_banco, tesouro in doc["resultado"]:
        if abs(no_banco + tesouro - lucro) > 0.2:
            erros.append(f"resultado de {ano}: o que ficou no banco mais o que foi para o Tesouro não dá {lucro}")
    erros += conferir_anual(doc)
    for nome, lista in doc["serie"].items():
        if len(lista) != len(doc["anos"]):
            erros.append(f"série {nome}: {len(lista)} valores para {len(doc['anos'])} anos")
    if any(v <= 0 for v in (b["tem"]["titulos"], b["tem"]["reservas"], b["deve"]["conta_unica"], b["deve"]["compromissadas"])):
        erros.append("balanço: alguma das contas principais veio zerada ou com o sinal trocado")
    return erros


def conferir_anual(doc: dict) -> list[str]:
    """Os números copiados das demonstrações financeiras batem entre si e com o resultado do balancete?"""
    m = doc.get("anual")
    if not m:
        return []
    erros: list[str] = []
    n = len(m["anos"])
    listas = {"resultado.cambial": m["resultado"]["cambial"], "resultado.outras": m["resultado"]["outras"],
              **{f"reservas.{k}": v for k, v in m["reservas"].items()}, "demonstracoes": m["demonstracoes"]}
    erros += [f"anual: {nome} tem {len(v)} valores para {n} anos" for nome, v in listas.items() if len(v) != n]
    if erros:
        return erros
    do_balancete = {ano: lucro for ano, lucro, _, _ in doc["resultado"]}
    r = m["reservas"]
    for i, ano in enumerate(m["anos"]):
        cambial, outras = m["resultado"]["cambial"][i], m["resultado"]["outras"][i]
        if ano in do_balancete and abs(cambial + outras - do_balancete[ano]) > 0.1:
            erros.append(f"anual {ano}: dólar ({cambial}) mais outras ({outras}) não dá o resultado do balancete ({do_balancete[ano]})")
        if abs(r["rentabilidade"][i] - r["captacao"][i] - r["resultado"][i]) > 0.01:
            erros.append(f"anual {ano}: o que as reservas renderam menos o custo não dá o resultado delas")
        if abs(r["resultado"][i] + r["derivativos"][i] - cambial) > 0.01:
            erros.append(f"anual {ano}: reservas mais swaps não dá o resultado com o dólar")
    return erros


def resumo(doc: dict) -> str:
    b, r = doc["balanco"], doc["resultado"]
    return (f"{doc['mes']}: conta única R$ {b['deve']['conta_unica']:.0f} bi, compromissadas R$ {b['deve']['compromissadas']:.0f} bi, "
            f"títulos na carteira R$ {b['tem']['titulos']:.0f} bi, reservas US$ {doc['reservas']['usd']:.0f} bi\n"
            f"  resultado: " + ", ".join(f"{a} {v:+.1f} (Tesouro {t:+.1f})" for a, v, _, t in r))


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    p.add_argument("--saldos", type=Path, help="cópia local dos saldos contábeis (o JSON da API)")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    try:
        linhas = json.loads(args.saldos.read_text(encoding="utf-8"))["value"] if args.saldos else baixar_saldos()
        series = {s: sgs(s) for s in SERIES}
        try:
            series[SWAPS] = baixar_swaps()
        except (urllib.error.URLError, OSError, ValueError, KeyError) as erro:
            print(f"  aviso: a série dos swaps falhou ({erro}); a página sai sem ela", flush=True)
        manual = json.loads(MANUAL.read_text(encoding="utf-8")) if MANUAL.exists() else None
        doc = montar(linhas, series, manual)
    except (urllib.error.URLError, OSError, ValueError, KeyError) as erro:
        if REFERENCIA.exists():
            print(f"  aviso: download falhou ({erro}); usando a cópia versionada", flush=True)
            copiar_referencia()
            return
        raise
    if erros := conferir(doc):
        raise SystemExit("tesouro-bc.json não fecha:\n  " + "\n  ".join(erros))
    print(resumo(doc), flush=True)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
