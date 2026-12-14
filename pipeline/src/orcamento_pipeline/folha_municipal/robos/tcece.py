"""Robô da folha dos políticos municipais do Ceará na API de dados abertos do TCE-CE (SIM).

O TCE-CE recebe pelo SIM (Sistema de Informações Municipais) a folha de todos os órgãos dos 184 municípios e a
publica numa API aberta, sem login (`api-dados-abertos.tce.ce.gov.br/sim`, documentação Swagger em `/sim/`). Quatro
recursos interessam, todos por `codigo_municipio` (o código do TCE, não o do IBGE: sai de `/municipios`):

- `orgaos` (por exercício, "AAAA00"): o código, o nome e o tipo de cada órgão; tipo "02" é a Câmara Municipal.
- `agentes_publicos_municipais` (cadastro, por exercício e `data_referencia_doc` "AAAAMM"): uma linha por vínculo,
  com nome, cargo (`nm_tipo_cargo`), CBO, tipo de vínculo ("L" = eletivo) e o número do ato de posse. Em janeiro vem
  o cadastro inteiro; nos outros meses, só quem entrou ou mudou. O robô junta os meses do ano.
- `folhas_pagamentos` (por mês): quais órgãos mandaram folha no mês. É pequeno e diz se o mês já foi publicado.
- `agentes_publicos_folha` (por órgão e mês): uma linha por vínculo e item da folha (subsídio, INSS, IRRF...), com o
  valor; o tipo de folha diz se é a mensal ("AN"), a complementar ("AC") ou o 13º ("AD").
- `itens_remuneratorios`: a tabela de itens do município (descrição; R = provento, D = desconto). Em alguns
  municípios ela está velha; o que vale é a classificação de cada linha da folha (O, E ou vazio = desconto).

As duas partes (cadastro e folha) se ligam pelo campo `cpf_agente`/`cpf_servidor`, que no TCE-CE é um código (não
passa no dígito verificador do CPF), mais o tipo de vínculo e o ato de posse (a mesma pessoa pode ter dois vínculos,
ex.: vereadora que também é servidora). O robô troca esse código por um resumo com sal aleatório assim que lê a
linha e não o grava em lugar nenhum; também não lê PIS nem matrícula.

Quem é eleito: o cargo (`nm_tipo_cargo`) pelo `comum.mandato` ("PREFEITO MUNICIPAL", "VICE - PREFEITO", "VEREADOR
PRESIDENTE"). Há municípios que mandam o cargo como "PADRÃO" (Maranguape, Câmara): aí vale o CBO (111250 prefeito,
111255 vice-prefeito, 111120 vereador), só para o vínculo eletivo ("L"). Pensionista de ex-prefeito fica de fora.
Vereadores saem só dos órgãos de Câmara; prefeito e vice, só dos outros.

Valores: bruto = proventos orçamentários (O) da folha mensal (AN), sem 13º, férias, rescisão e diárias, que vão
para `situacao` com a folha complementar (AC) e o 13º (AD). Líquido = proventos − descontos da folha mensal, só
quando o mês não tem nada à parte nem item extraorçamentário.

Gentileza com o servidor: uma chamada por vez em cada órgão, com pausa; o cadastro do município é lido uma vez por
execução e serve à prefeitura e à Câmara.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento, so_letras

EMPRESAS = ("tcece",)
EMPRESA = "tcece"
BASE = "https://api-dados-abertos.tce.ce.gov.br/sim"
PAGINA = 1000   # máximo por chamada ($count)
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
CBO = {"111250": "prefeito", "111255": "vice-prefeito", "111120": "vereador"}
CARGO_DO_CBO = {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO", "vereador": "VEREADOR"}
VINCULO_ELETIVO = "L"
# Cargo sem informação: vale o CBO.
_GENERICO = re.compile(r"^(PADRAO|AGENTE POLITICO|ELETIVO|)$")
# Itens fora do mês comum.
_FORA = re.compile(r"\b13\b|13\s*[ºO°§]|DECIMO|FERIAS|RESCIS|DIARIA")
TIPOS_FOLHA = {"AC": "folha complementar", "AD": "13º", "AN": "folha mensal"}
# Só estes campos são lidos de cada linha (o código da pessoa vira `pessoa`, um resumo com sal).
CAMPOS_CADASTRO = ("codigo_orgao", "codigo_vinculo", "codigo_ingresso", "numero_expediente_nomeacao",
                   "codigo_ocupacao_cbo", "tipo_cargo", "nm_tipo_cargo", "nome_servidor", "data_referencia_doc")
CAMPOS_FOLHA = ("codigo_orgao", "data_competencia_folha", "tipo_folha", "codigo_vinculo",
                "numero_expediente_nomeacao", "codigo_item", "valor_item", "tipo_classificacao")

_SAL = secrets.token_bytes(16)
_trava = threading.Lock()
_travas: dict[tuple, threading.Lock] = {}
_cache: dict[tuple, object] = {}


def pessoa(codigo: str) -> str:
    """O código da pessoa no TCE-CE vira um resumo com sal desta execução: só serve para juntar cadastro e folha."""
    return hashlib.blake2b((codigo or "").strip().encode(), key=_SAL, digest_size=8).hexdigest()


def _txt(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def url(recurso: str, **params) -> str:
    return f"{BASE}/{recurso}?{urllib.parse.urlencode(params)}"


def _pedir(http: Http, recurso: str, **params) -> list[dict]:
    """Todas as linhas (página a página) de um recurso."""
    out: list[dict] = []
    inicio = 0
    while True:
        u = url(recurso, **params, **({"$start_index": inicio} if inicio else {}))
        status, corpo = http.chamar(u)
        if status != 200:
            raise RuntimeError(f"TCE-CE respondeu {status} em {recurso}: {corpo[:200]!r}")
        d = json.loads(corpo)
        if d.get("__errors__"):
            raise RuntimeError(f"TCE-CE recusou {recurso}: {d['__errors__']}"[:300])
        pag = d.get("elements") or []
        out += pag
        if len(pag) < PAGINA:
            return out
        inicio += PAGINA


def _uma_vez(chave: tuple, fazer):
    """Calcula `fazer()` uma vez por execução para a chave (as threads da prefeitura e da Câmara esperam a outra)."""
    with _trava:
        if chave in _cache:
            return _cache[chave]
        t = _travas.setdefault(chave, threading.Lock())
    with t:
        with _trava:
            if chave in _cache:
                return _cache[chave]
        v = fazer()
        with _trava:
            _cache[chave] = v
        return v


def codigo_municipio(http: Http, ibge: str) -> str | None:
    tabela = _uma_vez(("municipios",), lambda: {_txt(m.get("codigo_municipio_ibge")): m["codigo_municipio"]
                                                 for m in _pedir(http, "municipios")})
    return tabela.get(_txt(ibge))


def orgaos(http: Http, mun: str, ano: int) -> dict[str, dict]:
    """{codigo_orgao: {"nome", "camara"}} do exercício."""
    def fazer():
        return {o["codigo_orgao"]: {"nome": _txt(o.get("nome_orgao")),
                                    "camara": o.get("codigo_tipo_unidade") == "02"
                                    or "CAMARA MUNICIPAL" in so_letras(o.get("nome_orgao"))}
                for o in _pedir(http, "orgaos", codigo_municipio=mun, exercicio_orcamento=ano * 100)}
    return _uma_vez(("orgaos", mun, ano), fazer)


def itens(http: Http, mun: str) -> dict[int, tuple[str, str, str]]:
    """{codigo_item: (tipo R/D, classificação O/E, descrição)}."""
    return _uma_vez(("itens", mun), lambda: {
        x["codigo_item"]: (_txt(x.get("tipo_item")), _txt(x.get("tipo_classificacao")), _txt(x.get("descricao_item")))
        for x in _pedir(http, "itens_remuneratorios", codigo_municipio=mun)})


def classificar(c: dict) -> tuple[str | None, str]:
    """(mandato, cargo) de uma linha do cadastro."""
    if c.get("codigo_vinculo") == "P":   # pensionista
        return None, ""
    nm = _txt(c.get("nm_tipo_cargo"))
    m = mandato(nm)
    if m:
        return m, nm
    if not _GENERICO.match(so_letras(nm)) or c.get("codigo_vinculo") != VINCULO_ELETIVO:
        return None, ""
    m = CBO.get(_txt(c.get("codigo_ocupacao_cbo")))
    return (m, CARGO_DO_CBO[m]) if m else (None, "")


def _so(x: dict, campos: tuple[str, ...], codigo: str) -> dict:
    d = {k: x.get(k) for k in campos}
    d["pessoa"] = pessoa(x.get(codigo))
    return d


def cadastro(http: Http, mun: str, ano: int, ate_mes: int) -> dict[tuple, dict]:
    """Os eleitos do cadastro do ano (meses 1 a `ate_mes`): {(pessoa, vínculo, ato): {nome, cargo, mandato, orgao}}.

    Linhas de meses posteriores substituem as anteriores (mudança de cargo, ex.: vereador que vira presidente)."""
    def fazer():
        out: dict[tuple, dict] = {}
        for mes in range(1, ate_mes + 1):
            for x in _pedir(http, "agentes_publicos_municipais", codigo_municipio=mun,
                            exercicio_orcamento=ano * 100, data_referencia_doc=ano * 100 + mes):
                c = _so(x, CAMPOS_CADASTRO, "cpf_servidor")
                m, cargo = classificar(c)
                if not m:
                    continue
                k = (c["pessoa"], _txt(c["codigo_vinculo"]), _txt(c["numero_expediente_nomeacao"]))
                out[k] = {"nome": _txt(c["nome_servidor"]), "cargo": cargo, "mandato": m,
                          "orgao": c["codigo_orgao"], "cbo": not mandato(_txt(c.get("nm_tipo_cargo")))}
        return out
    return _uma_vez(("cadastro", mun, ano, ate_mes), fazer)


def meses_publicados(http: Http, mun: str, ano: int, mes: int) -> set[str]:
    """Os órgãos que mandaram folha no mês."""
    return _uma_vez(("folhas", mun, ano, mes), lambda: {
        f["codigo_orgao"] for f in _pedir(http, "folhas_pagamentos", codigo_municipio=mun,
                                          exercicio_orcamento=ano * 100, data_referencia_doc=ano * 100 + mes)})


def folha(http: Http, mun: str, ano: int, mes: int, orgao: str) -> list[dict]:
    return _uma_vez(("folha", mun, ano, mes, orgao), lambda: [
        _so(x, CAMPOS_FOLHA, "cpf_agente") for x in _pedir(
            http, "agentes_publicos_folha", codigo_municipio=mun, exercicio_orcamento=ano * 100,
            codigo_orgao=orgao, data_referencia_doc=ano * 100 + mes)])


def link_folha(mun: str, ano: int, mes: int, orgao: str) -> str:
    return url("agentes_publicos_folha", codigo_municipio=mun, exercicio_orcamento=ano * 100, codigo_orgao=orgao,
               data_referencia_doc=ano * 100 + mes)


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _item(x: dict, tabela: dict) -> tuple[str, str]:
    """(natureza, descrição) de uma linha da folha: natureza "O" (provento orçamentário), "E" (extraorçamentário) ou
    "D" (desconto).

    Vale a classificação da própria linha (O, E ou vazio = desconto): a tabela de itens de alguns municípios está
    velha e chama de desconto o código que hoje é o subsídio (Farias Brito: 1103 "FARMACIA GENTIL" = R$ 22.525,27 do
    prefeito). A descrição da tabela só é usada quando a natureza dela bate com a da linha."""
    cls = _txt(x.get("tipo_classificacao"))
    tipo, cls_item, descr = tabela.get(x["codigo_item"], ("", "", ""))
    natureza = cls if cls in ("O", "E") else "D"
    if x.get("tipo_classificacao") is None and tipo:   # linha sem classificação: fica a da tabela
        natureza = cls_item if tipo == "R" and cls_item in ("O", "E") else "D"
    if (tipo == "R") != (natureza != "D"):
        descr = ""
    return natureza, descr or f"item {x['codigo_item']}"


def valores(linhas: list[dict], tabela: dict) -> tuple[float | None, float | None, str]:
    """(bruto, líquido, observação) de uma pessoa num mês, a partir das linhas da folha (todos os tipos)."""
    comum = desc = 0.0
    fora: dict[str, float] = {}
    extra = False
    tem_mensal = False
    for x in linhas:
        natureza, descr = _item(x, tabela)
        v = float(x.get("valor_item") or 0)
        tf = _txt(x.get("tipo_folha"))
        if tf != "AN":
            if natureza == "O":
                rot = TIPOS_FOLHA.get(tf, f"folha {tf}")
                fora[rot] = fora.get(rot, 0.0) + v
            continue
        tem_mensal = True
        if natureza == "D":
            desc += v
        elif natureza == "E":
            extra = True
        elif _FORA.search(sem_acento(descr)):
            fora[descr] = fora.get(descr, 0.0) + v
        else:
            comum += v
    if not tem_mensal or not comum:
        return None, None, ""
    obs = "; ".join(f"{k} {_brl(v)}" for k, v in sorted(fora.items()) if v)
    liquido = round(comum - desc, 2) if not fora and not extra else None
    return round(comum, 2), liquido, (f"fora do bruto: {obs}" if obs else "")


def coletar(orgao: dict, meses: int, hoje: date | None = None, http: Http | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    http = http or Http(pausa=1.0, tentativas=3, tempo=180)
    quero = DO_ORGAO[orgao["orgao"]]
    camara = orgao["orgao"] == "camara"
    mun = codigo_municipio(http, orgao.get("ibge") or "")
    if not mun:
        raise SemConsulta(f"{orgao['municipio']} não está na tabela de municípios do TCE-CE")
    tabela = itens(http, mun)

    out: list[Linha] = []
    competencias: list[str] = []
    cargos: set[str] = set()
    vazios = 0
    publicou = False
    n = hoje.year * 12 + hoje.month - 1
    while len(competencias) < meses and vazios < 6 and n >= hoje.year * 12 - 36:
        ano, mes = divmod(n, 12)
        mes += 1
        n -= 1
        publicados = meses_publicados(http, mun, ano, mes)
        if not publicados:
            if not competencias:
                continue   # o mês corrente e os últimos ainda não chegaram ao tribunal
            vazios += 1
            continue
        publicou = True
        donos = orgaos(http, mun, ano)
        eleitos = {k: c for k, c in cadastro(http, mun, ano, 12 if ano < hoje.year else hoje.month).items()
                   if c["mandato"] in quero and (donos.get(c["orgao"]) or {}).get("camara", False) == camara}
        if not eleitos:
            vazios += 1
            continue
        por_vinculo = {}
        for (p, v, ato) in eleitos:
            por_vinculo.setdefault((p, v), []).append((p, v, ato))
        alvo = sorted({c["orgao"] for c in eleitos.values()} & publicados)
        # (nome, cargo, mandato) -> (linhas da folha, órgão)
        juntos: dict[tuple, tuple[list[dict], str]] = {}
        for org in alvo:
            for x in folha(http, mun, ano, mes, org):
                if not _txt(x.get("tipo_folha")).startswith("A"):   # inativos e pensionistas
                    continue
                k = (x["pessoa"], _txt(x["codigo_vinculo"]), _txt(x["numero_expediente_nomeacao"]))
                if k not in eleitos:
                    alt = por_vinculo.get(k[:2]) or []
                    if len(alt) != 1:
                        continue
                    k = alt[0]
                c = eleitos[k]
                juntos.setdefault((c["nome"], c["cargo"], c["mandato"], c["cbo"]), ([], org))[0].append(x)
        linhas_mes = []
        for (nome, cargo, m, pelo_cbo), (xs, org) in sorted(juntos.items()):
            bruto, liquido, obs = valores(xs, tabela)
            if bruto is None:
                continue
            situacao = "; ".join(s for s in ("Eletivo", "cargo pelo CBO" if pelo_cbo else "", obs) if s)
            linhas_mes.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao=situacao,
                fonte=link_folha(mun, ano, mes, org), coletado_em=hoje.isoformat()))
            cargos.add(cargo)
        if linhas_mes:
            out += linhas_mes
            competencias.append(f"{ano}-{mes:02d}")
            vazios = 0
        else:
            vazios += 1
    consulta = f"TCE-CE, API de dados abertos do SIM (município {mun}): cadastro de agentes públicos + folha por item"
    if not publicou:
        raise SemConsulta(f"o TCE-CE (SIM) não tem folha publicada de {orgao['municipio']} nos últimos meses")
    if not out:   # há folha, mas sem prefeito/vice/vereador com valor: fica "sem-eleitos"
        return [], {"consulta": consulta}
    return out, {"consulta": consulta,
                 "ultimo_mes": competencias[0], "meses_publicados": len(competencias),
                 "cargos": "; ".join(sorted(cargos))}
