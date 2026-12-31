"""uv run folha-municipal mapa | coletar | estado | pendentes | publicar (ver __init__.py)."""

from __future__ import annotations

import argparse
import time
from collections import Counter
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

from . import comum, elotech_servidores, estados, indice_site, ipm_brightdata, ipm_cadastro, ipm_exportacao, ipm_folha_aberta, ipm_salario_base, mapa, marcas, notas, pendentes, publicar, quadro, robos
from .comum import (CAMPOS_ESTADO, ORGAOS, SemConsulta, chave_orgao, estado_do_robo, gravar_csv, juntar_politicos,
                    ler_csv, ler_estado)


def estado_base() -> dict:
    """A situação de cada órgão: a do robô que o coletou ou, sem robô, a que o mapa permite dizer."""
    est = {chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_estado()}
    for o in ler_csv(ORGAOS):
        k = chave_orgao(o["uf"], o["municipio"], o["orgao"])
        if k not in est:
            est[k] = {"uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"], "ibge": o["ibge"],
                      "empresa": o["empresa"], "link": o["link"],
                      "situacao": "fonte-conhecida" if o["link"] else "sem-fonte"}
    return est


def coletar(nome: str, ufs: set[str] | None, meses: int, paralelo: int, limite: int | None,
            municipios: set[str] | None = None, so_falhas: bool = False,
            pular_coletados: bool = False, manter_historico: bool = False,
            evitar_erros: bool = False, orgaos_filtro: set[str] | None = None) -> None:
    robo = robos.carregar()[nome]
    # 1º mês da janela pedida: com --manter-historico, os meses anteriores a ele ficam no politicos/<robô>.csv
    hoje = date.today()
    n = hoje.year * 12 + hoje.month - 1 - (meses - 1)
    desde = f"{n // 12}-{n % 12 + 1:02d}" if manter_historico else None
    arq = estado_do_robo(nome)
    est = {chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_csv(arq)}

    brightdata = nome == "ipm" and robo.usa_brightdata()
    tentativas = {(r["ibge"], r["orgao"]): r["situacao"] for r in
                  ler_csv(ipm_brightdata.arquivo_tentativas())} if brightdata else {}

    def vale(o):
        situacao = (est.get(chave_orgao(o["uf"], o["municipio"], o["orgao"])) or {}).get("situacao", "")
        situacao = tentativas.get((o["ibge"], o["orgao"]), situacao)
        falhou = situacao in ("erro", "parcial", "verificacao-humana")
        if so_falhas and not falhou:
            return False
        if pular_coletados and situacao == "coletado":
            return False
        if evitar_erros and falhou:
            return False
        return True

    orgaos = [o for o in ler_csv(ORGAOS) if o["empresa"] in robo.EMPRESAS and o["link"]
              and (not ufs or o["uf"] in ufs) and (not municipios or o["municipio"] in municipios)
              and (not orgaos_filtro or o["orgao"] in orgaos_filtro) and vale(o)]
    if limite:
        orgaos = orgaos[:limite]
    print(f"{nome}: {len(orgaos)} órgãos", flush=True)
    if brightdata:
        ipm_brightdata.coletar_lote(orgaos, meses, paralelo, robo.coletar)
        return
    novas, refeitos = [], set()
    versao = comum.versao_do_codigo()
    try:
        comum.limpar_evidencias()   # evidência de falha fica 90 dias
    except OSError as x:
        print(f"  (evidências antigas não apagadas: {x})", flush=True)

    def despejar():
        nonlocal novas, refeitos
        if refeitos:
            juntar_politicos(nome, novas, refeitos, desde)
            novas, refeitos = [], set()

    def um(o):
        inicio, t0 = datetime.now(timezone.utc), time.monotonic()
        comum.limpar_barreiras()
        comum.limpar_colunas()
        try:
            linhas, resumo = robo.coletar(o, meses)
            falha = None
        except SemConsulta as e:
            linhas, resumo, falha = [], {}, ("sem-consulta", comum.texto_do_erro(e, None, tipo=False))
        except Exception as e:  # noqa: BLE001  (um portal quebrado não para os outros)
            linhas, resumo, falha = [], {}, ("erro", comum.texto_do_erro(e))
        resumo = {**resumo, "colunas": comum.colunas_vistas(), "barreira": comum.juntar_barreiras(
            comum.barreira_declarada(robo, o), comum.barreiras_vistas(), {resumo.get("barreira") or ""} - {""})}
        duracao = time.monotonic() - t0
        try:  # a evidência nunca derruba a coleta
            com_valor = any(x.bruto or x.liquido for x in linhas)
            if falha or resumo["barreira"] or not com_valor:
                resumo["evidencia"] = comum.guardar_evidencia(nome, o, inicio.date().isoformat())
            else:
                resumo["evidencia"] = comum.hash_das_linhas(linhas)
        except OSError as x:
            resumo["evidencia"] = f"não guardada: {x}"[:200]
        return o, linhas, resumo, falha, inicio, duracao

    with ThreadPoolExecutor(paralelo) as ex:
        for i, (o, linhas, resumo, falha, inicio, duracao) in enumerate(ex.map(um, orgaos), 1):
            k = chave_orgao(o["uf"], o["municipio"], o["orgao"])
            e = {"uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"], "ibge": o["ibge"],
                 "empresa": o["empresa"], "link": o["link"], "atualizado_em": date.today().isoformat(),
                 "consulta": resumo.get("consulta", ""), "ultimo_mes": resumo.get("ultimo_mes", ""),
                 "meses_publicados": resumo.get("meses_publicados", ""), "cargos": resumo.get("cargos", ""),
                 "linhas": len(linhas), "erro": falha[1] if falha else ""}
            # "com valor": bruto ou líquido (há portais que só mostram um dos dois)
            com_valor = any(x.bruto or x.liquido for x in linhas)
            e["situacao"] = falha[0] if falha else ("coletado" if com_valor else "sem-eleitos")
            est[k] = e
            try:  # o registro da tentativa nunca derruba a coleta
                comum.registrar_tentativa(nome, e | comum.resumo_das_linhas(linhas) | {
                    "momento": inicio.isoformat(timespec="seconds"), "duracao_s": round(duracao, 1), "robo": nome,
                    "versao": versao, "meses_pedidos": meses, "colunas": resumo["colunas"],
                    "evidencia": resumo.get("evidencia", ""),
                    # a barreira que o robô declara ou passou (cpf, login, captcha...) ou a que o erro descreve
                    "bloqueio": resumo["barreira"] or pendentes.bloqueio(e)})
            except OSError as x:
                print(f"  (tentativa não registrada: {x})", flush=True)
            if not falha:
                novas += linhas
                refeitos.add(k)
            print(f"[{i}/{len(orgaos)}] {o['uf']} {o['municipio']} ({o['orgao']}): {e['situacao']}"
                  f" {len(linhas)} linhas {e['erro'][:80]}", flush=True)
            if i % 10 == 0:  # grava de tempos em tempos: uma coleta longa interrompida não perde tudo
                despejar()
                gravar_csv(arq, sorted(est.values(), key=lambda r: (r["uf"], r["municipio"], r["orgao"])),
                           CAMPOS_ESTADO)
    total = juntar_politicos(nome, novas, refeitos, desde)
    gravar_csv(arq, sorted(est.values(), key=lambda r: (r["uf"], r["municipio"], r["orgao"])), CAMPOS_ESTADO)
    print(f"politicos/{nome}.csv: {total} linhas; estado/{nome}.csv atualizado")
    situacao = Counter(r["situacao"] for r in est.values())
    print("  " + ", ".join(f"{s} {n}" for s, n in situacao.most_common()))


