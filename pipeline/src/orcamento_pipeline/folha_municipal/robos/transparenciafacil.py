"""Robô do Transparência Fácil (transparenciafacil.com.br): prefeituras e Câmaras pequenas de Minas.

É um portal da Portal Fácil (o rodapé diz "Desenvolvido por Portal Fácil"), mas não o ASP.NET de `portalfacil.py`:
todos os órgãos ficam no mesmo endereço, separados por um código de 7 dígitos (`databaseId`), e a página é Angular
com uma API JSON aberta, sem captcha nem login (modules/application/servidor/serv-nome-lis.js e serv-nome-vis.js):

1. `POST /api/servidor/ServidorGetCompetencia?databaseId=N` lista os meses ("MM/AAAA"; "13/AAAA" é o 13º e fica de
   fora; "00/0000" sozinho quer dizer nenhuma folha).
2. `POST /api/servidor/ServidorGetNomeGrid?databaseId=N` (DataTables do lado do servidor) dá as pessoas do mês:
   cdContraCheque, nome, unidade, cargo, vínculo ("Mandato Eletivo Prefeito"), tipo da folha e líquido. A busca
   (`search.value`) é por trecho em qualquer coluna, então só os cargos de mandato são pedidos.
3. `POST /api/servidor/ServidorDetalhes?databaseId=N&cdContraCheque=` dá o contracheque: proventos (bruto) e
   líquido. Também traz o CPF mascarado e a data de nascimento, que o robô não lê nem guarda.

Com `Accept: application/json` (o do `comum.Http`) as respostas vêm embrulhadas numa string JSON; o robô desembrulha.

O mês em carga aparece antes de terminar (São José do Goiabal publicou 06/2026 com 3 pessoas): mês sem nenhum eleito
na folha mensal não conta como publicado, e o robô passa para o anterior.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections import Counter
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento
from .portalfacil import DO_ORGAO, FOLHA_EXTRA, _conserta, _mes, _num, _texto, eleito

EMPRESAS = ("outra:transparenciafacil.com.br",)
EMPRESA = "transparenciafacil"
RAIZ = "https://www.transparenciafacil.com.br"
API = RAIZ + "/api/servidor/"
POR_PAGINA = 100
COLUNAS = ["matricula", "nmServidor", "nmUnidade", "nmCargo", "nmVinculo", "nmTpFolha", "vlLiquido", "nmCompetencia"]
TERMOS = [*BUSCA_CARGOS, "ELETIV"]   # "ELETIV" acha quem tem o mandato só no vínculo ("Mandato Eletivo Prefeito")
MESES_A_MAIS = 6   # meses sem eleito que o robô ainda olha além dos `meses` pedidos


def database_do_link(link: str) -> str:
    """O código do órgão: /servidores-por-nomes/0137701, /detalhe-do-servidor/0147001?cd=..., /0137701."""
    u = urllib.parse.urlsplit((link or "").strip())
    if "transparenciafacil.com.br" not in u.netloc:
        raise SemConsulta(f"link fora do Transparência Fácil: {link}")
    m = re.search(r"/(\d{6,8})(?:/|$)", u.path)
    if not m:
        raise SemConsulta(f"link sem o código do órgão: {link}")
    return m.group(1)


def eleito_tf(cargo: str, vinculo: str) -> str | None:
    """O mandato pelo cargo ("Prefeito Municipal", "Presidente Da Camara") ou, se o cargo não diz, pelo vínculo
    ("Mandato Eletivo Vice-prefeito", "Mandato Eletivo Vereadores"). Conselheiro tutelar também é "eletivo", mas o
    vínculo dele não nomeia mandato e fica de fora."""
    m = eleito(cargo or "")
    if m:
        return m
    v = re.sub(r"^\s*(MANDATO\s+)?(ELETIVO|ELEITO|AGENTES?\s+POLITICOS?)\s*[-:]?\s*", "", sem_acento(vinculo or ""))
    return mandato(v)


def _dt(inicio: int, busca: str) -> dict:
    """Os parâmetros que o DataTables manda (o servidor dá 400 sem `columns` e `order`)."""
    return {"draw": 1, "start": inicio, "length": POR_PAGINA, "search": {"value": busca, "regex": False},
            "columns": [{"data": c, "name": "", "searchable": True, "orderable": True,
                         "search": {"value": "", "regex": False}} for c in COLUNAS],
            "order": [{"column": 1, "dir": "asc"}]}


class Portal:
    def __init__(self, db: str, http: Http | None = None):
        self.db, self.http = db, http or Http(pausa=0.4, tentativas=3, tempo=60)

    def api(self, metodo: str, corpo=None, **params):
        url = API + metodo + "?" + urllib.parse.urlencode({"databaseId": self.db} | params)
        st, dados = self.http.chamar(url, corpo if corpo is not None else {},
                                     {"Referer": f"{RAIZ}/servidores-por-nomes/{self.db}"})
        if st == 404:
            raise SemConsulta("o portal não tem a API de servidores (404)")
        if st >= 400:
            raise ConnectionError(f"Transparência Fácil {metodo}: {st} {dados[:150]!r}")
        try:
            r = json.loads(_texto(dados) or "null")
            # Com `Accept: application/json` o servidor manda o JSON dentro de uma string JSON ("\"[{...}]\"").
            return json.loads(r) if isinstance(r, str) and r[:1] in ("[", "{") else r
        except json.JSONDecodeError as e:
            raise ConnectionError(f"Transparência Fácil {metodo}: a resposta não é JSON") from e

    def competencias(self) -> list[tuple[int, int]]:
        r = self.api("ServidorGetCompetencia") or []
        return sorted({m for m in (_mes(str(c.get("id") or "")) for c in r if isinstance(c, dict)) if m}, reverse=True)

    def pessoas(self, competencia: str, busca: str) -> list[dict]:
        out, inicio = [], 0
        while True:
            extra = {"competencia": competencia, "unidade": "", "cargo": "", "funcao": "", "vlInicio": "0",
                     "vlFim": "0", "covid": ""}
            d = self.api("ServidorGetNomeGrid", {"parameters": _dt(inicio, busca)} | extra) or {}
            linhas = d.get("data") if isinstance(d.get("data"), list) else []
            out += linhas
            inicio += POR_PAGINA
            total = int(d.get("recordsFiltered") or 0)
            if not linhas or inicio >= total or inicio >= 5000:
                return out

    def detalhe(self, cd: str) -> dict:
        """Só o que o robô guarda: nome, função, competência, proventos e líquido (o resto da resposta, com o CPF
        mascarado e a data de nascimento, é descartado aqui)."""
        d = self.api("ServidorDetalhes", cdContraCheque=cd) or {}
        return {k: d.get(k) for k in ("nmServidor", "nmFuncao", "nmCompetencia", "nuProventos", "nuValorLiquido")}


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    db = database_do_link(orgao["link"])
    p = p or Portal(db)
    todos = p.competencias()
    if not todos:
        raise SemConsulta("o portal não tem nenhum mês de folha publicado")
    consulta = f"{RAIZ}/servidores-por-nomes/{db}"
    validos = DO_ORGAO.get(orgao["orgao"], {"prefeito", "vice-prefeito", "vereador"})
    hoje = date.today().isoformat()
    out: list[Linha] = []
    cargos: set[str] = set()
    fora: Counter = Counter()
    publicados: list[tuple[int, int]] = []
    sem_eleito: list[str] = []
    for ano, mes in todos[:meses + MESES_A_MAIS]:
        if len(publicados) >= meses:
            break
        comp = f"{mes:02d}/{ano}"
        lidos: set[str] = set()
        ja: Counter = Counter()
        do_mes: list[Linha] = []
        for termo in TERMOS:
            for r in p.pessoas(comp, termo):
                cd = str(r.get("cdContraCheque") or "")
                if not cd or cd in lidos:
                    continue
                lidos.add(cd)
                cargo = _conserta(str(r.get("nmCargo") or "").strip())
                vinculo = _conserta(str(r.get("nmVinculo") or "").strip())
                m = eleito_tf(cargo, vinculo)
                if m not in validos:
                    continue
                tipo = _conserta(str(r.get("nmTpFolha") or "").strip())
                if FOLHA_EXTRA.search(sem_acento(tipo)):
                    fora[tipo] += 1
                    continue
                d = p.detalhe(cd)
                nome = _conserta(str(d.get("nmServidor") or r.get("nmServidor") or "").strip())
                ja[nome] += 1
                cargos.add(cargo if eleito(cargo) else f"{cargo} (vínculo {vinculo})")
                do_mes.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                    cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=_num(d.get("nuProventos")),
                    liquido=_num(d.get("nuValorLiquido")),
                    situacao=tipo + ("; outra folha no mês" if ja[nome] > 1 else ""),
                    fonte=f"{RAIZ}/detalhe-do-servidor/{db}?cd={urllib.parse.quote(cd)}&competencia="
                          + urllib.parse.quote(comp, safe=""),
                    coletado_em=hoje))
        if do_mes:
            publicados.append((ano, mes))
            out += do_mes
        else:
            sem_eleito.append(comp)
    ultimo = publicados[0] if publicados else todos[0]
    if fora:
        consulta += " (fora: " + ", ".join(f"{t} {n}" for t, n in fora.most_common()) + ")"
    if sem_eleito and publicados:
        consulta += " (meses sem eleito na folha mensal: " + ", ".join(sem_eleito) + ")"
    resumo = {"consulta": consulta, "meses_publicados": len(publicados) if publicados else len(todos),
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
