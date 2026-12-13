"""Robô das Câmaras no portal React da StarkTech (Firebase/Firestore), como a Câmara de Craíbas/AL.

A página `/transparencia/pessoal-e-remuneracao` é uma SPA que lê o Firestore do projeto `starktech-sistemas` com a
configuração pública do JS (`apiKey`, `projectId`). O documento do módulo é
`tenants/<tenant>/portal_transparencia/pessoal-e-remuneracao` e traz `documentos`, um por competência e categoria
("Parlamentares" ou "Servidores"), com `linhas` já parseadas: nome, cargo, `valorBruto` e `valorLiquido` (em centavos).

O robô descobre o tenant pelo domínio do órgão (campo `site` em `tenants`; senão pela logo na página), lê o documento
do módulo com a apiKey pública (as regras de leitura são as do portal) e separa os eleitos por cargo e mês. Nada de CPF.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import quote, unquote, urlsplit

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("craibas",)
CHAVE = "AIzaSyA2j-sFeQbvovGY4dAxwpIXgOeC4ZLnElg"
PROJETO = "starktech-sistemas"
FIRESTORE = f"https://firestore.googleapis.com/v1/projects/{PROJETO}/databases/%28default%29/documents"
MODULO = "pessoal-e-remuneracao"
CATEGORIA = {"camara": "Parlamentares", "prefeitura": "Servidores"}
_RE_LOGO = re.compile(r"logos(?:%2F|/)([^?&%\"]+)")


def _conv(v):
    """Um valor do Firestore REST para Python (só os tipos que o módulo usa)."""
    if not isinstance(v, dict):
        return v
    if "stringValue" in v:
        return v["stringValue"]
    if "integerValue" in v:
        return int(v["integerValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "booleanValue" in v:
        return bool(v["booleanValue"])
    if "timestampValue" in v:
        return v["timestampValue"]
    if "mapValue" in v:
        return {k: _conv(x) for k, x in v["mapValue"].get("fields", {}).items()}
    if "arrayValue" in v:
        return [_conv(x) for x in v["arrayValue"].get("values", [])]
    return None


def _tenant(orgao: dict, http: Http) -> str | None:
    site = f"{urlsplit(orgao['link']).scheme}://{urlsplit(orgao['link']).netloc}"
    for valor in (site, site + "/"):
        consulta = {"structuredQuery": {
            "from": [{"collectionId": "tenants"}],
            "where": {"fieldFilter": {"field": {"fieldPath": "site"}, "op": "EQUAL",
                                      "value": {"stringValue": valor}}},
            "limit": 5}}
        st, corpo = http.chamar(f"{FIRESTORE}:runQuery?key={CHAVE}", consulta, {"Accept": "application/json"})
        if st < 400:
            for item in json.loads(corpo or b"[]"):
                nome = ((item or {}).get("document") or {}).get("name")
                if nome:
                    return unquote(nome.rsplit("/", 1)[-1])
    # Sem `site` no documento: a logo na página traz o id do tenant ("logos/camara-craíbas-118").
    try:
        st, html = http.chamar(orgao["link"], None, {"Accept": "text/html,*/*"})
    except ConnectionError:
        return None
    if st >= 400:
        return None
    m = _RE_LOGO.search(html.decode("utf-8", "replace"))
    return unquote(m.group(1)) if m else None


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    http = Http()
    tid = _tenant(orgao, http)
    if not tid:
        raise SemConsulta(f"o Firestore da StarkTech não tem tenant para {orgao['municipio']}/{orgao['uf']}")
    st, corpo = http.chamar(f"{FIRESTORE}/tenants/{quote(tid, safe='')}/portal_transparencia/{MODULO}?key={CHAVE}",
                            None, {"Accept": "application/json"})
    if st == 404:
        raise SemConsulta(f"{orgao['municipio']}: o portal da StarkTech não publica pessoal e remuneração")
    if st >= 400:
        raise ConnectionError(f"Firestore {MODULO}: {st} {corpo[:100]!r}")
    doc = json.loads(corpo or b"null") or {}
    documentos = _conv((doc.get("fields") or {}).get("documentos")) or []
    categoria = CATEGORIA.get(orgao["orgao"], "Parlamentares")
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}

    por_mes: dict[tuple[int, int], dict[tuple, dict]] = {}
    for d in documentos:
        if not isinstance(d, dict) or d.get("categoria") != categoria:
            continue
        comp = d.get("competencia") or {}
        try:
            ym = (int(comp.get("ano")), int(comp.get("mes")))
        except (TypeError, ValueError):
            key = d.get("competenciaKey") or ""
            m = re.match(r"(\d{4})-(\d{2})", str(key))
            if not m:
                continue
            ym = (int(m.group(1)), int(m.group(2)))
        for linha in d.get("linhas") or []:
            cargo = (linha.get("cargo") or "").strip()
            if mandato(cargo) not in do_orgao:
                continue
            bruto = linha.get("valorBruto", linha.get("remuneracaoBase"))
            if bruto is None:
                continue
            por_mes.setdefault(ym, {}).setdefault(
                (linha.get("matricula"), (linha.get("nome") or "").strip(), cargo), linha)
    if not por_mes:
        raise SemConsulta(f"{orgao['municipio']}: a folha da StarkTech não tem {categoria} com valor")

    hoje = date.today().isoformat()
    out: list[Linha] = []
    for ym in sorted(por_mes, reverse=True)[:meses]:
        for linha in por_mes[ym].values():
            cargo = (linha.get("cargo") or "").strip()
            bruto = linha.get("valorBruto", linha.get("remuneracaoBase"))
            liquido = linha.get("valorLiquido")
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="craibas",
                mandato=mandato(cargo), nome=(linha.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ym[0]}-{ym[1]:02d}",
                bruto=round(bruto / 100, 2) if bruto is not None else None,
                liquido=round(liquido / 100, 2) if liquido is not None else None,
                situacao=(linha.get("vinculo") or "").strip(), fonte=orgao["link"], coletado_em=hoje))
    ultimo = max(por_mes)
    resumo = {"consulta": "firebase", "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len({x.competencia for x in out}),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
