"""E se o imposto de renda continuasse subindo até o topo? Quatro cenários com os números de 2024 da Receita.

Parte da análise do topo (analise_imposto_topo.py). Cada cenário diz quanto imposto de renda a mais entraria em um
ano se, com a mesma renda de 2024, cada faixa pagasse uma parte maior dela.

1. `regra_2026`: o imposto mínimo da Lei 15.270/2025 (art. 16-A da Lei 9.250), sem o redutor do art. 16-B, como em
   `com_minimo`. Já é lei; vem aqui só para comparar.
2. `topo_no_pico`: as pessoas da faixa de cima (mais de 320 salários mínimos) pagam, de cada R$ 100, o mesmo que a
   faixa que mais paga (o pico, de 15 a 20 salários mínimos).
3. `todos_no_pico`: ninguém acima do pico paga menos que o pico.
4. `continua_subindo`: do começo da subida (3 salários mínimos) até o pico, o imposto de renda sobe uma quantia
   quase fixa cada vez que a renda dobra (uma reta no logaritmo da renda média de cada faixa, por mínimos
   quadrados). Acima do pico, o cenário segue essa reta até 27,5%, a alíquota mais alta da tabela mensal (Lei 11.482,
   art. 1º). `meio_ritmo` é a mesma conta com metade da subida.

Para comparar, o que o dinheiro a mais pagaria em 2025: o gasto com SUS, Bolsa Família e creche (volta.py), o gasto com
segurança pública (função 06 da DCA 2025 de União, estados e prefeituras; a parte que a União passa aos estados para a
segurança pode aparecer nos dois) e o imposto das famílias da base (quem_financia.py: famílias com até 6 salários
mínimos de renda na POF 2024-2025). E o que daria para construir: UBS de porte I (valor do Ministério da Saúde,
média das cinco regiões), creches do projeto padrão do FNDE (tipo 2, 188 crianças em dois turnos), quantas vezes as
obras federais paradas que o TCU lista (o que falta pagar nelas) e quantas vezes o que União, estados e prefeituras
gastaram em 2025 com saneamento (função 17 da DCA) e com estradas (subfunção 782, transporte rodoviário). A renda é
de 2024 e os gastos de 2025: as comparações são de ordem de grandeza.
"""

from __future__ import annotations

import math

ALIQUOTA_MAXIMA = 0.275  # Lei 11.482, art. 1º: a alíquota mais alta da tabela mensal
COMECO_DA_SUBIDA_SM = 3  # abaixo de 3 salários mínimos quase ninguém paga imposto de renda


def _bi(x: float) -> float:
    return round(x / 1e9, 1)


