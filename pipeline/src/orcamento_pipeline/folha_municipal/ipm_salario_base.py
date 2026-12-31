"""Retrato datado dos vínculos de servidores e eleitos na API pública de pessoal da IPM."""

from __future__ import annotations

import csv
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from . import comum

UFS = ("PR", "RS", "MG")
# A API de pessoal é a mesma em todo portal da IPM; o cadastro pode ser lido nos outros estados, um município por vez.
UFS_CADASTRO = UFS + ("SC", "SP", "ES", "BA")
ROTA = "/api/transparencia-pessoal-funcionarios"
CHAVE = ["uf", "ibge", "municipio", "orgao"]
CAMPOS = CHAVE + ["entidade", "mandato", "nome", "cargo", "salario_base", "fonte", "consultado_em"]
ESTADO = CHAVE + ["situacao", "linhas", "fonte", "fontes_conferidas", "detalhe", "consultado_em"]


def valor_base(valor):
    if valor is None or valor == "":
        return None
    s = str(valor).strip()
    if re.fullmatch(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{1,2}", s):
        s = s.replace(".", "").replace(",", ".")
    if re.fullmatch(r"-?\d+(?:\.\d{1,2})?", s):
        return format(Decimal(s), ".2f")
    raise ValueError("formato de salário-base desconhecido")


def ler_pagina(fonte, pagina):
    req = Request(f"{fonte}?pagina={pagina}", headers={"Accept": "application/json", "User-Agent": "orcamento-br/1.0"})
    for tentativa in range(4):
        try:
            with urlopen(req, timeout=35) as r:
                if "json" not in r.headers.get_content_type():
                    raise ValueError("a fonte respondeu sem JSON")
                return json.load(r)
        except HTTPError as e:
            if e.code == 429 and tentativa < 3:
                espera = e.headers.get("Retry-After", "")
                if espera and not espera.isdigit():
                    raise
                time.sleep(max(int(espera or 0), 2 ** (tentativa + 1)))
                continue
            if e.code not in (500, 502, 503, 504) or tentativa:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if tentativa:
                raise
        time.sleep(2)


def tipo_entidade(entidade):
    nome = comum.so_letras(entidade)
    if re.search(r"\b(FUNDO|INSTITUTO|AUTARQUIA|FUNDACAO|PREVIDENCIA|PREV|CAIXA|SERVICO AUTONOMO)\b", nome):
        return "outra-entidade"
    if re.search(r"\b(CAMARA|LEGISLATIVO)\b", nome):
        return "camara"
    if re.search(r"\b(PREFEITURA|MUNICIPIO|EXECUTIVO)\b", nome):
        return "prefeitura"
    return "outra-entidade"


def orgao_vinculo(entidade, mandato):
    # Há folhas unificadas: em Cristal do Sul os vereadores constam da entidade Prefeitura.
    if mandato:
        return "camara" if mandato == "vereador" else "prefeitura"
    return tipo_entidade(entidade)


def nomes_municipio(o):
    nomes = {comum.so_letras(o["municipio"])}
    if o["ibge"] == "4114609":
        nomes.add("MAL CDO RONDON")
    elif o["municipio"] == "Santa Rosa":
        nomes.add("STA ROSA")
    return nomes


def validar_entidades(entidades, municipio):
    publicas = {e for e in entidades if not re.search(r"\b(IPM SISTEMAS|LTDA|TESTE|TREINAMENTO|HOMOLOGACAO)\b",
                                                     comum.so_letras(e))}
    nomes = nomes_municipio(municipio)
    if entidades and not any(tipo_entidade(e) in ("camara", "prefeitura") and
                             any(re.search(r"\b" + re.escape(n) + r"\b", comum.so_letras(e)) for n in nomes)
                             for e in publicas):
        raise ValueError("nenhuma prefeitura ou Câmara identifica o município solicitado na API")
    return publicas


def vinculos(fonte, orgaos, hoje):
    """Só libera o resultado após conferir todas as páginas e o total declarado."""
    municipio = next(iter(orgaos.values()))
    linhas = {}
    vistos = set()
    total = paginas = None
    pagina = 1
    while True:
        dados = ler_pagina(fonte, pagina)
        regs = dados["registros"]
        if not isinstance(regs, list) or int(dados["paginaAtual"]) != pagina:
            raise ValueError("resposta fora da página solicitada")
        meta = int(dados["totalRegistros"]), int(dados["totalPaginas"])
        if pagina == 1:
            total, paginas = meta
        if meta != (total, paginas) or total < 0 or paginas < 0 or (not regs and total):
            raise ValueError("paginação incompleta ou alterada durante a consulta")
        for r in regs:
            entidade = r["entidade"].strip()
            k = entidade, r["matricula"]
            if k in vistos:
                raise ValueError("vínculo repetido na paginação")
            vistos.add(k)
            cargo = (r["cargo"] or r.get("funcao") or "").strip()
            mandato = comum.mandato(cargo)
            tipo = orgao_vinculo(entidade, mandato)
            nome = (r["nome"] or "").strip()
            salario = valor_base(r["salarioBase"])
            if salario is None or not nome or re.search(r"\d{3}[. ]?\d{3}[. ]?\d{3}[- ]?\d{2}", nome):
                continue
            linhas[k] = {**{c: municipio[c] for c in ("uf", "ibge", "municipio")}, "orgao": tipo,
                         "entidade": entidade, "mandato": mandato or "", "nome": nome, "cargo": cargo,
                         "salario_base": salario, "fonte": fonte, "consultado_em": hoje}
        if pagina >= paginas:
            break
        pagina += 1
        time.sleep(1.25)
    if len(vistos) != total:
        raise ValueError("total de vínculos diferente do anunciado")
    publicas = validar_entidades({entidade for entidade, _ in vistos}, municipio)
    return {k: r for k, r in linhas.items() if k[0] in publicas}


def fontes_municipio(orgaos):
    fontes = []
    for o in sorted(orgaos.values(), key=lambda o: o["orgao"] != "prefeitura"):
        u = urlsplit(o["link"])
        if u.hostname and u.hostname.endswith(".atende.net"):
            fonte = f"https://{u.hostname}{ROTA}"
            if fonte not in fontes:
                fontes.append(fonte)
    return fontes


def consultar(orgaos, hoje, tipos):
    # Os dois domínios podem reunir vínculos diferentes de servidores do mesmo órgão.
    fontes = fontes_municipio(orgaos)
    vinculos_validos, estado = {}, {}
    conferidas = []
    falhas = []
    for fonte in fontes:
        pendentes = [t for t in tipos if estado.get(t, ("",))[0] != "coletado"]
        try:
            dados = vinculos(fonte, orgaos, hoje)
        except (OSError, ValueError, KeyError, TypeError) as e:
            falhas.append(f"{fonte} ({type(e).__name__})")
            for t in pendentes:
                estado[t] = ("erro", fonte, comum.texto_do_erro(e, 170, tipo=False))
            continue
        conferidas.append(fonte)
        for (entidade, matricula), r in dados.items():
            # Os domínios da Câmara e da prefeitura costumam espelhar o cadastro inteiro.
            # A chave inclui o nome para distinguir cadastros independentes com a mesma matrícula.
            k = comum.so_letras(entidade), str(matricula), comum.so_letras(r["nome"])
            vinculos_validos.setdefault(k, r)
        for t in pendentes:
            if any(r["orgao"] == t and r["mandato"] for r in dados.values()):
                estado[t] = ("coletado", fonte, "")
            elif t not in estado or estado[t][0] != "erro":
                estado[t] = ("sem-valor", fonte, "cadastro percorrido sem eleito com salário-base para o órgão")
    registros = []
    for t in tipos:
        status, fonte, detalhe = estado.get(t, ("sem-fonte", "", "mapa sem domínio Atende.Net para o município"))
        eleitos = sum(1 for r in vinculos_validos.values() if r["orgao"] == t and r["mandato"])
        registros.append({**{c: orgaos[t][c] for c in CHAVE}, "situacao": status, "linhas": eleitos,
                          "fonte": fonte, "fontes_conferidas": " ".join(conferidas),
                          "detalhe": " / ".join(filter(None, [detalhe, *falhas])), "consultado_em": hoje})
    return registros, list(vinculos_validos.values()) if conferidas else None


def juntar_municipios(pasta):
    # Os vínculos podem ser volumosos. Só um município precisa caber na memória.
    saidas = [pasta / "salarios.csv", pasta / "servidores.csv"]
    temporarios = [p.with_suffix(".tmp") for p in saidas]
    with temporarios[0].open("w", newline="", encoding="utf-8") as fe, \
            temporarios[1].open("w", newline="", encoding="utf-8") as fs:
        eleitos, demais = (csv.DictWriter(f, fieldnames=CAMPOS) for f in (fe, fs))
        eleitos.writeheader()
        demais.writeheader()
        for municipio in sorted((pasta / "municipios").glob("*.csv")):
            for r in comum.ler_csv(municipio):
                (eleitos if r["mandato"] else demais).writerow(r)
    for tmp, destino in zip(temporarios, saidas):
        tmp.replace(destino)
    return saidas


def coletar(ufs, paralelo, municipios=None):
    if paralelo < 1:
        raise ValueError("--paralelo precisa ser positivo")
    hoje = date.today().isoformat()
    pasta = comum.PASTA_DADOS / "ipm-salario-base" / hoje
    situacoes = pasta / "estado.csv"
    grupos = defaultdict(dict)
    for o in comum.ler_csv(comum.ORGAOS):
        if o["uf"] in ufs and o["empresa"] == "ipm" and (not municipios or o["municipio"] in municipios):
            grupos[o["ibge"]][o["orgao"]] = o

    with comum.trava_gravacao(pasta, ".lock"), ThreadPoolExecutor(paralelo) as ex:
        estado = {(r["ibge"], r["orgao"]): r for r in comum.ler_csv(situacoes)}
        tarefas = {}
        for ibge, orgaos in grupos.items():
            arquivo = pasta / "municipios" / f"{ibge}.csv"
            esperadas = set(fontes_municipio(orgaos))
            if arquivo.exists() and all(
                    estado.get((ibge, t), {}).get("situacao") in ("coletado", "sem-valor")
                    and set(estado[ibge, t].get("fontes_conferidas", "").split()) == esperadas for t in orgaos):
                continue
            tarefas[ex.submit(consultar, orgaos, hoje, list(orgaos))] = arquivo, esperadas
        print(f"{len(tarefas)} municípios para consultar", flush=True)
        for tarefa in as_completed(tarefas):
            estados, dados = tarefa.result()
            arquivo, esperadas = tarefas[tarefa]
            if dados is not None:
                # Um segundo domínio pode falhar depois do primeiro. A retomada mantém
                # a fotografia completa que já existia no dia até concluir a nova leitura.
                lidas = set(estados[0]["fontes_conferidas"].split())
                if not arquivo.exists() or esperadas <= lidas:
                    comum.gravar_csv(arquivo, dados, CAMPOS)
            for e in estados:
                estado[e["ibge"], e["orgao"]] = e
                print(e["uf"], e["municipio"], e["orgao"], e["situacao"], e["linhas"], flush=True)
            comum.gravar_csv(situacoes, [estado[k] for k in sorted(estado)], ESTADO)
        arquivos = juntar_municipios(pasta)
    return [*arquivos, situacoes]
