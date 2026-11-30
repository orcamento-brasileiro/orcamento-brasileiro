"""Internações pelo SUS por cidade onde o paciente mora: diagnóstico, hospital, dias, mortes e valor.

    uv run internacoes                 # 2015 até o ano passado; lê o que falta
    uv run internacoes 2023 2024       # só esses anos

Fonte: SIH/SUS (Sistema de Informações Hospitalares), os arquivos RD do DATASUS, um por estado e mês
(ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{aa}{mm}.dbc). Cada linha é uma
ficha de internação (AIH) paga pelo SUS; não tem nome, CPF nem endereço do paciente.

Cada arquivo segue este caminho:
1. vem do espelho público, se já estiver lá (brutos/datasus/sih/; a lista do bucket é lida uma vez, para não
   pedir à Cloudflare um arquivo que não existe), ou do FTP do DATASUS;
2. o que veio do DATASUS sobe para o espelho, para a próxima leitura não depender do FTP, que é lento e cai;
3. é lido e somado por cidade onde o paciente mora;
4. a cópia local é apagada: este computador não tem espaço para os ~10 GB.

Só a primeira AIH de cada internação conta (IDENT = 1); as de continuação, não. Fica, por arquivo, em
data/raw/datasus/sih-agregado/RD{UF}{aa}{mm}.json:
    {ibge6: {"t": [internações, mortes no hospital, dias internado, valor pago, sensíveis à atenção primária],
             "cid": {CID com 3 caracteres: [internações, mortes]},
             "hosp": {CNES do hospital: internações}}}
"Sensíveis à atenção primária": a lista da Portaria SAS/MS 221/2008 (analise_emendas_saude.ICSAP).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import cidades as c
from . import espelho
from .analise_emendas_saude import sensivel_a_atencao_primaria

URL_DATASUS = "ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/{nome}"
PASTA_ESPELHO = "brutos/datasus/sih"
URL_ESPELHO = f"{espelho.URL}/{PASTA_ESPELHO}/{{nome}}"
# Direto no Backblaze, sem a Cloudflare: para o arquivo que acabou de subir e cuja ausência a Cloudflare guardou
# em cache (ela guarda o 404 por 30 dias). Por isso a lista do bucket é lida uma vez e só se pede o que existe.
URL_B2 = f"https://f005.backblazeb2.com/file/{espelho.BUCKET}/{PASTA_ESPELHO}/{{nome}}"
SAIDA = c.RAIZ / "data" / "raw" / "datasus" / "sih-agregado"
PRIMEIRO_ANO = 2015
CAMPOS = ("IDENT", "MUNIC_RES", "CNES", "DIAG_PRINC", "DIAS_PERM", "MORTE", "VAL_TOT")


def _baixar(url: str, destino: str) -> bool:
    """Baixa para `destino`; False se o arquivo não existe lá (404/550)."""
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "orcamento-brasileiro"}),
                                        timeout=900) as resp, open(destino, "wb") as f:
                shutil.copyfileobj(resp, f)
            return True
        except urllib.error.HTTPError as erro:
            if erro.code == 404:
                return False
            if tentativa == 3:
                raise
        except Exception as erro:   # o FTP do DATASUS cai e volta
            if "550" in str(erro):
                return False
            if tentativa == 3:
                raise
        time.sleep(30 * (tentativa + 1))
    return False


def ler(dbc: str) -> dict:
    """Um .dbc do SIH → o agregado por cidade onde o paciente mora (ver o cabeçalho)."""
    import datasus_dbc
    import dbfread
    with tempfile.TemporaryDirectory() as d:
        dbf = os.path.join(d, "rd.dbf")
        datasus_dbc.decompress(dbc, dbf)
        tabela = dbfread.DBF(dbf, encoding="latin-1", load=False)
        pos, inicio = {}, 1   # o primeiro byte de cada registro é a marca de apagado
        for campo in tabela.fields:
            pos[campo.name] = (inicio, inicio + campo.length)
            inicio += campo.length
        faltam = [k for k in CAMPOS if k not in pos]
        if faltam:
            raise ValueError(f"{dbc}: faltam as colunas {faltam}")
        fatia = {k: slice(*pos[k]) for k in CAMPOS}
        por: dict = defaultdict(lambda: {"t": [0, 0, 0, 0.0, 0], "cid": defaultdict(lambda: [0, 0]), "hosp": defaultdict(int)})
        sensivel: dict[str, bool] = {}
        tam = tabela.header.recordlen
        with open(dbf, "rb") as f:
            f.seek(tabela.header.headerlen)
            while (reg := f.read(tam)) and len(reg) == tam:
                if reg[0:1] == b"*" or reg[fatia["IDENT"]].strip() != b"1":
                    continue
                txt = lambda k: reg[fatia[k]].decode("latin-1").strip()
                x = por[txt("MUNIC_RES")[:6]]
                cid = txt("DIAG_PRINC").upper()
                morte = txt("MORTE") == "1"
                if cid not in sensivel:
                    sensivel[cid] = sensivel_a_atencao_primaria(cid)
                t = x["t"]
                t[0] += 1
                t[1] += morte
                t[2] += int(txt("DIAS_PERM") or 0)
                t[3] += float(txt("VAL_TOT") or 0)
                t[4] += sensivel[cid]
                k = x["cid"][cid[:3]]
                k[0] += 1
                k[1] += morte
                x["hosp"][txt("CNES").zfill(7)] += 1
    return {m: {"t": [*v["t"][:3], round(v["t"][3], 2), v["t"][4]], "cid": dict(v["cid"]), "hosp": dict(v["hosp"])}
            for m, v in por.items()}


def no_espelho() -> set[str]:
    """Os .dbc que o bucket já tem (uma listagem só, no começo)."""
    saida = espelho.b2("ls", "-r", f"b2://{espelho.BUCKET}/{PASTA_ESPELHO}/", capturar=True) or ""
    return {linha.strip().rsplit("/", 1)[-1] for linha in saida.splitlines() if linha.strip().endswith(".dbc")}


def um_arquivo(uf: str, ano: int, mes: int, existentes: set[str] | None = None) -> str:
    nome = f"RD{uf}{ano % 100:02d}{mes:02d}.dbc"
    saida = SAIDA / nome.replace(".dbc", ".json")
    if saida.exists():
        return ""
    with tempfile.TemporaryDirectory() as d:
        dbc = os.path.join(d, nome)
        origem = "espelho"
        no_bucket = nome in (existentes if existentes is not None else no_espelho())
        if not (no_bucket and (_baixar(URL_ESPELHO.format(nome=nome), dbc) or _baixar(URL_B2.format(nome=nome), dbc))):
            origem = "DATASUS"
            if not _baixar(URL_DATASUS.format(nome=nome), dbc):
                return f"{nome}: não existe no DATASUS (mês ainda não publicado?)"
            espelho.b2("file", "upload", "--no-progress", "--quiet", "--content-type", "application/octet-stream",
                       espelho.BUCKET, dbc, f"{PASTA_ESPELHO}/{nome}", capturar=True)
        agregado = ler(dbc)
    SAIDA.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_suffix(".tmp")
    tmp.write_text(json.dumps(agregado, separators=(",", ":")))
    tmp.replace(saida)
    return f"{nome}: {sum(v['t'][0] for v in agregado.values()):,} internações ({origem})".replace(",", ".")


def main() -> None:
    p = argparse.ArgumentParser(prog="internacoes", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("anos", type=int, nargs="*", default=list(range(PRIMEIRO_ANO, date.today().year)))
    p.add_argument("--paralelo", type=int, default=6)
    a = p.parse_args()
    pedidos = [(uf, ano, m) for ano in sorted(a.anos) for uf in sorted(c.SIGLAS.values()) for m in range(1, 13)]
    feitos = sum((SAIDA / f"RD{uf}{ano % 100:02d}{m:02d}.json").exists() for uf, ano, m in pedidos)
    print(f"{len(pedidos)} arquivos, {feitos} já lidos", flush=True)

    existentes = no_espelho()
    print(f"{len(existentes)} já no espelho", flush=True)

    def seguro(p_):
        try:
            return um_arquivo(*p_, existentes)
        except Exception as erro:
            return f"RD{p_[0]}{p_[1] % 100:02d}{p_[2]:02d}: falhou ({erro}); rode de novo para tentar só os que faltam"
    with ThreadPoolExecutor(a.paralelo) as ex:
        for linha in ex.map(seguro, pedidos):
            if linha:
                print(linha, flush=True)


if __name__ == "__main__":
    main()