def ritmo(pontos: list[tuple[float, float]]) -> float:
    """Inclinação da reta (log2 da renda mensal, alíquota) por mínimos quadrados: quanto sobe a cada vez que dobra."""
    xs = [math.log2(r) for r, _ in pontos]
    ys = [a for _, a in pontos]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def calcular(faixas_cruas: list[dict], pico: dict, volta_res: dict, gastos: dict, ida: dict, familias: list[float],
             obras: dict) -> dict:
    """`faixas_cruas`: [{nome, de_sm, renda, ir, declarantes, ir_minimo}] em reais por ano, na ordem; `pico` como na
    análise; `volta_res` = volta.calcular; `gastos` = insumos gastos_2025; `ida` = quem_financia.calcular;
    `familias` = famílias por faixa da POF (as 3 primeiras são a base); `obras` = insumos obras."""
    mes = lambda f: f["renda"] / f["declarantes"] / 12  # noqa: E731
    p = pico["ir"]
    rp = pico["renda_mes"]
    subida = [(mes(f), f["ir"] / f["renda"]) for f in faixas_cruas if f["de_sm"] >= COMECO_DA_SUBIDA_SM and mes(f) <= rp]
    inclinacao = ritmo(subida)

    def cenario(alvo) -> dict:
        extra, pessoas, linhas = 0.0, 0, []
        for f in faixas_cruas:
            a = alvo(f)
            if a is None or a * f["renda"] <= f["ir"]:
                continue
            e = a * f["renda"] - f["ir"]
            extra += e
            pessoas += int(f["declarantes"])
            linhas.append({"nome": f["nome"], "hoje": round(f["ir"] / f["renda"], 4), "cenario": round(a, 4),
                           "extra_bi": _bi(e)})
        return {"extra_bi": _bi(extra), "pessoas": pessoas, "faixas": linhas, "_extra": extra}

    acima = lambda f: mes(f) > rp  # noqa: E731
    sobe = lambda k: lambda f: (min(ALIQUOTA_MAXIMA, p + k * inclinacao * math.log2(mes(f) / rp))  # noqa: E731
                                if acima(f) else None)
    cen = {
        "regra_2026": cenario(lambda f: f["ir_minimo"] / f["renda"] if f["ir_minimo"] is not None else None),
        "topo_no_pico": cenario(lambda f: p if f is faixas_cruas[-1] else None),
        "todos_no_pico": cenario(lambda f: p if acima(f) else None),
        "continua_subindo": cenario(sobe(1)),
        "meio_ritmo": cenario(sobe(0.5)),
    }

    itens = {i["id"]: i["bi"] * 1e9 for i in volta_res["itens"]}
    seguranca = sum(gastos["partes"]["seguranca_por_governo"].values()) * 1e9
    saneamento = sum(gastos["partes"]["saneamento_por_governo"].values()) * 1e9
    estradas = sum(gastos["partes"]["estradas_por_governo"].values()) * 1e9
    ubs, creche, paradas = obras["ubs_i"]["media"], obras["creche_tipo_2"], obras["obras_paradas"]["falta"]
    base = sum(familias[0:3])
    paga_mes = {c: ida["por_familia_mes"][c]["base"] for c in ("dono", "preco")}
    topo = faixas_cruas[-1]
    for c in cen.values():
        x = c.pop("_extra")
        c["perto_de"] = {  # o dinheiro a mais dividido pelo gasto de 2025 com cada coisa
            "sus": round(x / itens["sus"], 3), "bolsa_familia": round(x / itens["bolsa_familia"], 3),
            "creche": round(x / itens["infantil"], 3), "seguranca": round(x / seguranca, 3)}
        c["daria_para"] = {  # só construir (manter funcionando custa todo ano); vezes o gasto de 2025
            "ubs": int(x // ubs), "creches": int(x // creche["valor"]),
            "vagas_creche": int(x // creche["valor"]) * creche["criancas"],
            "obras_paradas": round(x / paradas, 1), "saneamento": round(x / saneamento, 2),
            "estradas": round(x / estradas, 2)}
        c["familias_da_base"] = {  # quanto daria para cada família da base, ou quantas ficariam sem imposto nenhum
            "menos_por_mes": round(x / base / 12),
            "sem_imposto": {k: round(x / (v * 12)) for k, v in paga_mes.items()}}
    t = cen["topo_no_pico"]
    t["por_pessoa_mes"] = round((t["extra_bi"] * 1e9) / topo["declarantes"] / 12, -3)
    t["familias_por_pessoa"] = {k: round(v / topo["declarantes"]) for k, v in t["familias_da_base"]["sem_imposto"].items()}
    return {
        "ritmo_por_dobra": round(inclinacao, 4),
        "subida": {"de_sm": COMECO_DA_SUBIDA_SM, "ate": pico["nome"], "faixas": len(subida)},
        "aliquota_maxima": ALIQUOTA_MAXIMA,
        "seguranca_bi": _bi(seguranca),
        "saneamento_bi": _bi(saneamento),
        "estradas_bi": _bi(estradas),
        "ubs_custo": ubs,
        "creche": creche,
        "obras_paradas": {k: obras["obras_paradas"][k] for k in ("obras", "falta", "data_base")},
        "familias_base": round(base),
        "cenarios": cen,
    }