def estado(ufs: set[str] | None) -> None:
    est = [r for r in estado_base().values() if not ufs or r["uf"] in ufs]
    print(f"{len(est)} órgãos")
    for s, n in Counter(r["situacao"] for r in est).most_common():
        print(f"  {s:16s} {n}")
    col = [r for r in est if r["situacao"] == "coletado"]
    print(f"cidades com prefeitura coletada: {len({r['ibge'] for r in col if r['orgao'] == 'prefeitura'})}; "
          f"com Câmara coletada: {len({r['ibge'] for r in col if r['orgao'] == 'camara'})}")
    por_empresa = Counter(r["empresa"] for r in est if r["situacao"] == "fonte-conhecida")
    print("sem robô ainda (órgãos com link):", ", ".join(f"{e} {n}" for e, n in por_empresa.most_common(15)))


def main() -> None:
    nomes = sorted(robos.carregar())
    p = argparse.ArgumentParser(prog="folha-municipal", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mapa", help="PNTP → empresa de cada órgão")
    m.add_argument("--uf", nargs="*")
    m.add_argument("--ano", type=int, default=mapa.ANO_PNTP)
    m.add_argument("--visitar", action="store_true", help="abre os sites próprios para achar a empresa")
    c = sub.add_parser("coletar", help="baixa prefeito, vice e vereadores")
    c.add_argument("--robo", "--empresa", dest="robo", required=True, choices=nomes)
    c.add_argument("--uf", nargs="*")
    c.add_argument("--municipio", nargs="*", help="só estes municípios (nome como no orgaos.csv)")
    c.add_argument("--meses", type=int, default=12)
    c.add_argument("--paralelo", type=int, default=4)
    c.add_argument("--limite", type=int)
    c.add_argument("--so-falhas", action="store_true",
                   help="só os órgãos que estão como 'erro' no estado atual")
    c.add_argument("--pular-coletados", action="store_true",
                   help="não repetir órgãos já 'coletado'")
    c.add_argument("--manter-historico", action="store_true",
                   help="guarda os meses mais antigos que a janela de --meses (a coleta mensal)")
    c.add_argument("--evitar-erros", action="store_true",
                   help="pula órgãos que estão como 'erro' (deixa para o --so-falhas depois)")
    c.add_argument("--orgao", nargs="*", choices=["prefeitura", "camara"])
    es = sub.add_parser("elotech-servidores", help="folha mensal dos demais servidores de um município Elotech")
    es.add_argument("--ibge", required=True)
    es.add_argument("--desde", required=True, metavar="AAAA-MM")
    es.add_argument("--ate", required=True, metavar="AAAA-MM")
    ab = sub.add_parser("ipm-folha-aberta", help="exportação mensal IPM de eleitos e demais servidores")
    ab.add_argument("--uf", nargs="+", choices=ipm_salario_base.UFS, default=ipm_salario_base.UFS)
    ab.add_argument("--meses", type=int, default=12)
    ab.add_argument("--paralelo", type=int, default=4)
    ab.add_argument("--so-falhas", action="store_true", help="repete erros, itens sem exportação e órgãos com nova fonte")
    im = sub.add_parser("ipm-importar-folha", help="incorpora um CSV mensal exportado do portal IPM")
    im.add_argument("--arquivo", required=True)
    im.add_argument("--ibge", required=True)
    im.add_argument("--orgao", required=True, choices=["camara", "prefeitura"])
    im.add_argument("--competencia", required=True, metavar="AAAA-MM")
    im.add_argument("--fonte", required=True, help="URL pública do relatório exportado")
    sub.add_parser("ipm-juntar-eleitos", help="reúne a folha mensal dos eleitos no recorte de PR, RS e MG")
    ib = sub.add_parser("ipm-salario-base", help="salário-base vigente de servidores e eleitos na API de pessoal da IPM")
    ib.add_argument("--uf", nargs="+", choices=ipm_salario_base.UFS_CADASTRO, default=ipm_salario_base.UFS)
    ib.add_argument("--municipio", nargs="*", help="só estes municípios (nome como no orgaos.csv)")
    ib.add_argument("--paralelo", type=int, default=6)
    sub.add_parser("ipm-cadastro", help="leva o salário-base do cadastro da IPM aos órgãos sem folha coletada")
    e = sub.add_parser("estado", help="situação dos órgãos")
    e.add_argument("--uf", nargs="*")
    sub.add_parser("pendentes", help="lista dos órgãos sem dado, com o motivo (pendentes.csv)")
    sub.add_parser("marcas", help="marca de cada órgão sem folha e de cada portal com barreira (marcas.csv)")
    nt = sub.add_parser("notas", help="notas por componente do índice de transparência verificada (notas.csv)")
    nt.add_argument("--politicos", default=str(comum.POLITICOS), help="a folha juntada (politicos.csv)")
    sub.add_parser("indice-site", help="os dados da página /transparencia-verificada (notas e avisos por órgão)")
    sub.add_parser("notas-estados", help="notas do Governo e da Assembleia de cada estado (portais-estados.csv)")
    rv = sub.add_parser("revisitar-fora-do-ar", help="abre de novo os sites que não responderam e grava a tentativa")
    rv.add_argument("--paralelo", type=int, default=4)
    qd = sub.add_parser("quadro", help="quantos servidores em cada vínculo, a soma da folha e mais (só contagens)")
    qd.add_argument("--robo", required=True, choices=quadro.ROBOS)
    qd.add_argument("--uf", nargs="*")
    qd.add_argument("--municipio", nargs="*", help="só estes municípios (nome como no orgaos.csv)")
    qd.add_argument("--orgao", nargs="*", choices=["prefeitura", "camara"])
    qd.add_argument("--limite", type=int)
    qd.add_argument("--sortear", action="store_true", help="embaralha os órgãos antes do --limite (amostra)")
    qd.add_argument("--paralelo", type=int, help="órgãos ao mesmo tempo (3; na Núcleo Gov, 1)")
    qd.add_argument("--refazer", action="store_true", help="só os órgãos que ainda não estão 'contado' no quadro")
    qd.add_argument("--sem-guardar", action="store_true",
                    help="só conta; não grava a folha com nome em data/folha-municipal/servidores-mensal")
    ps = sub.add_parser("publicar-servidores", help="confere CPF na folha guardada pelo quadro e, com --enviar, "
                        "envia ao bucket público")
    ps.add_argument("--enviar", action="store_true", help="sem isto, só confere")
    pb = sub.add_parser("publicar", help="envia ao bucket público numa pasta nova e grava espelho.json")
    pb.add_argument("--sem-enviar", action="store_true", help="só monta os arquivos e o espelho.json, sem enviar")
    a = p.parse_args()
    ufs = {u.upper() for u in a.uf} if getattr(a, "uf", None) else None
    if a.cmd == "mapa":
        mapa.main(a.ano, ufs, a.visitar)
    elif a.cmd == "coletar":
        with comum.trava_gravacao(comum.PASTA_DADOS, ".ipm.lock") if a.robo == "ipm" else nullcontext():
            coletar(a.robo, ufs, a.meses, a.paralelo, a.limite, set(a.municipio) if a.municipio else None,
                    a.so_falhas, a.pular_coletados, a.manter_historico, a.evitar_erros,
                    set(a.orgao) if a.orgao else None)
    elif a.cmd == "elotech-servidores":
        print(elotech_servidores.coletar(a.ibge, a.desde, a.ate))
    elif a.cmd == "ipm-folha-aberta":
        print(ipm_folha_aberta.coletar(ufs, a.meses, a.paralelo, a.so_falhas))
    elif a.cmd == "ipm-importar-folha":
        with comum.trava_gravacao(comum.PASTA_DADOS, ".ipm.lock"):
            n, outros = ipm_exportacao.importar(a.arquivo, a.ibge, a.orgao, a.competencia, a.fonte)
        print(f"{n} registros mensais de eleitos e {outros} de outros servidores incorporados")
    elif a.cmd == "ipm-juntar-eleitos":
        with comum.trava_gravacao(comum.PASTA_DADOS, ".ipm.lock"):
            print(ipm_exportacao.juntar_eleitos())
    elif a.cmd == "ipm-salario-base":
        for caminho in ipm_salario_base.coletar(ufs, a.paralelo, set(a.municipio) if a.municipio else None):
            print(caminho)
    elif a.cmd == "ipm-cadastro":
        print(ipm_cadastro.main())
    elif a.cmd == "estado":
        estado(ufs)
    elif a.cmd == "pendentes":
        pendentes.main()
    elif a.cmd == "marcas":
        marcas.main()
    elif a.cmd == "notas":
        notas.main(["--politicos", a.politicos])
    elif a.cmd == "indice-site":
        indice_site.main()
    elif a.cmd == "notas-estados":
        estados.main()
    elif a.cmd == "quadro":
        quadro.main(a.robo, ufs, set(a.municipio) if a.municipio else None, set(a.orgao) if a.orgao else None,
                    a.limite, a.sortear, a.paralelo, a.refazer, not a.sem_guardar)
    elif a.cmd == "publicar-servidores":
        quadro.publicar_servidores(a.enviar)
    elif a.cmd == "revisitar-fora-do-ar":
        marcas.revisitar_fora_do_ar(a.paralelo)
    else:
        pendentes.main()
        publicar.main(enviar=not a.sem_enviar)


if __name__ == "__main__":
    main()
