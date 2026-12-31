"""Monitor do Congresso: o que a Câmara, o Senado e o Congresso vão votar nos próximos dias e o que votaram.

    uv run agenda-congresso                      # agenda de hoje a +14 dias, votações dos últimos 3 dias
    uv run agenda-congresso --hoje 2026-12-10    # roda como se fosse esse dia
    uv run agenda-congresso --dias 7 --dias-atras 5

Fontes (APIs abertas, sem chave):
- Câmara, dadosabertos.camara.leg.br/api/v2: /eventos (sessões e reuniões, com `situacao`), /eventos/{id}/pauta,
  /votacoes (placar no texto da `descricao`), /proposicoes (situação, `uriPropPrincipal` quando apensada) e
  /proposicoes/{id}/tramitacoes (os despachos de apensação).
- Senado, legis.senado.leg.br/dadosabertos: /plenario/agenda/mes (sessões do Senado e do Congresso, com as matérias
  quando a pauta sai), /votacao (votações nominais, com o voto de cada senador) e /processo (situação da matéria).

O desenho, o que cada API dá e não dá, as falhas vistas e o fluxo até os rascunhos: docs/monitor-congresso.md.

Matérias acompanhadas: pipeline/referencia/congresso-acompanhar.json. Itens podem entrar fora da pauta: o coletor
segue as apensações (uma PEC apensada a outra que já está na pauta) e marca votação de matéria que não estava na pauta.

Saída: data/congresso/agenda-congresso.json (a rodada anterior fica em agenda-congresso.anterior.json, e o que mudou
entre as duas vai em `novidades`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from . import cidades as c
from .fontes import CONTEXTO_TLS, USER_AGENT

CAMARA = "https://dadosabertos.camara.leg.br/api/v2"
SENADO = "https://legis.senado.leg.br/dadosabertos"
ACOMPANHAR = c.RAIZ / "pipeline" / "referencia" / "congresso-acompanhar.json"
SAIDA = c.RAIZ / "data" / "congresso" / "agenda-congresso.json"

# Órgãos da Câmara cujas votações entram mesmo quando a matéria não mexe com dinheiro.
PLENARIOS = {"PLEN", "CN"}


# ---------------------------------------------------------------- o que mexe com dinheiro público

def _sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn").lower()


# Tema → padrões no texto da ementa, sem acento e em minúsculas.
TEMAS: dict[str, list[str]] = {
    "orcamento": [r"diretrizes orcamentarias", r"diretrizes para a elaboracao", r"lei orcamentaria",
                  r"estima a receita e fixa a despesa", r"plano plurianual", r"\borcamento (fiscal|da seguridade|de investimento)"],
    "credito": [r"credito (suplementar|especial|extraordinario)"],
    "tributo": [r"tribut", r"\bimposto", r"contribuicao (social|de intervencao|previdenciaria)", r"\bcide\b", r"aliquota",
                r"isencao", r"\bisenc", r"incentivos? fisca", r"beneficios? fisca", r"renuncia de receita", r"simples nacional",
                r"base de calculo", r"\b(iof|ipi|icms|iss|ibs|cbs|irpf|irpj|csll|pis|cofins)\b"],
    "emendas": [r"emendas? parlamentar", r"emendas? individua", r"emendas? de bancada", r"transferencias? especia"],
    "regra_fiscal": [r"divida publica", r"precatori", r"regime fiscal", r"lei complementar n[o.º]* ?200", r"responsabilidade fiscal",
                     r"despesas? primaria", r"limite (de|para o) (gasto|despesa)", r"contencao de despesas", r"meta fiscal",
                     r"governanca fiscal"],
    "pessoal": [r"\bcria(cao)? .{0,40}\bcargos\b", r"reajuste", r"remuneracao", r"vencimentos", r"\bsubsidio", r"piso salarial"],
    "beneficios": [r"previdencia", r"seguridade social", r"beneficio de prestacao continuada", r"\bbpc\b", r"salario minimo",
                   r"aposentadoria", r"bolsa familia"],
    "fundos": [r"\bfundo(s)? (de|do|da|constituciona)", r"\bfundeb\b", r"fundo de participacao"],
}
# Tipo de matéria que, sozinho, já é orçamento: PLN é projeto de lei do Congresso (LDO, LOA, PPA e créditos).
SIGLAS_DE_DINHEIRO = {"PLN": "orcamento"}


def temas(sigla: str, ementa: str) -> list[str]:
    """Os temas de dinheiro público de uma matéria, pela sigla e pela ementa. Lista vazia quando não mexe com dinheiro."""
    t = _sem_acento(ementa)
    achados = [nome for nome, padroes in TEMAS.items() if any(re.search(p, t) for p in padroes)]
    if (sigla or "").upper() in SIGLAS_DE_DINHEIRO and SIGLAS_DE_DINHEIRO[sigla.upper()] not in achados:
        achados.insert(0, SIGLAS_DE_DINHEIRO[sigla.upper()])
    return achados


# ---------------------------------------------------------------- textos: placar, matérias citadas

_PLACAR = re.compile(r"Sim:\s*(\d+)\s*;\s*N[ãa]o:\s*(\d+)(?:\s*;\s*Absten[çc][ãa]o:\s*(\d+))?(?:\s*;\s*Presidente:\s*(\d+))?"
                     r"(?:\s*;\s*Total:\s*(\d+))?", re.I)


def placar_do_texto(texto: str) -> dict | None:
    """O placar escrito no texto ("Sim: 361; Não: 122; Abstenção: 2; Total: 485"). A última ocorrência vale."""
    achados = list(_PLACAR.finditer(texto or ""))
    if not achados:
        return None
    m = achados[-1]
    sim, nao, abst, pres, total = (int(x) if x else None for x in m.groups())
    p = {"sim": sim, "nao": nao, "abstencao": abst or 0}
    if total is not None:
        p["total"] = total
    return p


def placar_dos_votos(votos: list[dict], campo: str) -> dict:
    """Conta os votos nominais. Presidente, ausentes e licenciados ficam fora de sim/não/abstenção."""
    cont: dict[str, int] = {}
    for v in votos:
        k = (v.get(campo) or "").strip()
        cont[k] = cont.get(k, 0) + 1
    sim, nao, abst = cont.get("Sim", 0), cont.get("Não", 0), cont.get("Abstenção", 0)
    outros = {k: n for k, n in cont.items() if k not in ("Sim", "Não", "Abstenção")}
    return {"sim": sim, "nao": nao, "abstencao": abst, "outros": outros}


_NOMES = {
    "proposta de emenda a constituicao": "PEC", "projeto de lei complementar": "PLP", "projeto de lei do congresso nacional": "PLN",
    "projeto de lei": "PL", "medida provisoria": "MPV", "projeto de decreto legislativo": "PDL", "projeto de resolucao": "PRC",
}
_CITACAO = re.compile(
    r"\b(PEC|PLP|PLN|PL|MPV|PDL|PRC|" + "|".join(_NOMES) + r")\s*(?:n[º°o.]*\s*)?-?\s*(\d[\d.]*)\s*/\s*(\d{4})", re.I)


def materias_citadas(texto: str) -> list[str]:
    """As matérias citadas num despacho ("Apense-se a Proposta de Emenda à Constituição n. 26/2026 à ..." → PEC 26/2026)."""
    t = _sem_acento(texto)
    saida = []
    for m in _CITACAO.finditer(t):
        tipo = _NOMES.get(m.group(1).lower(), m.group(1).upper())
        nome = f"{tipo} {int(m.group(2).replace('.', ''))}/{m.group(3)}"
        if nome not in saida:
            saida.append(nome)
    return saida


def apensacoes(tramitacoes: list[dict], propria: str) -> list[dict]:
    """Despachos de apensação nas tramitações de uma matéria: quem foi apensado a ela (ou ela a quem)."""
    saida, vistos = [], set()
    for t in tramitacoes:
        desp = t.get("despacho") or ""
        if "apense" not in _sem_acento(desp):
            continue
        for outra in materias_citadas(desp):
            if outra != propria and outra not in vistos:
                vistos.add(outra)
                saida.append({"materia": outra, "em": t.get("dataHora"), "despacho": desp.strip()[:300]})
    return saida


def separar_materia(nome: str) -> tuple[str, int, int]:
    """'PEC 26/2026' → ('PEC', 26, 2026)."""
    m = re.fullmatch(r"\s*([A-Za-z]+)\s*(\d+)\s*/\s*(\d{4})\s*", nome)
    if not m:
        raise ValueError(f"matéria fora do formato 'SIGLA N/AAAA': {nome!r}")
    return m.group(1).upper(), int(m.group(2)), int(m.group(3))


# ---------------------------------------------------------------- acesso às APIs

class Coletor:
    """Faz as chamadas, guarda o que já buscou na rodada e anota as falhas sem parar."""

    def __init__(self, espera: float = 2.0):
        self.espera = espera
        self.falhas: list[str] = []
        self._cache: dict[str, object] = {}

    def json(self, url: str, tentativas: int = 3):
        if url in self._cache:
            return self._cache[url]
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        erro = None
        for i in range(tentativas):
            try:
                with urllib.request.urlopen(req, timeout=90, context=CONTEXTO_TLS) as r:
                    dado = json.loads(r.read().decode("utf-8"))
                self._cache[url] = dado
                return dado
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
                erro = e
                if isinstance(e, urllib.error.HTTPError) and e.code in (400, 404):
                    break
                time.sleep(self.espera * (i + 1))
        self.falhas.append(f"{url}: {erro}")
        self._cache[url] = None
        return None

    def camara(self, caminho: str, **params) -> list | dict | None:
        """Uma consulta à Câmara; listas paginadas vêm inteiras (segue o link 'next')."""
        url = f"{CAMARA}/{caminho}" + (("?" + urllib.parse.urlencode(params)) if params else "")
        d = self.json(url)
        if d is None:
            return None
        dados = d.get("dados")
        if not isinstance(dados, list):
            return dados
        saida = list(dados)
        prox = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        while prox:
            d = self.json(prox)
            if not d:
                break
            saida += d.get("dados", [])
            prox = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        return saida

    def senado(self, caminho: str, **params):
        url = f"{SENADO}/{caminho}.json" + (("?" + urllib.parse.urlencode(params)) if params else "")
        return self.json(url)


def _lista(x) -> list:
    return x if isinstance(x, list) else ([x] if x else [])


def _paralelo(func, itens, n: int = 6) -> list:
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(func, itens))


# ---------------------------------------------------------------- Câmara

def link_camara_proposicao(pid) -> str:
    return f"https://www.camara.leg.br/proposicoesWeb/fichadetramitacao?idProposicao={pid}"


def link_camara_evento(eid) -> str:
    return f"https://www.camara.leg.br/evento-legislativo/{eid}"


def _nome_prop(p: dict) -> str:
    return f"{p.get('siglaTipo')} {p.get('numero')}/{p.get('ano')}"


def item_de_pauta_camara(i: dict) -> dict:
    """Um item da pauta da Câmara. Quando o item é um parecer (PEP, PRLP...), a matéria de fato vem na relacionada."""
    p = i.get("proposicao_") or {}
    rel = i.get("proposicaoRelacionada_") or {}
    alvo = rel if rel.get("id") and p.get("siglaTipo") in ("PEP", "PRLP", "PRL", "EMP", "SBT") else p
    ementa = alvo.get("ementa") or p.get("ementa") or ""
    return {
        "materia": _nome_prop(alvo), "id": alvo.get("id"), "ordem": i.get("ordem"),
        "fase": (i.get("topico") or "").strip() or None, "regime": (i.get("regime") or "").strip() or None,
        "ementa": ementa.strip(), "temas": temas(alvo.get("siglaTipo"), ementa), "link": link_camara_proposicao(alvo.get("id")),
        **({"parecer": _nome_prop(p)} if alvo is rel else {}),
    }


def sessoes_camara(col: Coletor, de: date, ate: date, hoje: date) -> list[dict]:
    """Sessões e reuniões deliberativas da Câmara (e do Congresso, que ela também lista) na janela, com a pauta."""
    eventos = col.camara("eventos", dataInicio=de.isoformat(), dataFim=ate.isoformat(), itens=100,
                         ordem="ASC", ordenarPor="dataHoraInicio") or []
    delib = [e for e in eventos if "deliberativa" in _sem_acento(e.get("descricaoTipo")) and "nao deliberativa" not in _sem_acento(e.get("descricaoTipo"))]
    # Dos dias passados basta o Plenário (para saber se uma votação estava na pauta); das comissões, só o que vem.
    delib = [e for e in delib if e["dataHoraInicio"][:10] >= hoje.isoformat()
             or (e.get("orgaos") or [{}])[0].get("sigla") in PLENARIOS]

    def montar(e: dict) -> dict:
        orgao = (e.get("orgaos") or [{}])[0]
        pauta = col.camara(f"eventos/{e['id']}/pauta") or []
        itens = [item_de_pauta_camara(i) for i in pauta]
        return {
            "casa": "Congresso" if orgao.get("sigla") == "CN" else "Câmara", "fonte": "camara", "id": e["id"],
            "data": e["dataHoraInicio"][:10], "hora": e["dataHoraInicio"][11:16], "orgao": orgao.get("sigla"),
            "orgao_nome": orgao.get("nome"), "tipo": e.get("descricaoTipo"), "situacao": e.get("situacao"),
            "descricao": re.sub(r"<[^>]+>|\s+", " ", e.get("descricao") or "").strip()[:200],
            "pauta_divulgada": bool(itens), "link": link_camara_evento(e["id"]), "itens": itens,
        }

    sessoes = _paralelo(montar, delib)
    # Apensações recentes nos itens do Plenário, de hoje em diante: é por aí que uma matéria entra sem aparecer na pauta.
    desde = (hoje - timedelta(days=5)).isoformat()
    alvos = [it for s in sessoes if s["orgao"] == "PLEN" and s["data"] >= hoje.isoformat() for it in s["itens"] if it["id"]]

    def apensos(it):
        tram = col.camara(f"proposicoes/{it['id']}/tramitacoes", dataInicio=desde) or []
        return apensacoes(tram, it["materia"])

    for it, ap in zip(alvos, _paralelo(apensos, alvos)):
        if ap:
            it["apensacoes_recentes"] = ap
    return sessoes


def proposicao_camara(col: Coletor, pid) -> dict | None:
    return col.camara(f"proposicoes/{pid}")


def votacoes_camara(col: Coletor, de: date, ate: date, pautas: dict, acompanhadas_ids: set) -> list[dict]:
    """Votações da Câmara na janela. A API devolve vazio quando dataInicio == dataFim: o fim vai um dia adiante."""
    brutas = col.camara("votacoes", dataInicio=de.isoformat(), dataFim=(ate + timedelta(days=1)).isoformat(), itens=100,
                        ordem="ASC", ordenarPor="dataHoraRegistro") or []
    brutas = [v for v in brutas if v.get("data", "") <= ate.isoformat()]
    pids = sorted({v["id"].split("-")[0] for v in brutas})
    props = dict(zip(pids, _paralelo(lambda p: proposicao_camara(col, p), pids)))
    saida = []
    for v in brutas:
        pid = v["id"].split("-")[0]
        p = props.get(pid) or {}
        ementa = p.get("ementa") or ""
        tm = temas(p.get("siglaTipo"), ementa)
        acomp = int(pid) in acompanhadas_ids
        if v.get("siglaOrgao") not in PLENARIOS and not tm and not acomp:
            continue
        eid = int(v["uriEvento"].rsplit("/", 1)[-1]) if v.get("uriEvento") else None
        principal = (p.get("uriPropPrincipal") or "").rsplit("/", 1)[-1] or None
        na_pauta = None
        if eid in pautas:
            ids = pautas[eid]
            na_pauta = int(pid) in ids or (principal is not None and int(principal) in ids)
        placar = placar_do_texto(v.get("descricao"))
        saida.append({
            "casa": "Câmara", "id": v["id"], "data": v.get("data"), "hora": (v.get("dataHoraRegistro") or "")[11:16],
            "orgao": v.get("siglaOrgao"), "materia": v.get("proposicaoObjeto") or (_nome_prop(p) if p else None),
            "materia_id": int(pid), "ementa": ementa.strip(), "descricao": (v.get("descricao") or "").strip(),
            "aprovada": {1: True, 0: False}.get(v.get("aprovacao")), "placar": placar, "nominal": placar is not None,
            "temas": tm, "acompanhada": acomp, "evento": eid,
            "fora_da_pauta": None if na_pauta is None else not na_pauta,
            "link": link_camara_evento(eid) if eid else link_camara_proposicao(pid),
            "link_materia": link_camara_proposicao(pid), "link_api": v.get("uri"),
        })
    return saida


def acompanhar_camara(col: Coletor, materia: str) -> dict | None:
    sigla, num, ano = separar_materia(materia)
    achadas = col.camara("proposicoes", siglaTipo=sigla, numero=num, ano=ano) or []
    if not achadas:
        return None
    pid = achadas[0]["id"]
    p = proposicao_camara(col, pid) or {}
    st = p.get("statusProposicao") or {}
    r = {
        "id": pid, "link": link_camara_proposicao(pid), "situacao": st.get("descricaoSituacao"),
        "ultimo_andamento": {"data": st.get("dataHora"), "orgao": st.get("siglaOrgao"),
                             "texto": (st.get("despacho") or st.get("descricaoTramitacao") or "").strip()},
    }
    if p.get("uriPropPrincipal"):
        prid = int(p["uriPropPrincipal"].rsplit("/", 1)[-1])
        pr = proposicao_camara(col, prid) or {}
        r["apensada_a"] = {"materia": _nome_prop(pr) if pr else None, "id": prid, "link": link_camara_proposicao(prid)}
    vots = col.camara(f"proposicoes/{pid}/votacoes") or []
    r["votacoes"] = [{
        "id": v["id"], "data": v.get("data"), "orgao": v.get("siglaOrgao"), "descricao": (v.get("descricao") or "").strip(),
        "aprovada": {1: True, 0: False}.get(v.get("aprovacao")), "placar": placar_do_texto(v.get("descricao")),
    } for v in sorted(vots, key=lambda v: v.get("dataHoraRegistro") or "")]
    return r


# ---------------------------------------------------------------- Senado e Congresso

def link_senado_materia(codigo) -> str:
    return f"https://www25.senado.leg.br/web/atividade/materias/-/materia/{codigo}"


def link_senado_sessao(codigo) -> str:
    return f"https://www25.senado.leg.br/web/atividade/sessao-plenaria/-/pauta/{codigo}"


def _meses(de: date, ate: date) -> list[str]:
    meses, d = [], de.replace(day=1)
    while d <= ate:
        meses.append(d.strftime("%Y%m01"))
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return meses


def sessoes_senado(col: Coletor, de: date, ate: date) -> list[dict]:
    """Sessões do Plenário do Senado e do Congresso (sessão conjunta) na janela, pela agenda do mês."""
    saida = []
    for mes in _meses(de, ate):
        d = col.senado(f"plenario/agenda/mes/{mes}") or {}
        for s in _lista(((d.get("AgendaPlenario") or {}).get("Sessoes") or {}).get("Sessao")):
            if not (de.isoformat() <= s.get("Data", "") <= ate.isoformat()):
                continue
            tipo = (s.get("TipoSessao") or "").strip()
            materias = _lista((s.get("Materias") or {}).get("Materia"))
            if "DELIBERATIVA" not in tipo.upper() and "CONJUNTA" not in tipo.upper() and not materias:
                continue
            if "NÃO DELIBERATIVA" in tipo.upper() and not materias:
                continue
            itens = []
            for m in materias:
                ementa = (m.get("Ementa") or "").strip()
                itens.append({
                    "materia": (m.get("DescricaoIdentificacaoMateria") or "").strip(), "codigo": int(m["CodigoMateria"]),
                    "ordem": int(m["SequenciaOrdem"]) if str(m.get("SequenciaOrdem", "")).isdigit() else None,
                    "fase": (m.get("DescricaoTipoPauta") or "").strip() or None, "ementa": ementa,
                    "temas": temas(m.get("SiglaMateria"), ementa), "link": link_senado_materia(m["CodigoMateria"]),
                })
            saida.append({
                "casa": "Congresso" if s.get("Casa") == "CN" else "Senado", "fonte": "senado", "id": int(s["CodigoSessao"]),
                "data": s["Data"], "hora": (s.get("Hora") or "").strip(), "orgao": "PLEN", "tipo": tipo.title(),
                "situacao": s.get("SituacaoSessao"), "pauta_confirmada": s.get("PautaConfirmada") == "Sim",
                "pauta_divulgada": bool(itens), "link": link_senado_sessao(s["CodigoSessao"]), "itens": itens,
            })
    return saida


def votacao_senado(v: dict) -> dict:
    votos = v.get("votos") or []
    placar = placar_dos_votos(votos, "siglaVotoParlamentar") if votos else None
    informe = ((v.get("informeLegislativo") or {}).get("texto") or "").strip()
    if placar is None:  # votação secreta ou sem a lista: o placar do informe
        placar = placar_do_texto(informe)
    ementa = (v.get("ementa") or "").strip()
    return {
        "casa": "Senado" if v.get("casaSessao") != "CN" else "Congresso", "id": v.get("codigoSessaoVotacao"),
        "data": v.get("dataSessao"), "hora": None, "orgao": "PLEN", "materia": v.get("identificacao"),
        "materia_id": v.get("codigoMateria"), "ementa": ementa, "descricao": (v.get("descricaoVotacao") or "").strip(),
        "aprovada": {"A": True, "R": False}.get(v.get("resultadoVotacao")), "placar": placar, "nominal": bool(votos),
        "secreta": v.get("votacaoSecreta") == "S", "temas": temas(v.get("sigla"), ementa), "informe": informe[:600] or None,
        "sessao": v.get("codigoSessao"), "link": link_senado_materia(v.get("codigoMateria")),
        "link_materia": link_senado_materia(v.get("codigoMateria")),
    }


def votacoes_senado(col: Coletor, de: date, ate: date) -> list[dict]:
    """Votações nominais do Senado na janela (as simbólicas não vêm nesta API)."""
    brutas = col.senado("votacao", dataInicio=de.isoformat(), dataFim=ate.isoformat()) or []
    return [votacao_senado(v) for v in brutas]


def acompanhar_senado(col: Coletor, materia: str) -> dict | None:
    sigla, num, ano = separar_materia(materia)
    achadas = col.senado("processo", sigla=sigla, numero=num, ano=ano) or []
    achadas = [a for a in achadas if (a.get("identificacao") or "").replace(" ", "") == f"{sigla}{num}/{ano}"] or achadas
    if not achadas:
        return None
    a = achadas[0]
    cod = a.get("codigoMateria")
    vots = col.senado("votacao", codigoMateria=cod) or []
    return {
        "codigo": cod, "link": link_senado_materia(cod), "situacao": a.get("situacaoAtual"),
        "atualizada_em": a.get("dataUltimaAtualizacao"), "tramitando": a.get("tramitando") == "Sim",
        "casa_identificadora": a.get("casaIdentificadora"), "objetivo": a.get("objetivo"),
        "votacoes": [{k: x[k] for k in ("id", "data", "descricao", "aprovada", "placar")} for x in map(votacao_senado, vots)],
    }


# ---------------------------------------------------------------- juntar: acompanhadas, alertas, novidades

def onde_na_pauta(sessoes: list[dict], camara: dict | None, senado: dict | None, materia: str) -> list[dict]:
    """As sessões em que a matéria está na pauta: direto, pela matéria a que foi apensada, ou citada numa apensação."""
    achados = []
    principal = (camara or {}).get("apensada_a") or {}
    for s in sessoes:
        for it in s["itens"]:
            via = None
            if s["casa"] in ("Câmara", "Congresso") and camara and it.get("id") == camara["id"]:
                via = "direto"
            elif s["casa"] in ("Senado", "Congresso") and senado and it.get("codigo") == senado["codigo"]:
                via = "direto"
            elif it.get("materia") == materia:
                via = "direto"
            elif principal.get("id") and it.get("id") == principal["id"]:
                via = f"apensada à {principal.get('materia')}"
            elif any(a["materia"] == materia for a in it.get("apensacoes_recentes", [])):
                via = f"apensada à {it['materia']}"
            if via:
                achados.append({"casa": s["casa"], "data": s["data"], "hora": s["hora"], "sessao": s["id"],
                                "situacao_sessao": s["situacao"], "item": it.get("ordem"), "item_materia": it["materia"],
                                "fase": it.get("fase"), "via": via, "link": s["link"]})
    return achados


def _br(d: str | None) -> str:
    return f"{d[8:10]}/{d[5:7]}" if d and len(d) >= 10 else "?"


def _placar_txt(p: dict | None) -> str:
    if not p:
        return "votação simbólica"
    t = f"{p['sim']} a {p['nao']}"
    return t + (f", {p['abstencao']} abstenções" if p.get("abstencao") else "")


def alertas(sessoes: list[dict], votacoes: list[dict], acompanhadas: list[dict], hoje: date) -> list[dict]:
    """Frases curtas e factuais: o que vai a voto e o que foi votado. Sem interpretar a intenção de ninguém."""
    saida = []
    for a in acompanhadas:
        for p in a["na_pauta"]:
            if p["data"] < hoje.isoformat():
                continue
            txt = f"{a['materia']} está na pauta: {p['casa']}, {_br(p['data'])} {p['hora']}, item {p['item']}"
            if p["via"] != "direto":
                txt += f" ({p['via']}, que é o item da pauta)"
            saida.append({"tipo": "vai_a_voto", "materia": a["materia"], "data": p["data"], "texto": txt, "link": p["link"]})
        ap = (a.get("camara") or {}).get("apensada_a")
        if ap:
            saida.append({"tipo": "apensada", "materia": a["materia"], "data": None,
                          "texto": f"{a['materia']} foi apensada à {ap['materia']} na Câmara: segue junto com ela e pode ser "
                                   f"votada quando a {ap['materia']} for à pauta", "link": ap["link"]})
    vistos = set()
    for s in sessoes:
        if s["data"] < hoje.isoformat():
            continue
        for it in s["itens"]:
            if it["temas"] and (s["casa"], it["materia"], s["data"]) not in vistos:
                vistos.add((s["casa"], it["materia"], s["data"]))
                saida.append({"tipo": "dinheiro_na_pauta", "materia": it["materia"], "data": s["data"],
                              "texto": f"{s['casa']}, {_br(s['data'])} {s['hora']}: {it['materia']} ({', '.join(it['temas'])})",
                              "link": s["link"]})
        if not s["pauta_divulgada"] and (s["orgao"] in PLENARIOS or s["fonte"] == "senado"):
            saida.append({"tipo": "pauta_nao_divulgada", "materia": None, "data": s["data"],
                          "texto": f"{s['casa']}, {_br(s['data'])} {s['hora']}: sessão deliberativa marcada, pauta ainda não divulgada",
                          "link": s["link"]})
    # A ausência também é notícia: a Câmara convoca o Plenário com um ou dois dias de antecedência.
    for casa in ("Câmara", "Senado"):
        futuras = [s for s in sessoes if s["casa"] == casa and s["orgao"] == "PLEN" and s["data"] > hoje.isoformat()]
        if not futuras:
            saida.append({"tipo": "sem_sessao_marcada", "materia": None, "data": None,
                          "texto": f"{casa}: nenhuma sessão deliberativa do Plenário marcada depois de hoje na janela", "link": None})
    for v in votacoes:
        if not (v["temas"] or v["acompanhada"]) or not v["nominal"]:
            continue
        res = {True: "aprovado", False: "rejeitado", None: "sem resultado na API"}[v["aprovada"]]
        desc = re.sub(r"\s*Sim:.*$", "", v["descricao"]).strip()[:160]
        txt = f"{v['casa']}, {_br(v['data'])} — {v['materia']}: {desc} Resultado: {res}, {_placar_txt(v['placar'])}."
        if v.get("fora_da_pauta"):
            txt += " (não estava na pauta da sessão)"
        saida.append({"tipo": "votada", "materia": v["materia"], "data": v["data"], "texto": txt, "link": v["link"]})
    return saida


def novidades(antes: dict | None, agora: dict) -> list[str]:
    """O que mudou desde a rodada anterior: sessões, itens de pauta, votações e a situação das acompanhadas."""
    if not antes:
        return []
    saida = []
    chave_s = lambda s: f"{s.get('fonte')}:{s['id']}"  # noqa: E731
    s_antes = {chave_s(s): s for s in antes.get("sessoes", [])}
    for s in agora["sessoes"]:
        a = s_antes.get(chave_s(s))
        if a is None:
            saida.append(f"nova sessão: {s['casa']} {_br(s['data'])} {s['hora']} ({s['tipo']})")
            continue
        if a.get("situacao") != s["situacao"]:
            saida.append(f"{s['casa']} {_br(s['data'])} {s['hora']}: sessão passou de '{a.get('situacao')}' para '{s['situacao']}'")
        itens_antes = {it["materia"] for it in a.get("itens", [])}
        for it in s["itens"]:
            if it["materia"] not in itens_antes:
                saida.append(f"{s['casa']} {_br(s['data'])}: {it['materia']} entrou na pauta")
            ap_antes = {x["materia"] for x in next((i for i in a.get("itens", []) if i["materia"] == it["materia"]), {}).get("apensacoes_recentes", [])}
            for ap in it.get("apensacoes_recentes", []):
                if ap["materia"] not in ap_antes:
                    saida.append(f"{s['casa']} {_br(s['data'])}: {ap['materia']} apensada ao item {it['materia']}")
    v_antes = {f"{v['casa']}:{v['id']}" for v in antes.get("votacoes", [])}
    for v in agora["votacoes"]:
        if f"{v['casa']}:{v['id']}" not in v_antes and (v["temas"] or v["acompanhada"] or v["nominal"]):
            saida.append(f"votação nova: {v['casa']} {_br(v['data'])} {v['materia']} — {_placar_txt(v['placar'])}")
    a_antes = {a["materia"]: a for a in antes.get("acompanhadas", [])}
    for a in agora["acompanhadas"]:
        x = a_antes.get(a["materia"])
        if not x:
            continue
        for casa in ("camara", "senado"):
            s0, s1 = (x.get(casa) or {}).get("situacao"), (a.get(casa) or {}).get("situacao")
            if s0 != s1:
                saida.append(f"{a['materia']} ({casa}): situação '{s0}' → '{s1}'")
        if (x.get("camara") or {}).get("apensada_a") != (a.get("camara") or {}).get("apensada_a") and (a.get("camara") or {}).get("apensada_a"):
            saida.append(f"{a['materia']}: apensada à {a['camara']['apensada_a']['materia']}")
    return saida


def coletar(hoje: date, dias: int, dias_atras: int, acompanhar: list[dict], col: Coletor | None = None) -> dict:
    col = col or Coletor()
    de_ag, ate_ag = hoje, hoje + timedelta(days=dias)
    de_vot = hoje - timedelta(days=dias_atras)

    sessoes = sessoes_camara(col, de_vot, ate_ag, hoje) + sessoes_senado(col, de_vot, ate_ag)
    # A Câmara lista as sessões do Congresso sem a pauta; o Senado lista a mesma sessão com a pauta. Fica a do Senado.
    cn_senado = {s["data"] for s in sessoes if s["casa"] == "Congresso" and s["fonte"] == "senado"}
    sessoes = [s for s in sessoes if not (s["casa"] == "Congresso" and s["fonte"] == "camara" and s["data"] in cn_senado)]
    sessoes.sort(key=lambda s: (s["data"], s["hora"] or "", s["casa"]))

    lista = []
    for a in acompanhar:
        cam, sen = acompanhar_camara(col, a["materia"]), acompanhar_senado(col, a["materia"])
        lista.append({**a, "camara": cam, "senado": sen})
    ids_camara = {a["camara"]["id"] for a in lista if a["camara"]}

    pautas_camara = {s["id"]: {it["id"] for it in s["itens"] if it.get("id")} for s in sessoes if s["fonte"] == "camara"}
    votacoes = votacoes_camara(col, de_vot, hoje, pautas_camara, ids_camara) + votacoes_senado(col, de_vot, hoje)
    cods_senado = {a["senado"]["codigo"] for a in lista if a["senado"]}
    for v in votacoes:
        if v["casa"] != "Câmara":
            v["acompanhada"] = v["materia_id"] in cods_senado
    votacoes.sort(key=lambda v: (v["data"] or "", v["hora"] or "", v["casa"]))

    for a in lista:
        a["na_pauta"] = onde_na_pauta(sessoes, a["camara"], a["senado"], a["materia"])

    return {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "hoje": hoje.isoformat(),
        "janela": {"agenda_de": de_ag.isoformat(), "agenda_ate": ate_ag.isoformat(), "votacoes_de": de_vot.isoformat(),
                   "votacoes_ate": hoje.isoformat()},
        "alertas": alertas(sessoes, votacoes, lista, hoje),
        "acompanhadas": lista,
        "sessoes": sessoes,
        "votacoes": votacoes,
        "falhas": col.falhas,
    }


def resumo(r: dict) -> str:
    linhas = [f"Monitor do Congresso — {r['hoje']} (agenda até {r['janela']['agenda_ate']}, votações desde {r['janela']['votacoes_de']})", ""]
    for a in r["alertas"]:
        linhas.append(f"- [{a['tipo']}] {a['texto']}")
    if r.get("novidades"):
        linhas += ["", "Desde a última rodada:"] + [f"- {n}" for n in r["novidades"]]
    n_ses = sum(1 for s in r["sessoes"] if s["data"] >= r["hoje"])
    linhas += ["", f"{n_ses} sessões/reuniões deliberativas a partir de hoje; {len(r['votacoes'])} votações na janela; "
                   f"{len(r['falhas'])} falhas de acesso."]
    return "\n".join(linhas)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hoje", type=date.fromisoformat, default=date.today())
    ap.add_argument("--dias", type=int, default=14, help="dias à frente na agenda (padrão 14)")
    ap.add_argument("--dias-atras", type=int, default=3, help="dias para trás nas votações (padrão 3)")
    ap.add_argument("--saida", type=Path, default=SAIDA)
    ap.add_argument("--acompanhar", nargs="*", default=None, help="matérias além das do arquivo, como 'PEC 26/2026'")
    a = ap.parse_args()

    acompanhar = json.loads(ACOMPANHAR.read_text(encoding="utf-8"))
    for m in a.acompanhar or []:
        separar_materia(m)
        if m not in {x["materia"] for x in acompanhar}:
            acompanhar.append({"materia": m})

    r = coletar(a.hoje, a.dias, a.dias_atras, acompanhar)
    anterior = a.saida.with_name(a.saida.stem + ".anterior.json")
    antes = json.loads(a.saida.read_text(encoding="utf-8")) if a.saida.exists() else None
    r["novidades"] = novidades(antes, r)
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    if a.saida.exists():
        a.saida.replace(anterior)
    a.saida.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(resumo(r))
    print(f"\nGravado em {a.saida}")
    if r["falhas"]:
        print("Falhas:", *r["falhas"][:10], sep="\n  ", file=sys.stderr)


if __name__ == "__main__":
    main()
