"""Os dados do mapa das emendas dos deputados estaduais (/emendas/mapa, botão "Deputados estaduais").

    uv run emendas-estaduais               # lê os portais e grava o detalhe em data/emendas-estaduais/linhas/
    uv run emendas-mapa-estadual           # gera a pasta do mapa em data/publico/emendas-mapa-estadual/<versão>/
    uv run emendas-mapa-estadual --sem-baixar   # só copia o resumo da referência para o site (a publicação diária)

A pasta tem o mesmo formato da do mapa do Congresso (emendas_mapa.py), porque a tela é a mesma, com o que muda nos estados:
- municipios.json   por cidade, R$ mil em cada ano (s) e só as emendas Pix (st.Pix); e, por estado (uf), o total do ano com o
                    que não diz a cidade, quantos deputados, a fonte, e se o valor é o pago ou só o indicado;
- autores.json      foto, partido, estado e página de cada deputado; "col" marca blocos, bancadas e emendas em grupo;
- por-autor.json    onde cada um pagou, por ano;
- rostos-mun.json   quem mais mandou para cada cidade;
- mun/<ibge>.json   as emendas de cada cidade, com quem recebeu e para quê, onde o estado publica;
- linhas/<UF>.json  o detalhe inteiro do estado. A próxima carga parte dele: PE, AL, MA e CE só mostram o ano corrente, e
                    um estado que falhou na leitura fica como estava no ar.

O valor segue a mesma regra das páginas (emendas_estaduais.anos_sem_pago): o pago, onde o estado publica, ou o indicado. A
soma de cada estado em cada ano tem de bater com a cópia de referência, senão nada é gravado: o mapa e as páginas não podem
dizer números diferentes.

As fotos são as de urna, do TSE (fotos_tse.py), de quem se elegeu em 2022. Suplente que assumiu depois fica sem foto.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from . import cidades as c
from . import emendas_estaduais as ee
from . import fotos_tse
from .emendas_mapa import DF, MINI, NOMES_SITE, nomes_das_cidades, titulo
from .fontes import CONTEXTO_TLS, USER_AGENT
from .nomes_ibge import nomes_ibge

SAIDA = c.RAIZ / "data" / "publico" / "emendas-mapa-estadual"
SAIDA_RESUMO = c.RAIZ / "site" / "public" / "data" / "emendas-mapa-estadual" / "resumo.json"
REFERENCIA_RESUMO = c.RAIZ / "pipeline" / "referencia" / "emendas-mapa-estadual-resumo.json"
URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-mapa-estadual"
PRONTAS = fotos_tse.CACHE / "prontas"     # as da versão no ar, já cortadas
FORMATO = 1      # aumente quando mudar o que vai nos arquivos sem mudar os dados
FOTO = 240       # o lado da foto grande, em pixels
SEM_AUTOR, EM_GRUPO = "Sem Informação", "Emenda em grupo"
FOLGA = 0.001    # a diferença aceita entre a soma das linhas e a cópia de referência
# As fontes escrevem o mesmo partido de vários jeitos.
PARTIDOS = {"UB": "União", "UNIAO": "União", "UNIAO BRASIL": "União", "SD": "Solidariedade", "PODE": "Podemos", "PC DO B": "PCdoB",
            "PCDOB": "PCdoB", **{p.upper(): p for p in ("Republicanos", "Solidariedade", "Cidadania", "Avante", "Novo", "Patriota", "Podemos",
                                                         "Rede", "Agir", "Mobiliza", "Pros")}, "MISSAO": "Missão"}


# ---------------------------------------------------------------- as linhas

def _no_ar(caminho: str) -> dict | None:
    """Um arquivo da versão que está no ar (None enquanto não há nenhuma)."""
    if not REFERENCIA_RESUMO.exists():
        return None
    base = json.loads(REFERENCIA_RESUMO.read_text(encoding="utf-8"))["base"]
    with urllib.request.urlopen(urllib.request.Request(f"{base}/{caminho}", headers={"User-Agent": USER_AGENT}), timeout=120, context=CONTEXTO_TLS) as r:
        return json.load(r)


def juntar_linhas(novas: list[list] | None, velhas: list[list] | None) -> list[list]:
    """As lidas agora, mais os anos que a fonte não traz mais."""
    anos = {l[0] for l in novas or []}
    return [*(l for l in velhas or [] if l[0] not in anos), *(novas or [])]


def limpar(linhas: list[list]) -> list[list]:
    """As linhas com a regra de hoje para nome e texto: as guardadas de uma carga para a outra podem ser de uma regra antiga."""
    q, p = ee.CAMPOS_DA_LINHA.index("quem"), ee.CAMPOS_DA_LINHA.index("que")
    return [[*l[:q], ee.sem_dono(l[q] or "", cnpj=True), ee.finalidade(l[p]), *l[p + 1:]] for l in linhas]


def linhas_do_estado(uf: str, anos: set[int]) -> list[list]:
    arq = ee.LINHAS / f"{uf}.json"
    novas = json.loads(arq.read_text(encoding="utf-8"))["linhas"] if arq.exists() else None
    if novas is not None and anos <= {l[0] for l in novas}:
        return limpar(novas)
    velhas = _no_ar(f"linhas/{uf}.json")
    return limpar(juntar_linhas(novas, velhas and velhas["linhas"]))


def em_linha(uf: str, l: list) -> tuple[ee.Linha, str | None]:
    """A linha guardada e a chave do deputado no TSE."""
    r = dict(zip(ee.CAMPOS_DA_LINHA, l))
    chave = r.pop("chave")
    return ee.Linha(uf=uf, **{**r, "coletiva": bool(r["coletiva"]), "pix": bool(r["pix"])}), chave


def conferir(somas: dict[tuple[str, int], float], doc: dict) -> None:
    """O total de cada estado em cada ano tem de ser o das páginas."""
    erradas = [f"{uf} {ano}: {somas.get((uf, int(ano)), 0) / 1e6:.1f} em vez de {a['v'] / 1e6:.1f}" for uf, anos in doc["uf"].items()
               for ano, a in anos.items() if abs(somas.get((uf, int(ano)), 0) - a["v"]) > max(1000, a["v"] * FOLGA)]
    if erradas:
        raise SystemExit(f"parei: a soma das linhas não bate com {ee.REFERENCIA.name} (R$ milhões): " + "; ".join(erradas))


# ---------------------------------------------------------------- quem mandou

def partido(p: dict) -> str | None:
    """O de hoje, se a Assembleia publica; senão, o da eleição de 2022."""
    s = (p.get("partido") or p.get("partidoEleicao") or "").strip()
    if not s or s.lower().replace(" ", "") == "s/partido":
        return "sem partido" if s else None
    return PARTIDOS.get(ee.sem_acento(s).upper(), s)


def quem_e(l: ee.Linha, chave: str | None) -> tuple[str, str]:
    """O autor de uma linha: (uf, chave do TSE, ou o nome, com um sinal quando a emenda é coletiva)."""
    return l.uf, chave or ("+" if l.coletiva else "") + l.autor


def nomes_dos_autores(pares: list[tuple[ee.Linha, str | None]], pessoas: dict[str, dict]) -> dict[tuple[str, str], str]:
    """quem_e → o nome na tela. O nome é a chave dos arquivos do mapa, então cada um precisa de um só dele: quando dois
    estados têm um autor com o mesmo nome ("João Paulo" em PE e na PB), os dois levam a sigla; e Roraima põe o nome de um
    deputado em emendas coletivas de 2023, que não são dele."""
    nomes = {quem_e(l, k): pessoas[k]["nome"] if k in pessoas else (acentuar(l.autor) if l.coletiva else l.autor) or EM_GRUPO for l, k in pares if l.autor or l.coletiva}
    gente = Counter((uf, n) for (uf, quem), n in nomes.items() if quem[0] != "+")
    ufs = Counter(n for _, n in {(uf, n) for (uf, _), n in nomes.items()})
    saida = {}
    for (uf, quem), n in nomes.items():
        outro = " (emenda coletiva)" if quem[0] == "+" and gente[(uf, n)] else " (outro)" if quem[0] != "+" and gente[(uf, n)] > 1 and quem[:4] != "tse-" else ""
        saida[(uf, quem)] = f"{n}{outro}" + (f" ({uf})" if ufs[n] > 1 else "")
    return saida


def original(pessoas: dict[str, dict], k: str) -> Path:
    return fotos_tse.CACHE / pessoas[k]["uf"] / f"{k.removeprefix('tse-')}.jpg"


def trazer_do_ar(chaves: set[str]) -> set[str]:
    """As fotos já prontas da versão no ar, para a carga do GitHub não pedir as mil ao TSE de novo. Devolve as que vieram."""
    try:
        autores = _no_ar("autores.json") if chaves else None
    except urllib.error.HTTPError:      # a primeira versão ainda não foi para o bucket
        autores = None
    tem = {f"tse-{Path(a['foto']).stem}" for a in (autores or {}).values() if a.get("foto")} & chaves
    base = json.loads(REFERENCIA_RESUMO.read_text(encoding="utf-8"))["base"] if tem else ""

    def trazer(k: str) -> bool:
        for tipo in ("fotos", "mini"):
            arq = PRONTAS / tipo / f"{k.removeprefix('tse-')}.jpg"
            if not arq.exists():
                pedido = urllib.request.Request(f"{base}/{tipo}/{arq.name}", headers={"User-Agent": USER_AGENT})
                try:
                    with urllib.request.urlopen(pedido, timeout=60, context=CONTEXTO_TLS) as r:
                        dados = r.read()
                except OSError:
                    return False
                arq.parent.mkdir(parents=True, exist_ok=True)
                arq.write_bytes(dados)
        return True
    ordem = sorted(tem)
    with ThreadPoolExecutor(8) as fila:
        return {k for k, veio in zip(ordem, fila.map(trazer, ordem)) if veio}


def baixar_fotos(pessoas: dict[str, dict], chaves: set[str]) -> set[str]:
    """As fotos dos deputados destas chaves no cache; devolve as chaves que têm foto."""
    por_uf: dict[str, set[str]] = defaultdict(set)
    prontas = trazer_do_ar({k for k in chaves if not original(pessoas, k).exists()})
    for k in chaves - prontas:
        por_uf[pessoas[k]["uf"]].add(k.removeprefix("tse-"))
    with ThreadPoolExecutor(8) as fila:
        faltam = dict(zip(por_uf, fila.map(lambda u: fotos_tse.baixar_do_estado(u, por_uf[u]), por_uf)))
    sem = {f"tse-{n}" for ns in faltam.values() for n in ns}
    if sem:
        print(f"  sem foto no TSE: {len(sem)}", flush=True)
    return chaves - sem


# ---------------------------------------------------------------- quem recebeu

# As palavras que mais aparecem sem acento nos nomes de quem recebeu ("Fundacao de Saude"). Só as que não existem sem ele.
PALAVRAS = ("associação associações fundação fundações educação saúde assistência município municípios comunitário comunitária agrícola técnico "
            "técnica tecnológico tecnologia ciência ciências beneficência misericórdia previdência habitação administração segurança público pública "
            "polícia econômico econômica ação ações união proteção promoção organização cooperação integração recuperação reabilitação "
            "alimentação inclusão formação produção produções clínica clínicas câncer criança crianças infância adolescência deficiência deficiências "
            "família famílias excelência esperança música artístico artística histórico comércio serviço serviços construção construções comunicação "
            "informação inovação federação confederação núcleo colégio são josé joão sebastião conceição evangélica evangélico católica católico "
            "goiás piauí região veículo veículos consórcio auxílio água transferência aquisição voluntários agrícolas turísticos artísticas artísticos "
            "básica políticas públicas públicos síndrome grêmio indústria ambulância ambulâncias sustentável aniversário realização legião mercês "
            "multifinalitário médico médicos hospitalização "
            "espírita espírito avança liderança lideranças comissão orçamento fiscalização tributação instituição instituições agência terapêutica coração cidadão órgão")


@cache
def acentos() -> dict[str, str]:
    """ "saude" → "saúde"; e as palavras compridas dos nomes de cidade ("florianopolis" → "florianópolis")."""
    cidades = {p.lower() for n in nomes_ibge().values() for p in re.findall(r"\w{7,}", n)}
    return {ee.sem_acento(p).lower(): p for p in (*sorted(cidades), *PALAVRAS.split()) if p != ee.sem_acento(p) and ee.sem_acento(p) not in cidades}


def acentuar(nome: str) -> str:
    """ "Fundacao de Saude Dilson" → "Fundação de Saúde Dilson". Só as palavras conhecidas: nome de gente fica como veio."""
    def troca(m: re.Match) -> str:
        p, certa = m.group(0), acentos().get(m.group(0).lower())
        return p if not certa else certa.upper() if p.isupper() and len(p) > 1 else certa.capitalize() if p[0].isupper() else certa
    return re.sub(r"\w+", troca, nome)


SIGLAS = re.compile(r"\b(Fms|Fmas|Fme|Usp|Apm|Ong|Osc|Bpm|Rpm|Pmmg|Pmsc|Cdce)\b")


def nomes_de_quem_recebeu(nomes: set[str]) -> dict[str, str]:
    """Como cada nome vai para a tela. O mesmo nome escrito com e sem acento na fonte fica com o acento; o genérico
    ("A ser definido pelo órgão") fica vazio, e a tela diz só o tipo de quem recebeu."""
    escritos = {n: SIGLAS.sub(lambda m: m.group(0).upper(), acentuar(titulo(n) or "")) for n in nomes if n and not ee.SEM_NOME.match(ee.sem_acento(n).upper())}
    escritos = {n: t[:1].upper() + t[1:] for n, t in escritos.items()}
    com_acento = {ee.sem_acento(t).lower(): t for t in sorted(escritos.values()) if t != ee.sem_acento(t)}
    return {n: com_acento.get(ee.sem_acento(t).lower(), t) for n, t in escritos.items()}


# ---------------------------------------------------------------- os arquivos

def mil(v: float) -> float | int:
    """R$ mil. Abaixo de R$ 10 mil, com uma casa: há emendas de R$ 1.500."""
    n = v / 1e3
    return round(n) if n >= 10 or n == round(n) else round(n, 1)


def montar(pares: list[tuple[ee.Linha, str | None]], doc: dict, pessoas: dict[str, dict], com_foto: set[str]) -> dict[str, object]:
    """{caminho: conteúdo} de tudo o que é JSON na pasta do mapa."""
    sem_pago = ee.anos_sem_pago([l for l, _ in pares])
    pago_no_ano = lambda uf, ano: doc["estados"][uf]["pago"] and (uf, ano) not in sem_pago  # noqa: E731
    anos = sorted({l.ano for l, _ in pares})
    i_ano = {a: i for i, a in enumerate(anos)}
    n = len(anos)
    nomes = nomes_dos_autores(pares, pessoas)
    recebeu = nomes_de_quem_recebeu({l.quem for l, _ in pares})

    serie: dict[str, list[float]] = defaultdict(lambda: [0.0] * n)
    pix: dict[str, list[float]] = defaultdict(lambda: [0.0] * n)
    por_autor: dict[str, Counter] = defaultdict(Counter)       # nome → {(ibge, ano): valor}
    sem_cidade: dict[str, list[float]] = defaultdict(lambda: [0.0] * n)
    na_cidade: dict[tuple[str, str], dict[int, Counter]] = defaultdict(lambda: defaultdict(Counter))   # (ibge, tipo) → ano → {nome: valor}
    emendas: dict[str, Counter] = defaultdict(Counter)
    total_uf: dict[tuple[str, int], float] = defaultdict(float)
    estado: dict[str, dict] = defaultdict(lambda: {k: [0.0] * n for k in ("s", "sem", "px", "pxsem")} | {"dep": [set() for _ in range(n + 1)], "depx": [set() for _ in range(n + 1)]})
    autores: dict[str, dict] = {}
    for l, chave in pares:
        v = (l.pago or 0.0) if pago_no_ano(l.uf, l.ano) else l.indicado
        if v <= 0:
            total_uf[(l.uf, l.ano)] += v
            continue
        i, nome = i_ano[l.ano], nomes.get(quem_e(l, chave), SEM_AUTOR)
        ibge = DF if l.ibge == ee.IBGE_DF else str(l.ibge) if l.ibge and l.ibge > 99 else None      # 2 dígitos: o estado inteiro (SC)
        total_uf[(l.uf, l.ano)] += v
        e = estado[l.uf]
        e["s"][i] += v
        if l.pix:
            e["px"][i] += v
        if not ibge:
            e["sem"][i] += v
            sem_cidade[nome][i] += v
            if l.pix:
                e["pxsem"][i] += v
        gente = nome != SEM_AUTOR and not l.coletiva
        if gente:
            for k in ("dep", "depx") if l.pix else ("dep",):
                e[k][i].add(nome)
                e[k][n].add(nome)
        if nome != SEM_AUTOR and nome not in autores:
            p = pessoas.get(chave or "")
            foto = f"fotos/{chave.removeprefix('tse-')}.jpg" if chave and chave in com_foto else None
            autores[nome] = {"foto": foto, "casa": "Câmara Legislativa" if l.uf == "DF" else "Assembleia", "partido": partido(p) if p else None, "uf": l.uf,
                             **({"pagina": f"/politicos/{p['uf'].lower()}/{p['slug']}"} if p else {}), **({"col": 1} if l.coletiva else {})}
        if not ibge:
            continue
        serie[ibge][i] += v
        if l.pix:
            pix[ibge][i] += v
        por_autor[nome][(ibge, i)] += v
        if gente:
            for tipo in ("", "Pix") if l.pix else ("",):
                na_cidade[(ibge, tipo)][i][nome] += v
                na_cidade[(ibge, tipo)][n][nome] += v
        quem = recebeu.get(l.quem) or l.grupo              # sem o nome, o tipo: 0 prefeitura, 1 entidade, 2 governo do estado
        emendas[ibge][(l.num, nome, "Pix" if l.pix else "", l.ano, quem, l.area, acentuar(titulo(l.que) or "") or None)] += v

    conferir(total_uf, doc)
    escritos = {ibge: (ibge, ee.uf_do_mun(ibge)) for ibge in serie}
    nome_da = nomes_das_cidades(escritos, nomes_ibge(), {k: x for k, (x, _) in json.loads(NOMES_SITE.read_text(encoding="utf-8"))["mun"].items()})
    mun = {ibge: {**nome_da[ibge], "s": [mil(v) for v in s], "st": {"Pix": [mil(v) for v in pix[ibge]]} if ibge in pix else {}} for ibge, s in sorted(serie.items())}

    ufs = {}
    for uf, m in sorted(doc["estados"].items()):
        e, tem = estado[uf], [str(a) in doc["uf"][uf] for a in anos]
        num = lambda vs: [mil(v) if t else None for v, t in zip(vs, tem)]  # noqa: E731, B023
        ufs[uf] = {"nome": m["nome"], "fonte": m["fonte"], "url": m["url"], "nota": m["nota"], "pix": int(m["pix"]),
                   "pago": [int(pago_no_ano(uf, a)) if t else None for a, t in zip(anos, tem)],
                   "s": num(e["s"]), "sem": num(e["sem"]), "px": num(e["px"]), "pxsem": num(e["pxsem"]),
                   "nd": [len(x) for x in e["dep"]], "ndx": [len(x) for x in e["depx"]]}

    ibges = sorted(serie)
    i_mun = {k: i for i, k in enumerate(ibges)}
    arq_autores = {}
    for nome in sorted({*por_autor, *sem_cidade}):
        ps, sem = por_autor.get(nome, Counter()), sem_cidade.get(nome, [0.0] * n)
        arq_autores[nome] = {"tipo": "", "t": mil(sum(ps.values()) + sum(sem)), "sem": [mil(v) for v in sem],
                             "p": [[i_mun[k], i, mil(v)] for (k, i), v in sorted(ps.items(), key=lambda kv: (-kv[1], kv[0]))]}

    indice: dict[str, int] = {}
    lugares: dict[str, dict] = {}
    for (ibge, tipo), por_ano in sorted(na_cidade.items()):
        linha = [[] for _ in range(n + 1)]
        for i, quem in por_ano.items():
            nome, v = min(quem.items(), key=lambda kv: (-kv[1], kv[0]))
            linha[i] = [[indice.setdefault(nome, len(indice)), mil(v)]]
        lugares.setdefault(ibge, {})[tipo] = linha

    arquivos: dict[str, object] = {
        "municipios.json": {"anos": anos, "unidade": "R$ mil", "uf": ufs, "mun": mun},
        "autores.json": dict(sorted(autores.items())),
        "por-autor.json": {"ibges": ibges, "anos": anos, "unidade": "R$ mil", "autores": arq_autores},
        "rostos-mun.json": {"autores": list(indice), "lugares": lugares},
    }
    for ibge, cont in emendas.items():
        arquivos[f"mun/{ibge}.json"] = [[num, nome, tipo, ano, ano, mil(v), quem, area, que, None] for (num, nome, tipo, ano, quem, area, que), v
                                        in sorted(cont.items(), key=lambda kv: (-kv[1], str(kv[0])))]
    linhas: dict[str, list] = defaultdict(list)
    for l, chave in pares:
        r = {**vars(l), "chave": chave, "coletiva": int(l.coletiva), "pix": int(l.pix)}
        linhas[l.uf].append([r[k] for k in ee.CAMPOS_DA_LINHA])
    for uf, ls in linhas.items():
        arquivos[f"linhas/{uf}.json"] = {"uf": uf, "campos": ee.CAMPOS_DA_LINHA, "linhas": ls}
    return arquivos


def texto(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def gerar(sem_fotos: bool) -> dict:
    doc = json.loads(ee.REFERENCIA.read_text(encoding="utf-8"))
    pessoas = {p["chave"]: p for p in json.loads(ee.POLITICOS.read_text(encoding="utf-8"))["politicos"] if p.get("casa") == "assembleia"}
    pares = [em_linha(uf, l) for uf, e in sorted(doc["estados"].items()) for l in linhas_do_estado(uf, set(e["anos"]))]
    chaves = {k for _, k in pares if k in pessoas}
    com_foto = {k for k in chaves if original(pessoas, k).exists()} if sem_fotos else baixar_fotos(pessoas, chaves)
    arquivos = {k: texto(v) for k, v in montar(pares, doc, pessoas, com_foto).items()}
    v = hashlib.sha1("".join(f"{k}|{hashlib.sha1(t.encode()).hexdigest()}|" for k, t in sorted(arquivos.items())).encode() + str(FORMATO).encode()).hexdigest()[:10]

    pasta = SAIDA / v
    if pasta.exists():
        shutil.rmtree(pasta)
    for k, t in arquivos.items():
        (pasta / k).parent.mkdir(parents=True, exist_ok=True)
        (pasta / k).write_text(t, encoding="utf-8")
    for k in sorted(com_foto):
        origem = original(pessoas, k)
        for tipo, lado in (("fotos", FOTO), ("mini", MINI)):
            destino = pasta / tipo / origem.name
            if origem.exists():
                fotos_tse.quadrada(origem, destino, lado)
            else:
                destino.parent.mkdir(exist_ok=True)
                shutil.copyfile(PRONTAS / tipo / origem.name, destino)

    dados = json.loads(arquivos["municipios.json"])
    resumo = {"versao": v, "base": f"{URL}/{v}", "gerado": doc["gerado"], "anos": dados["anos"], "unidade": "R$ mil", "estados": len(dados["uf"]),
              "municipios": len(dados["mun"]), "emendas": sum(1 for _ in pares), "deputados": len(chaves), "com_foto": len(com_foto)}
    tam = sum(f.stat().st_size for f in pasta.rglob("*") if f.is_file())
    print(f"versão {v}: {resumo['estados']} estados · {resumo['municipios']} cidades · {resumo['emendas']} linhas · {len(chaves)} deputados, "
          f"{len(com_foto)} com foto · {tam / 1e6:.0f} MB em {pasta.relative_to(c.RAIZ)}")
    return resumo


def ligar_para_desenvolvimento(v: str) -> None:
    """O servidor de desenvolvimento serve a pasta gerada por um link simbólico, como no mapa do Congresso."""
    alvo = SAIDA_RESUMO.parent / v
    if not alvo.is_symlink() and not alvo.exists():
        alvo.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(os.path.relpath(SAIDA / v, alvo.parent), alvo)


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-mapa-estadual", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="só copia o resumo da referência (publicação automática)")
    p.add_argument("--sem-fotos", action="store_true", help="não baixa fotos novas; usa só as do cache")
    args = p.parse_args()
    if args.sem_baixar:
        if REFERENCIA_RESUMO.exists():
            SAIDA_RESUMO.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REFERENCIA_RESUMO, SAIDA_RESUMO)
            print(f"saída: {SAIDA_RESUMO.relative_to(c.RAIZ)} (cópia da referência)")
        return
    if not NOMES_SITE.exists():
        raise SystemExit("falta site/public/data/mapa/nomes.json: rode `uv run mapa` ou baixe de orcamentobrasileiro.com.br/data/mapa/nomes.json")
    resumo = gerar(args.sem_fotos)
    for alvo in (SAIDA_RESUMO, REFERENCIA_RESUMO):
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(texto(resumo), encoding="utf-8")
    ligar_para_desenvolvimento(resumo["versao"])
    print(f"saída: {REFERENCIA_RESUMO.relative_to(c.RAIZ)} · depois, `uv run espelho` leva a pasta para o bucket")


if __name__ == "__main__":
    main()
