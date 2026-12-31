"""uv run despesa-municipal coletar <robô> | resumo <robô> | checar <robô> (ver __init__.py)."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import robos
from .comum import (CAMPOS_ESTADO, ORGAOS, SemConsulta, arquivo_dados, checar_cpf, ehemenda, estado_do_robo,
                    gravar_csv, hoje, juntar, ler_csv, FONTES)


def _cidades() -> dict[int, dict]:
    """{IBGE: {pop, ano, pago}} do arquivo das cidades (o pago é o da DCA, declarado ao Tesouro), para conferir o
    total e contar moradores. CIDADES_JSON aponta outro arquivo (num worktree, o do checkout principal)."""
    import json
    import os
    from pathlib import Path

    from ..cidades import RAIZ

    arq = Path(os.environ.get("CIDADES_JSON") or RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json")
    if not arq.exists():
        return {}
    return {int(c["ibge"]): {"pop": c.get("pop") or 0, "ano": c.get("ano"), "pago": (c.get("total") or [0, 0])[1]}
            for c in json.loads(arq.read_text(encoding="utf-8")).get("cidades", [])}


def coletar(nome: str, ufs: set[str] | None, ano: int, limite: int | None, municipios: set[str] | None,
            paralelo: int) -> None:
    robo = robos.carregar()[nome]
    arq_estado = estado_do_robo(nome)
    est = {(r["uf"], r["municipio"]): r for r in ler_csv(arq_estado)} if arq_estado.exists() else {}
    orgaos = [o for o in ler_csv(ORGAOS) if o["orgao"] == "prefeitura" and o["empresa"] in robo.EMPRESAS
              and o["link"] and (not ufs or o["uf"] in ufs) and (not municipios or o["municipio"] in municipios)]
    if limite:
        orgaos = orgaos[:limite]
    print(f"{nome} {ano}: {len(orgaos)} prefeituras", flush=True)

    def um(o):
        try:
            linhas, resumo = robo.coletar(o, ano)
            return o, linhas, resumo, None
        except SemConsulta as e:
            return o, [], {}, ("sem-consulta", str(e))
        except Exception as e:  # noqa: BLE001  (um portal quebrado não para os outros)
            return o, [], {}, ("erro", f"{type(e).__name__}: {e}"[:300])

    novas, refeitos = [], set()
    with ThreadPoolExecutor(paralelo) as ex:   # cada portal é de uma cidade: a pausa vale por portal
        for i, (o, linhas, resumo, falha) in enumerate(ex.map(um, orgaos), 1):
            pago = sum(x.pago for x in linhas)
            emenda = sum(x.pago for x in linhas if ehemenda(FONTES.index(x.origem)))
            situacao = falha[0] if falha else ("só emendas" if resumo.get("parcial") else
                                               "coletado" if linhas else "vazio")
            est[(o["uf"], o["municipio"])] = {
                "uf": o["uf"], "municipio": o["municipio"], "ibge": o["ibge"], "empresa": o["empresa"],
                "situacao": situacao, "consulta": resumo.get("consulta", ""), "ano": ano, "linhas": len(linhas),
                "pago": round(pago, 2), "pago_emenda": round(emenda, 2), "erro": falha[1] if falha else "",
                "atualizado_em": hoje(), "link": o["link"]}
            if not falha:
                novas += linhas
                refeitos.add(int(o["ibge"]))
            print(f"[{i}/{len(orgaos)}] {o['uf']} {o['municipio']}: {situacao} {len(linhas)} empenhos, pago R$ "
                  f"{pago / 1e6:.1f} mi, de emenda R$ {emenda / 1e6:.2f} mi {(falha or ('', ''))[1][:80]}", flush=True)
    total = juntar(nome, ano, novas, refeitos)
    gravar_csv(arq_estado, sorted(est.values(), key=lambda r: (r["uf"], r["municipio"])), CAMPOS_ESTADO)
    print(f"{arquivo_dados(nome, ano)}: {total} empenhos; {arq_estado} atualizado")
    print("  " + ", ".join(f"{s} {n}" for s, n in Counter(r["situacao"] for r in est.values()).most_common()))


def resumo(nome: str, ano: int) -> None:
    """Por cidade: o pago, quanto veio de emenda e os fornecedores que mais receberam dinheiro de emenda."""
    linhas = ler_csv(arquivo_dados(nome, ano))
    cidades = _cidades()
    por = defaultdict(lambda: {"pago": 0.0, "origem": Counter(), "emenda": Counter(), "n": 0})
    for r in linhas:
        c = por[(r["uf"], r["municipio"], int(r["ibge"] or 0))]
        p = float(r["pago"] or 0)
        c["pago"] += p
        c["n"] += 1
        c["origem"][r["origem"]] += p
        if ehemenda(FONTES.index(r["origem"])) and r["tipo_credor"] == "empresa":
            c["emenda"][(r["credor"], r["cnpj"])] += p
    moradores = 0
    for (uf, mun, ibge), c in sorted(por.items()):
        dca = cidades.get(ibge) or {}
        moradores += dca.get("pop") or 0
        em = sum(v for k, v in c["origem"].items() if ehemenda(FONTES.index(k)))
        if abs(em - c["pago"]) < 1:   # o módulo só deu as fontes de emenda (sgdespesas da Núcleo Gov)
            conferir = " (só as fontes de emenda)"
        elif dca.get("pago") and dca.get("ano") == ano:
            dif = c["pago"] / dca["pago"] * 100 - 100
            conferir = f"; DCA {dca['ano']}: R$ {dca['pago'] / 1e6:.1f} mi ({dif:+.0f}%)"
        else:
            conferir = ""
        print(f"{uf} {mun}: {c['n']} empenhos, pago R$ {c['pago'] / 1e6:.1f} mi{conferir}; de emenda R$ "
              f"{em / 1e6:.2f} mi" + (f" ({em / c['pago'] * 100:.1f}%)" if c["pago"] else ""))
        for (credor, cnpj), v in c["emenda"].most_common(3):
            print(f"    {credor[:50]} ({cnpj}): R$ {v / 1e3:.0f} mil")
    print(f"{len(por)} cidades" + (f", {moradores:,} moradores".replace(",", ".") if moradores else ""))


def main() -> None:
    nomes = sorted(robos.carregar())
    p = argparse.ArgumentParser(prog="despesa-municipal", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("coletar", help="baixa os empenhos do ano, com credor e fonte do recurso")
    c.add_argument("robo", choices=nomes)
    c.add_argument("--uf", nargs="*")
    c.add_argument("--ano", type=int, default=date.today().year - 1)
    c.add_argument("--limite", type=int, help="só as primeiras N prefeituras (teste)")
    c.add_argument("--municipios", nargs="*")
    c.add_argument("--paralelo", type=int, default=2)
    r = sub.add_parser("resumo", help="pago e pago com emenda por cidade")
    r.add_argument("robo", choices=nomes)
    r.add_argument("--ano", type=int, default=date.today().year - 1)
    k = sub.add_parser("checar", help="a checagem de 11 dígitos (CPF) no arquivo do robô")
    k.add_argument("robo", choices=nomes)
    k.add_argument("--ano", type=int, default=date.today().year - 1)
    a = p.parse_args()
    if a.cmd == "coletar":
        coletar(a.robo, set(a.uf) if a.uf else None, a.ano, a.limite, set(a.municipios) if a.municipios else None,
                a.paralelo)
    elif a.cmd == "resumo":
        resumo(a.robo, a.ano)
    else:
        linhas = ler_csv(arquivo_dados(a.robo, a.ano))
        checar_cpf(linhas)
        print(f"{len(linhas)} linhas, nenhum CPF")


if __name__ == "__main__":
    main()
