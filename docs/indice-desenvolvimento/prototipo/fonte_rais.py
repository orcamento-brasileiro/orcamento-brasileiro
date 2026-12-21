"""RAIS (vínculos, microdados públicos do PDET/MTE) → emprego formal e massa salarial por município e ano.

    pipeline/.venv/bin/python -I docs/indice-desenvolvimento/prototipo/fonte_rais.py            # 2015 a 2024
    pipeline/.venv/bin/python -I docs/indice-desenvolvimento/prototipo/fonte_rais.py 2023 2024  # só esses anos
    (rais.csv sempre junta 2015–2024 e os anos pedidos que estiverem completos no cache)
    pipeline/.venv/bin/python -I docs/indice-desenvolvimento/prototipo/fonte_rais.py --conferir # só junta e confere

Fonte: ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/{ano}/ (o FTP do PDET; não há espelho HTTP que responda).
- 2015 a 2017: um arquivo por UF ({UF}{ano}.7z, um .txt dentro), separado por ';' e com vírgula decimal;
- 2018 em diante: RAIS_VINC_PUB_{região}.7z (NORTE, NORDESTE, CENTRO_OESTE, MG_ES_RJ, SP, SUL e, desde 2022,
  NI = sem UF identificada). Os anos republicados pelo MTE em 2026 (2023 em diante) vêm separados por ',', com
  aspas e ponto decimal; o leitor descobre o formato pela linha de cabeçalho.
Usa a versão corrente de cada ano (não as pastas "Legado" nem "Parcial").

O que sai, em docs/indice-desenvolvimento/prototipo/saida/ (fora do git):
- rais.csv: ibge6, ano, e para os vínculos ATIVOS EM 31/12, pelo município do ESTABELECIMENTO
  ("Município", não "Município Trab"):
    vinculos_ativos_31dez  quantidade de vínculos;
    massa_salarial_dez     soma da remuneração de dezembro ("Vl Remun Dezembro Nom"), R$ nominais;
    massa_salarial_media   soma da remuneração média do ano ("Vl Remun Média Nom"), R$ nominais
                           (= remuneração média anual × vínculos, a outra forma de medir a massa);
    remuneracao_media      massa_salarial_media / vinculos_ativos_31dez (R$ por mês, nominal);
    ativos_sem_rem_dez     ativos em 31/12 com remuneração de dezembro zero ou vazia (afastados etc.);
    vinculos_no_ano        todos os vínculos do ano, inclusive os desligados antes de 31/12;
    ativos_abandonados     ativos em 31/12 marcados como "vínculo abandonado" (coluna que só existe na
                           republicação de 2026, de 2023 em diante). O MTE os tira do estoque oficial: o Norte
                           de 2025 dá 3.911.021 ativos com eles e 3.869.191 sem, exatamente o número do Sumário
                           Executivo RAIS 2025. Por isso ficam fora das outras colunas e são contados só aqui.
  Só entram códigos que existem na lista de municípios do IBGE (6 primeiros dígitos); o que a RAIS não
  atribui a município (999999, arquivo NI) entra só no total nacional da conferência.
- rais_conferencia.csv: por ano, total nacional dos microdados × número oficial do MTE, municípios com vínculo.

Cache em data/raw/rais/{ano}/:
- lista_ftp.txt: a listagem do FTP (nome e tamanho), para saber se um download terminou;
- agregado/{arquivo}.csv (+ .json com linhas lidas): o agregado por município de cada .7z. Se ele existe, o
  .7z não é baixado de novo;
- {arquivo}.7z: só enquanto é agregado. Os 7z de 2015–2024 somam ~29 GB e o disco tinha 28 GB livres, por isso
  o padrão é APAGAR cada .7z que este script baixou, depois de agregá-lo (fica só o agregado). Use --manter-7z
  para guardar. Um .7z que já estava no cache (como os de 2025, usados por docs/estudo-folha-professores) nunca
  é apagado.
Lê o .7z em streaming (7zz e -so → csv latin-1), sem descompactar no disco. Só agregados por município
são gravados; nenhuma linha individual é guardada.

Números oficiais (estoque de vínculos ativos em 31/12, divulgação anual da RAIS pelo MTE) em OFICIAL, abaixo.
Os microdados foram republicados depois (2015–2017, 2019, 2020, 2023 e 2024 têm arquivos de 2026), então o total
dos microdados pode diferir um pouco da divulgação original.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
CACHE = RAIZ_DADOS / "rais"
AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = range(2015, 2025)
FTP = "ftp://ftp.mtps.gov.br/pdet/microdados/RAIS"
SETE_Z = shutil.which("7zz") or shutil.which("7z") or "7zz"
FOLGA_DISCO = 6 * 2**30          # não começa um download se sobrar menos que isto livre depois dele
_TRAVA = threading.Lock()
_EM_CURSO: dict[Path, int] = {}   # .part sendo baixado → tamanho final

# Estoque oficial de vínculos ativos em 31/12 (MTE, divulgação da RAIS de cada ano).
#   2021: Sumário Executivo RAIS 2021 ("+48.728.871 vínculos ativos"; variação de +2.492.695 sobre 2020 → 2020);
#   2022: Sumário Executivo RAIS 2022 ("52.790.864 vínculos ativos");
#   2023: Sumário Executivo RAIS 2023 ("54.706.385 vínculos ativos", versão completa);
#   2024: Sumário Executivo RAIS 2025 (59.970.945 em 2025, +2.838.789 sobre 31/12/2024 → 57.132.156), igual ao
#         Sumário Executivo RAIS 2024;
#   2019: divulgação de 26/10/2020 (47.554.211; +923.096 sobre 2018 → 2018 = 46.631.115);
#   2017: 2018 menos 349.525 (divulgação da RAIS 2018); 2016 e 2015: divulgações das RAIS 2016 e 2015
#         (46,06 e 48,06 milhões).
#   2025: Sumário Executivo RAIS 2025 ("59.970.945 vínculos ativos, em 31/12/2025").
OFICIAL = {2015: 48_060_807, 2016: 46_060_198, 2017: 46_281_590, 2018: 46_631_115, 2019: 47_554_211,
           2020: 46_236_176, 2021: 48_728_871, 2022: 52_790_864, 2023: 54_706_385, 2024: 57_132_156,
           2025: 59_970_945}
# Revisões publicadas depois: a Tabela 5 do Sumário Executivo RAIS 2025 (vínculos por região e UF, 2023 a 2025)
# traz 2023 = 55.316.614, acima dos 54.706.385 da divulgação de 2023 (declarações entregues depois). É a versão
# que os microdados republicados em 2026 devem reproduzir.
REVISTO = {2023: 55_316_614}

CAMPOS_AGREGADO = ["mun6", "ativos", "massa_dez", "massa_media", "ativos_sem_rem_dez", "vinculos_no_ano",
                   "ativos_abandonados"]


# ---------------------------------------------------------------- lista e download

def listar(ano: int) -> dict[str, int]:
    """{arquivo .7z de vínculos: tamanho em bytes}, pela listagem do FTP (guardada em cache)."""
    pasta = CACHE / str(ano)
    pasta.mkdir(parents=True, exist_ok=True)
    cache = pasta / "lista_ftp.txt"
    try:
        r = subprocess.run(["curl", "-s", "-S", "--max-time", "120", "--retry", "5", f"{FTP}/{ano}/"],
                           capture_output=True, check=True, timeout=900)
        texto = r.stdout.decode("latin-1")
        cache.write_text(texto, encoding="utf-8")
    except (subprocess.SubprocessError, OSError) as e:
        if not cache.exists():
            raise RuntimeError(f"{ano}: não consegui listar o FTP e não há lista em cache") from e
        print(f"{ano}: FTP indisponível ({e}); usando a lista em cache", flush=True)
        texto = cache.read_text(encoding="utf-8")
    arquivos = {}
    for linha in texto.splitlines():
        m = re.match(r"^\S+\s+\S+\s+(\d+)\s+(\S+\.7z)\s*$", linha)
        if not m:
            continue
        nome = m.group(2)
        if re.fullmatch(r"[A-Z]{2}\d{4}\.7z", nome) or nome.startswith("RAIS_VINC_PUB_"):
            arquivos[nome] = int(m.group(1))
    if not arquivos:
        raise RuntimeError(f"{ano}: nenhum arquivo de vínculos na listagem do FTP")
    return arquivos


def baixar(ano: int, nome: str, tamanho: int) -> tuple[Path, bool]:
    """Baixa com curl (retomando de onde parou), confere o tamanho e só então renomeia de .part para .7z.
    Devolve (arquivo, baixado agora?): um .7z que já estava no cache não é apagado depois.
    """
    destino = CACHE / str(ano) / nome
    if destino.exists() and destino.stat().st_size == tamanho:
        return destino, False
    parte = destino.with_name(nome + ".part")
    while True:     # reserva o espaço que ainda falta baixar deste e dos outros downloads em curso
        with _TRAVA:
            outros = sum(_falta(p, t) for p, t in _EM_CURSO.items())
            if shutil.disk_usage(CACHE).free - outros - _falta(parte, tamanho) >= FOLGA_DISCO:
                _EM_CURSO[parte] = tamanho
                break
        print(f"  {ano}/{nome}: esperando espaço em disco", flush=True)
        time.sleep(60)
    try:
        return _baixar_curl(ano, nome, tamanho, parte, destino), True
    finally:
        with _TRAVA:
            _EM_CURSO.pop(parte, None)


def _falta(parte: Path, tamanho: int) -> int:
    return tamanho - (parte.stat().st_size if parte.exists() else 0)


def _baixar_curl(ano: int, nome: str, tamanho: int, parte: Path, destino: Path) -> Path:
    """Sem o --retry do próprio curl: ao repetir, ele volta o .part ao tamanho do início da chamada e perde o que
    baixou. Aqui cada nova chamada retoma (-C -) do tamanho atual; só contam as tentativas que não avançaram
    (o FTP derruba conexões lentas e o Mac dormindo deixa todas paradas)."""
    sem_avanco = 0
    while sem_avanco < 15:
        antes = parte.stat().st_size if parte.exists() else 0
        r = subprocess.run(["curl", "-s", "-S", "--connect-timeout", "60", "--speed-time", "120",
                            "--speed-limit", "10000", "-C", "-", "-o", str(parte), f"{FTP}/{ano}/{nome}"],
                           capture_output=True)
        feito = parte.stat().st_size if parte.exists() else 0
        if feito == tamanho:
            parte.rename(destino)
            return destino
        if feito > tamanho:                       # o arquivo mudou no servidor: recomeça
            parte.unlink()
            feito = 0
        sem_avanco = sem_avanco + 1 if feito <= antes else 0
        print(f"  {ano}/{nome}: parou em {feito:,}/{tamanho:,} bytes, retomando "
              f"({r.stderr.decode(errors='replace').strip()[:80]})", flush=True)
        time.sleep(min(30 * (sem_avanco + 1), 300))
    raise RuntimeError(f"{ano}/{nome}: download não avança")


# ---------------------------------------------------------------- leitura e agregação

def _norm(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower().strip().strip('"')
    return re.sub(r"\s+", " ", s.replace(" - codigo", "")).strip()


COLUNAS = {   # nome normalizado no cabeçalho → campo (2015–2022 / republicação de 2026)
    "municipio": "mun",
    "vinculo ativo 31/12": "ativo", "ind vinculo ativo 31/12": "ativo",
    "vl remun dezembro nom": "dez", "vl rem dezembro nom": "dez",
    "vl remun media nom": "media", "vl rem media nom": "media",
    "ind vinculo abandonado": "abandonado",   # só na republicação de 2026 (2023 em diante)
}


def agregar(arquivo: Path) -> dict:
    """Lê um .7z em streaming e grava agregado/{arquivo}.csv com os totais por município (código de 6 dígitos)."""
    proc = subprocess.Popen([SETE_Z, "e", "-so", str(arquivo)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    texto = io.TextIOWrapper(proc.stdout, encoding="latin-1", newline="")
    cab = texto.readline()
    sep = ";" if cab.count(";") > cab.count(",") else ","
    nomes = next(csv.reader([cab], delimiter=sep))
    idx: dict[str, int] = {}
    for k, n in enumerate(nomes):
        campo = COLUNAS.get(_norm(n))
        if campo and campo not in idx:
            idx[campo] = k
    faltam = {"mun", "ativo", "dez", "media"} - set(idx)
    if faltam:
        proc.kill()
        raise RuntimeError(f"{arquivo.name}: colunas não encontradas {faltam}; cabeçalho: {nomes}")
    c_mun, c_ativo, c_dez, c_med = idx["mun"], idx["ativo"], idx["dez"], idx["media"]
    c_aband = idx.get("abandonado")
    largura = len(nomes)
    virgula = sep == ";"   # formato antigo: vírgula decimal e zeros à esquerda ("0000001090,26")
    leitor = (csv.reader(texto, delimiter=";", quoting=csv.QUOTE_NONE) if virgula
              else csv.reader(texto, delimiter=","))
    agg: dict[str, list] = {}
    linhas = tortas = 0
    for r in leitor:
        linhas += 1
        if len(r) != largura:
            tortas += 1
            continue
        mun = r[c_mun].strip()
        a = agg.get(mun)
        if a is None:
            a = agg[mun] = [0, 0.0, 0.0, 0, 0, 0]
        a[4] += 1
        if r[c_ativo].strip() != "1":
            continue
        if c_aband is not None and r[c_aband].strip() == "1":   # o MTE tira do estoque oficial
            a[5] += 1
            continue
        a[0] += 1
        d, m = r[c_dez].strip(), r[c_med].strip()
        if virgula:
            d, m = d.replace(",", "."), m.replace(",", ".")
        dv = float(d) if d else 0.0
        a[1] += dv
        a[2] += float(m) if m else 0.0
        if dv <= 0:
            a[3] += 1
    proc.wait()
    erro = proc.stderr.read().decode(errors="replace")
    if proc.returncode != 0 or linhas == 0:
        raise RuntimeError(f"{arquivo.name}: 7z saiu com código {proc.returncode} após {linhas:,} linhas: {erro[:300]}")
    pasta = arquivo.parent / "agregado"
    pasta.mkdir(exist_ok=True)
    tmp = pasta / (arquivo.stem + ".csv.tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(CAMPOS_AGREGADO)
        for mun in sorted(agg):
            a = agg[mun]
            w.writerow([mun, a[0], f"{a[1]:.2f}", f"{a[2]:.2f}", a[3], a[4], a[5]])
    meta = {"arquivo": arquivo.name, "bytes_7z": arquivo.stat().st_size, "linhas": linhas, "linhas_tortas": tortas,
            "separador": sep, "ativos": sum(a[0] for a in agg.values()),
            "ativos_abandonados": sum(a[5] for a in agg.values()), "tem_coluna_abandonado": c_aband is not None, "gravado": time.strftime("%Y-%m-%d %H:%M")}
    (pasta / (arquivo.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    tmp.rename(pasta / (arquivo.stem + ".csv"))
    return meta


def agregado_valido(csv_agregado: Path) -> bool:
    """O agregado conta para o cache se já separa os vínculos abandonados, ou se veio do formato antigo (';',
    2015–2022), que não tem essa coluna."""
    if not csv_agregado.exists():
        return False
    with open(csv_agregado) as f:
        if "ativos_abandonados" in f.readline():
            return True
    meta = csv_agregado.with_suffix(".json")
    return meta.exists() and json.loads(meta.read_text()).get("separador") == ";"


def processar(ano: int, nome: str, tamanho: int, agregador: ProcessPoolExecutor, manter: bool) -> str:
    """Baixa (se preciso), agrega num processo separado e apaga o .7z que baixou (salvo --manter-7z)."""
    arq, novo = baixar(ano, nome, tamanho)
    meta = agregador.submit(agregar, arq).result()
    apagado = novo and not manter
    if apagado:
        arq.unlink()
    livre = shutil.disk_usage(CACHE).free / 2**30
    return (f"{ano}/{nome}: {meta['linhas']:,} linhas ({meta['linhas_tortas']:,} tortas), {meta['ativos']:,} ativos"
            f"{'; 7z apagado' if apagado else ''}; {livre:.1f} GB livres")


# ---------------------------------------------------------------- junta e confere

def municipios_ibge() -> set[str]:
    """Códigos de 6 dígitos dos municípios do IBGE (lista já baixada por dados.py)."""
    arq = RAIZ_DADOS / "ibge" / "localidades-municipios.json"
    if arq.exists():
        return {str(m["id"])[:6] for m in json.loads(arq.read_text())}
    with open(SAIDA / "municipios.csv") as f:
        return {l["ibge"][:6] for l in csv.DictReader(f)}


def juntar(anos) -> None:
    validos = municipios_ibge()
    linhas, conf = [], []
    for ano in anos:
        pasta = CACHE / str(ano) / "agregado"
        lista = CACHE / str(ano) / "lista_ftp.txt"
        esperados = set()
        if lista.exists():
            esperados = {Path(n).stem for n in re.findall(r"\s(\S+\.7z)\s*$", lista.read_text(encoding="utf-8"), re.M)
                         if re.fullmatch(r"[A-Z]{2}\d{4}\.7z", n) or n.startswith("RAIS_VINC_PUB_")}
        feitos = {p.stem for p in pasta.glob("*.csv")} if pasta.exists() else set()
        if not feitos or (esperados and esperados - feitos):
            print(f"{ano}: incompleto (faltam {sorted(esperados - feitos)}); fica fora de rais.csv", flush=True)
            continue
        tot: dict[str, list] = {}
        tortas = 0
        for p in sorted(pasta.glob("*.csv")):
            if not agregado_valido(p):
                raise RuntimeError(f"{p}: agregado de versão antiga; apague e rode de novo")
            tortas += json.loads(p.with_suffix(".json").read_text()).get("linhas_tortas", 0)
            with open(p) as f:
                for l in csv.DictReader(f):
                    t = tot.setdefault(l["mun6"], [0, 0.0, 0.0, 0, 0, 0])
                    t[0] += int(l["ativos"]); t[1] += float(l["massa_dez"]); t[2] += float(l["massa_media"])
                    t[3] += int(l["ativos_sem_rem_dez"]); t[4] += int(l["vinculos_no_ano"])
                    t[5] += int(l.get("ativos_abandonados") or 0)
        nacional = sum(t[0] for t in tot.values())
        nos_mun = {m: t for m, t in tot.items() if m in validos and t[0] > 0}
        for m, t in sorted(nos_mun.items()):
            linhas.append({"ibge6": m, "ano": ano, "vinculos_ativos_31dez": t[0], "massa_salarial_dez": round(t[1], 2),
                           "massa_salarial_media": round(t[2], 2), "remuneracao_media": round(t[2] / t[0], 2),
                           "ativos_sem_rem_dez": t[3], "vinculos_no_ano": t[4], "ativos_abandonados": t[5]})
        no_mun = sum(t[0] for t in nos_mun.values())
        massa = sum(t[1] for t in nos_mun.values())
        oficial = REVISTO.get(ano) or OFICIAL.get(ano)
        conf.append({"ano": ano, "ativos_microdados": nacional, "oficial_mte": OFICIAL.get(ano, ""),
                     "oficial_revisto": REVISTO.get(ano, ""),
                     "abandonados_fora": sum(t[5] for t in tot.values()),
                     "diferenca_pct": round(100 * (nacional / oficial - 1), 3) if oficial else "",
                     "ativos_em_municipio_ibge": no_mun, "ativos_sem_municipio": nacional - no_mun,
                     "municipios_com_vinculo": len(nos_mun), "massa_dez_bilhoes": round(massa / 1e9, 2),
                     "rem_dez_media": round(massa / no_mun, 2), "linhas_tortas": tortas,
                     "codigos_fora_ibge": ";".join(sorted(m for m in tot if m not in validos and tot[m][0] > 0))[:200]})
    SAIDA.mkdir(exist_ok=True)
    if linhas:
        with open(SAIDA / "rais.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(linhas[0]))
            w.writeheader()
            w.writerows(linhas)
    if conf:
        with open(SAIDA / "rais_conferencia.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(conf[0]))
            w.writeheader()
            w.writerows(conf)
        print(f"\n{'ano':>4} {'microdados':>12} {'oficial MTE':>12} {'revisto':>12} {'dif %':>7} {'sem mun.':>9}"
              f" {'municípios':>10} {'massa dez (R$ bi)':>17} {'rem. dez média':>14}")
        for c in conf:
            num = lambda v: f"{v:,}" if v != "" else ""
            print(f"{c['ano']:>4} {c['ativos_microdados']:>12,} {num(c['oficial_mte']):>12} {num(c['oficial_revisto']):>12}"
                  f" {c['diferenca_pct']:>7} {c['ativos_sem_municipio']:>9,} {c['municipios_com_vinculo']:>10,}"
                  f" {c['massa_dez_bilhoes']:>17,} {c['rem_dez_media']:>14,.2f}")
    print(f"\nrais.csv: {len(linhas):,} linhas", flush=True)


# ---------------------------------------------------------------- principal

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("anos", nargs="*", type=int, default=list(ANOS))
    p.add_argument("--downloads", type=int, default=16, help="downloads simultâneos (o FTP dá ~0,6 MB/s por conexão)")
    p.add_argument("--agregadores", type=int, default=4, help="processos lendo .7z ao mesmo tempo")
    p.add_argument("--manter-7z", action="store_true", help="não apaga o .7z depois de agregar")
    p.add_argument("--conferir", action="store_true", help="só junta os agregados que já existem e confere")
    a = p.parse_args()
    if not a.conferir:
        tarefas = []
        for ano in a.anos:
            for nome, tam in listar(ano).items():
                if not agregado_valido(CACHE / str(ano) / "agregado" / (Path(nome).stem + ".csv")):
                    tarefas.append((tam, ano, nome))
        # ano a ano, do mais recente, para que anos inteiros fiquem prontos cedo; dentro do ano, os maiores
        # primeiro, para não terminar esperando um SP sozinho
        tarefas.sort(key=lambda t: (-t[1], -t[0]))
        print(f"{len(tarefas)} arquivos a processar, {sum(t[0] for t in tarefas) / 2**30:.1f} GB compactados; "
              f"{shutil.disk_usage(CACHE).free / 2**30:.1f} GB livres", flush=True)
        erros = []
        with ProcessPoolExecutor(a.agregadores) as agregador, ThreadPoolExecutor(a.downloads) as fila:
            futuros = {fila.submit(processar, ano, nome, tam, agregador, a.manter_7z): (ano, nome)
                       for tam, ano, nome in tarefas}
            for f in as_completed(futuros):
                try:
                    print(f.result(), flush=True)
                except Exception as e:      # segue com os outros; o arquivo fica para a próxima rodada
                    erros.append(futuros[f])
                    print(f"ERRO {futuros[f]}: {e}", flush=True)
        if erros:
            print(f"{len(erros)} arquivos com erro (rode de novo): {erros}", flush=True)
    juntar(sorted(set(ANOS) | set(a.anos)))


if __name__ == "__main__":
    main()
