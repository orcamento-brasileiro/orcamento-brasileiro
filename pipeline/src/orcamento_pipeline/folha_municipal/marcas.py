"""A marca de cada órgão sem folha (e de cada portal com barreira), para o índice de transparência verificada.

    uv run folha-municipal marcas               # grava pipeline/referencia/folha-municipal/marcas.csv
    uv run folha-municipal revisitar-fora-do-ar  # abre de novo os sites que não responderam (1 tentativa por órgão)

Pedido de 20/12/2026 (docs/indice-transparencia-verificada.md). O órgão sem folha não fica em branco nem com nota zero:
recebe uma marca que diz o que aconteceu, sem afirmar o que não sabemos. "Não achamos" nunca vira "não existe".

    fora-do-ar        o portal não respondeu (ou só respondeu com erro do servidor) em 2 tentativas, em dias diferentes
    nao-achamos       não há link (nem do PNTP nem nosso) ou o robô não achou a página da folha do órgão
    sem-folha-mensal  achamos o portal, mas nele não há a remuneração por mês com cargo e valor
    sem-eleitos       achamos a folha, mas sem prefeito, vice nem vereadores
    barreira          o portal põe uma barreira antes da folha (CPF, login, captcha, anti-robô, token) e não passamos
    nao-avaliado      ainda não temos robô para o portal
    a-confirmar       interna: falha da coleta que pode ser nossa, ou fora do ar visto uma vez só; não vai ao site

`mostrar = nao` marca o que ainda não pode ir ao site: `a-confirmar` e `sem-folha-mensal` sem busca à mão. A busca à
mão entra em `buscas-a-mao.csv` (ibge, orgao, data, achou, link, nota): com `achou = nao`, a marca vai ao site com a
data da busca; com `achou = sim`, o órgão tem link novo e fica `nao-avaliado` até um robô ler.

A barreira sai, nesta ordem, da última tentativa (o que o robô declarou ou anotou), da BARREIRA do robô da empresa e
da regra do `pendentes` sobre o texto do erro. Órgão coletado com barreira também entra no arquivo, com `marca` vazia.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

from . import comum, pendentes, robos
from .comum import PASTA_REF, chave_orgao, gravar_csv, ler_csv, ler_estado, sem_acento

MARCAS = PASTA_REF / "marcas.csv"
BUSCAS = PASTA_REF / "buscas-a-mao.csv"
CAMPOS = ["uf", "municipio", "ibge", "orgao", "empresa", "situacao", "marca", "barreira", "mostrar", "frase", "datas",
          "motivo", "link", "atualizado_em"]
CAMPOS_BUSCAS = ["ibge", "orgao", "data", "achou", "link", "nota"]
ROBO_VISITA = "visita"   # as revisitas aos sites fora do ar vão para tentativas/visita.csv

FRASES = {
    "fora-do-ar": "O portal estava fora do ar ou com erro nas nossas tentativas ({datas}).",
    "nao-achamos": "Ainda não achamos a folha deste órgão.",
    "sem-folha-mensal": "No portal que achamos, não há a remuneração mês a mês com cargo e valor.",
    "sem-eleitos": "A folha publicada não traz o prefeito, o vice nem os vereadores.",
    "barreira": "O portal {barreira} antes de mostrar a folha.",
    "nao-avaliado": "Ainda não avaliamos este portal.",
    "a-confirmar": "",
}
FRASES_BARREIRA = {
    "cpf": "pede o CPF de quem consulta",
    "login": "pede cadastro ou senha",
    "captcha": "pede para provar que não é robô",
    "anti-robo": "bloqueia programas que leem a página",
    "token": "só responde com um código de acesso",
}

# O portal não respondeu, ou respondeu só com erro do servidor. Ficam fora as falhas do nosso lado (navegador fechado,
# proxy, Bright Data, robô a rever) e as barreiras, que têm marca própria.
_NAO_RESPONDEU = re.compile(
    r"NAO RESPONDE|FORA DO AR|NAO ESTA NO AR|TIMED OUT|TIMEOUT|ERR_TIMED_OUT|ERR_CONNECTION|NODENAME NOR SERVNAME"
    r"|NAME OR SERVICE NOT KNOWN|COULD NOT RESOLVE HOST|CONNECTION REFUSED|CONNECTION RESET|BAD GATEWAY"
    r"|GATEWAY TIMEOUT|SERVICE UNAVAILABLE|\b50[234]\b|ERRO INTERNO DO SERVIDOR|ERRO NO SERVIDOR|ERRO DO SERVIDOR"
    r"|PAGINA DE ERRO|ACCESS VIOLATION|ERRO NO TEMPO DE EXECUCAO|INDISPONIVE|MANUTENCAO|PLESK|BADSTATUSLINE"
    r"|REMOTE END CLOSED|CONNECTION ABORTED|O PORTAL RESPONDEU 5\d\d")
_NOSSO_LADO = re.compile(r"TARGETCLOSED|TARGET PAGE, CONTEXT OR BROWSER|BRIGHT DATA|PROXY|TUNNEL|CONNECT_OVER_CDP"
                         r"|ASYNCIO|REVER O ROBO|LENTO\); PAREI")
# o robô não achou a página da folha do órgão (o portal pode existir)
_NAO_ACHAMOS = re.compile(r"NAO ACHAD|NAO ACHEI|NAO ACHOU|NAO ENCONTR|NENHUM CODIGO|SEM CODIGO|CODIGO .*NAO ACHADO"
                          r"|NENHUM LINK|LINK SEM|LINK FORA|O LINK .*NAO (LEVA|E )|NAO LEVA A|NAO TEM LINK"
                          r"|ORGAO NAO ACHADO|NAO CONTRATOU")
_SEM_ROBO = re.compile(r"SEM ROBO|AINDA SEM ROBO|NAO LE\b|QUE O ROBO NAO LE")
_SEM_LINK = {"sem-link", "print", "sem-fonte"}   # empresas do mapa que querem dizer "o PNTP não deu link"


def nao_respondeu(erro: str) -> bool:
    t = sem_acento(erro or "").upper()
    return bool(_NAO_RESPONDEU.search(t)) and not _NOSSO_LADO.search(t)


def _data_br(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def ler_tentativas() -> dict[tuple[str, str, str], list[dict]]:
    """Todas as tentativas de todos os robôs, por órgão, da mais antiga para a mais nova."""
    por_orgao: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for f in sorted((comum.PASTA_DADOS / "tentativas").glob("*.csv")):
        for r in ler_csv(f):
            por_orgao[chave_orgao(r["uf"], r["municipio"], r["orgao"])].append(r)
    for lista in por_orgao.values():
        lista.sort(key=lambda r: r.get("momento") or "")
    return por_orgao


def dias_fora_do_ar(tentativas: list[dict]) -> list[str]:
    """Os dias (AAAA-MM-DD) em que o portal não respondeu, contados depois da última tentativa que respondeu."""
    dias: list[str] = []
    for t in tentativas:
        if t.get("situacao") == "erro" and nao_respondeu(t.get("erro", "")):
            dia = (t.get("momento") or "")[:10]
            if dia and dia not in dias:
                dias.append(dia)
        elif t.get("situacao") in ("coletado", "sem-eleitos", "sem-consulta", "respondeu"):
            dias = []   # respondeu: começa a contar de novo
    return dias


def barreiras_por_empresa() -> dict[str, object]:
    """{empresa do mapa: módulo do robô} (para ler a BARREIRA declarada)."""
    return {e: m for m in robos.carregar().values() for e in getattr(m, "EMPRESAS", ())}


def marcar(r: dict, tentativas: list[dict], busca: dict | None, modulo=None) -> dict:
    """A marca de um órgão (linha do estado ou dos pendentes)."""
    s, empresa, erro = r.get("situacao", ""), r.get("empresa") or "", r.get("erro") or ""
    ultima = tentativas[-1] if tentativas else {}
    tipos = {x.strip() for x in (ultima.get("bloqueio") or "").split(";") if x.strip()}
    if modulo is not None:
        tipos |= comum.barreira_declarada(modulo, r)
    tipos |= {pendentes.bloqueio(r)} - {""}
    barreira = comum.juntar_barreiras(tipos)
    datas, motivo, marca = "", "", ""
    dias = dias_fora_do_ar(tentativas)

    if s == "coletado":
        marca = ""
    elif s == "sem-eleitos":
        marca = "sem-eleitos"
    elif barreira and s in ("sem-consulta", "erro") and not (s == "erro" and nao_respondeu(erro)):
        marca = "barreira"
    elif s == "erro" or (s == "fonte-conhecida" and empresa == "fora-do-ar"):
        if len(dias) >= 2:
            marca, datas = "fora-do-ar", " e ".join(_data_br(d) for d in dias[-2:])
        elif ultima.get("situacao") == "respondeu" and s == "fonte-conhecida":
            marca, motivo = "nao-avaliado", f"o site respondeu em {_data_br(ultima['momento'][:10])}; falta o robô"
        else:
            marca = "a-confirmar"
            if ultima.get("situacao") == "respondeu":
                motivo = (f"o site respondeu em {_data_br(ultima['momento'][:10])}, mas a última coleta falhou: "
                          "repetir a coleta")
            elif s == "erro" and not nao_respondeu(erro):
                motivo = "a coleta falhou e a falha pode ser do robô: repetir e conferir"
            elif dias:
                motivo = f"não respondeu em {_data_br(dias[0])}; a marca pede 2 dias diferentes"
            elif s == "erro":
                motivo = "a coleta não teve resposta do portal; falta repetir em outro dia (revisitar-fora-do-ar)"
            else:
                motivo = "o site não respondeu na visita do mapa; falta repetir (revisitar-fora-do-ar)"
    elif s in ("sem-fonte", "nao-avaliado") or (s == "fonte-conhecida" and empresa in _SEM_LINK):
        marca = "nao-achamos"
    elif s == "fonte-conhecida":
        marca = "nao-avaliado"
    elif s == "sem-consulta":
        t = sem_acento(erro).upper()
        marca = "nao-avaliado" if _SEM_ROBO.search(t) else "nao-achamos" if _NAO_ACHAMOS.search(t) \
            else "sem-folha-mensal"
    else:
        marca, motivo = "a-confirmar", f"situação desconhecida: {s}"

    if busca and busca.get("achou", "").strip().lower() == "sim" and marca in ("nao-achamos", "sem-folha-mensal"):
        marca, motivo = "nao-avaliado", f"achado à mão em {busca.get('data')}: {busca.get('link')}"
    frase = FRASES[marca].format(datas=datas, barreira=" e ".join(
        FRASES_BARREIRA.get(x, x) for x in barreira.split("; ") if x)) if marca else ""
    mostrar = "nao" if marca == "a-confirmar" else "sim"   # coletado com barreira: a barreira vai ao site
    if marca == "sem-folha-mensal":
        if busca and busca.get("achou", "").strip().lower() == "nao":
            frase = frase[:-1] + f" (busca à mão em {busca.get('data')})."
        else:
            mostrar, motivo = "nao", "falta a busca à mão no site oficial (buscas-a-mao.csv)"
    return {**{k: r.get(k, "") for k in ("uf", "municipio", "ibge", "orgao", "empresa", "situacao", "link")},
            "marca": marca, "barreira": barreira, "mostrar": mostrar, "frase": frase, "datas": datas,
            "motivo": motivo or (erro[:200] if marca in ("a-confirmar", "sem-folha-mensal", "nao-achamos") else ""),
            "atualizado_em": date.today().isoformat()}


def montar() -> list[dict]:
    """Uma linha por órgão sem folha e por órgão coletado atrás de barreira."""
    tentativas = ler_tentativas()
    buscas = {(b["ibge"], b["orgao"]): b for b in ler_csv(BUSCAS)}
    modulos = barreiras_por_empresa()
    orgaos = {**{chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_estado()},
              **{chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in pendentes.montar()}}
    saida = []
    for k, r in orgaos.items():
        m = marcar(r, tentativas.get(k, []), buscas.get((str(r.get("ibge", "")), r["orgao"])),
                   modulos.get(r.get("empresa") or ""))
        if m["marca"] or m["barreira"]:
            saida.append(m)
    saida.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"]))
    return saida


def main() -> None:
    linhas = montar()
    gravar_csv(MARCAS, linhas, CAMPOS)
    if not BUSCAS.exists():
        gravar_csv(BUSCAS, [], CAMPOS_BUSCAS)
    print(f"{MARCAS.name}: {len(linhas)} órgãos")
    for (marca, mostrar), n in sorted(Counter((r["marca"] or "(coletado)", r["mostrar"]) for r in linhas).items()):
        print(f"  {marca:18s} mostrar={mostrar:3s} {n}")
    print("  barreiras: " + ", ".join(f"{b} {n}" for b, n in Counter(
        x for r in linhas for x in r["barreira"].split("; ") if x).most_common()))


def revisitar_fora_do_ar(paralelo: int = 4) -> None:
    """Abre de novo o link dos órgãos que estão fora do ar ou com erro de rede e grava a tentativa (robô "visita").

    Uma chamada por órgão, sem robô: só diz se o site respondeu. Rodada em dias diferentes, confirma a marca
    `fora-do-ar` (2 dias) ou tira o órgão dela."""
    alvos = [r for r in pendentes.montar()
             if (r["situacao"] == "fonte-conhecida" and r.get("empresa") == "fora-do-ar")
             or (r["situacao"] == "erro" and nao_respondeu(r.get("erro", "")))]
    alvos = [r for r in alvos if r.get("link")]
    print(f"revisitar: {len(alvos)} órgãos", flush=True)
    versao = comum.versao_do_codigo()

    def um(r):
        inicio = datetime.now(timezone.utc)
        http = comum.Http(pausa=0, tentativas=1, tempo=30)
        try:
            st, _ = http.chamar(r["link"], cabecalhos={"Accept": "text/html"})
            situacao, erro = ("respondeu", "") if st < 500 else ("erro", f"o portal respondeu {st}")
        except Exception as e:  # noqa: BLE001
            situacao, erro = "erro", f"{type(e).__name__}: {e}"[:300]
        return r, situacao, erro, inicio, (datetime.now(timezone.utc) - inicio).total_seconds()

    with ThreadPoolExecutor(paralelo) as ex:
        for r, situacao, erro, inicio, duracao in ex.map(um, alvos):
            comum.registrar_tentativa(ROBO_VISITA, {
                **{k: r.get(k, "") for k in ("uf", "municipio", "orgao", "ibge", "empresa", "link")},
                "momento": inicio.isoformat(timespec="seconds"), "duracao_s": round(duracao, 1),
                "robo": ROBO_VISITA, "versao": versao, "situacao": situacao, "erro": erro, "linhas": 0})
            print(f"  {r['uf']} {r['municipio']} ({r['orgao']}): {situacao} {erro[:80]}", flush=True)
