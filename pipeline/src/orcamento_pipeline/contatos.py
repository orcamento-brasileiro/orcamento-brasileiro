"""Telefone e e-mail de quem pediu, assinou ou cuida de um gasto não aparecem em arquivo público.

Alguns textos de emendas e de contratos trazem "Contato: Fulano, (11) 98765-4321" ou o e-mail particular de alguém. O contato sai, com a
palavra que o apresenta, e o resto do texto fica. É a única regra: valem dela as cargas do site e as do aplicativo de celular.

Ficam o e-mail de órgão público (.gov.br, .leg.br) e os números que não são telefone: CNPJ, CEP, processo, pregão, ata, conta do orçamento.

Primeiro se acha o número ou a arroba, que quase nenhum texto tem, e só então se olha o que vem logo antes.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import cpf

# ---- As palavras que apresentam o contato
_ROTULO = re.compile(r"(?<!\w)(?:f(?=\s?:)|tel(?:s|efones?|e?f)?|(?:tele)?fones?|fax|cel(?:s|ular(?:es)?)?|wh?at[sz]\w*|wpp|zap|contatos?|ramal|e-?mails?)(?![^\W\d_])"
                     r"(?:\s+(?:para|de)\s+contato(?!\w)|\s+(?:celular|fixo|m[óo]vel|comercial)(?!\w))?(?:\s*\(s\))?", re.I)
_SO_SINAIS = re.compile(r"[\s:.,º°/|–-]*(?:(?:n[º°o.]{0,2}|de)(?!\w)[\s:/]*)?", re.I)
# "Contato com Fulana de Tal: 11 98765-4321", "telefone da empresa: 3333-4444": quem atende sai junto, se não houver outro assunto no meio
# ("Contato: Fulana - Solicitação 12345678").
_QUEM = re.compile(r"/?[^\d;()\[\]@/]{2,45}")
_DE_QUEM = re.compile(r"[\s.]*(?::|empresa\b)|[\s./]+(?:com|d[aeo]s?)\s|.*:[\s/]*$", re.I)
_ASSUNTO = r"(?:solicita[çc]|pedido|proc|ata|preg|item|itens|sei|inep|cnpj|cep|contrato|empenho|nota|c[óo]d|banco|ag[êe]ncia|conta|valor)"
_OUTRO = re.compile(rf"\b{_ASSUNTO}|r\$", re.I)
_NUMERO_DE = re.compile(rf"\b(?:{_ASSUNTO}\w*|n[º°o.]{{1,2}}|lote|kg)[\s:.º°-]*(?:n[º°o.]{{1,2}}\s*)?$", re.I)

# ---- O número
_T = r"[\s.\u2010-\u2015-]"   # espaço, ponto, traço e travessão
_ANO = r"(?:19|20)\d{2}(?!\d)"
# O 55 sozinho é o DDD do interior do Rio Grande do Sul; o do Brasil vem com "+" ou com outro DDD depois.
# "2024-2025" e "90001-2025" são anos e pregão; "3333-4444/2025", um processo.
_NUMERO = re.compile(rf"(?<!\d)(?:\(?(?:\+\s?55|55(?=\)?{_T}+\(?[1-9][1-9]\)?{_T}))\)?{_T}*)?(?P<ddd>\(\s?0?[1-9][1-9]\s?\)\s?:{_T}*|(?:\(\s?)?0?[1-9][1-9]\s?\)?{_T}*)?"
                     rf"(?!{_ANO}{_T}{{0,3}}{_ANO})(?!90\d{{3}}{_T}{{1,3}}{_ANO})(?P<nove>9{_T}?(?=\d{{4}}{_T}{{0,3}}\d{{4}}(?!\d)))?\d{{4}}(?P<sinal>{_T}{{0,3}})\d{{4}}"
                     rf"(?!\d|/{_ANO}(?!{_T}\d)|/\d{{4}}-\d{{2}}(?!\d))")
_DDD = re.compile(r"(?:\(\s?)?0?(?:1[1-9]|2[12478]|3[1-578]|4[1-9]|5[1345]|6[1-9]|7[134579]|8[1-9]|9[1-9])\s?\)?")
_DEPOIS = re.compile(r"[\s,.(-]*(?:\bramal\b[\s:.]*\d+|\b(?:wh?at[sz]|zap|wpp)\w*)\)?", re.I)   # "3456-7890 ramal 1234", "98765-4321 WhatsApp"
_ENTRE_DOIS = re.compile(r"\s*(?:[/,;.|–-]|\be\b|\bou\b)?[\s–-]*", re.I)
# Logo depois da palavra, também o digitado errado, com dígito a mais ou a menos; menos a data e o começo de um CNPJ ou processo.
_DEPOIS_DO_ROTULO = re.compile(rf"(?!\d\d[./-]\d\d[./-]\d{{4}})(?!{_ANO}{_T}{{0,3}}{_ANO})(?!\d{{14}}(?!\d))\(?\s?\d(?:[().]?{_T}{{0,3}}[()]?\s?\d){{7,20}}(?!{_T}{{0,2}}\d|/\d)")
_DOIS_DE_QUATRO = re.compile(rf"({_ANO}){_T}{{1,3}}({_ANO})(?!{_T}{{0,2}}\d|/\d)")
_ERRADO = re.compile(rf"\(\s?0?[1-9][1-9]\s?\)\s?(?!{_ANO}-)\d{{4,5}}-\d{{3,5}}(?![\d/-])")   # "(11) 3456-789"
# E o que o corte do texto deixou pela metade, no fim: "contato (11) 98765".
_CORTADO = re.compile(rf"(?<!\d)\(?0?[1-9][1-9]\)?{_T}*\d(?:\d|{_T}){{2,9}}$")

# ---- O e-mail. Os domínios do primeiro grupo só órgão público pode ter; em "cidade.gov.brO MUNICÍPIO", a palavra seguinte veio colada.
_PUBLICO = r"(?!(?:[\w-]+\.)*(?:gov|leg|jus|mp|mil|def|tc)\.br(?!(?-i:[a-z\d_-])(?![\w.+-]*@)|\.\w))"
_EMAIL = re.compile(rf"[\w.+-]*\w\s?@\s?{_PUBLICO}"
                    r"(?:[\w-]+(?:\.\s?[a-z][\w-]*)+|(?:gmail|hotmail|outlook|yahoo|live|icloud|uol|bol|terra|ig|msn)(?![\w-]))", re.I)
_EMAIL_CORTADO = re.compile(rf"[\w.+-]*\w@{_PUBLICO}[\w.-]*$", re.I)

_SINAIS = " \t\n\r,;.:/|–-"
_OITO = re.compile(rf"\d{{4}}{_T}{{0,3}}\d{{4}}|\d(?:[().]?{_T}{{0,3}}[()]?\s?\d){{7}}")
_NO_FIM = re.compile(rf"\d{_T}*$")
# O mesmo, para o DuckDB separar os candidatos.
_CANDIDATO = r"@|[0-9](?:[().]?[\s.\x{2010}-\x{2015}\-]{0,3}[()]?\s?[0-9]){7}|[0-9][\s.\-]*$"


def _rotulo_antes(s: str, ate: int, com_nome: bool) -> int | None:
    """Onde começa a palavra que apresenta o contato que está em `ate`: "telefone: ", "contato com Fulana - " (só se `com_nome`)."""
    if not (achados := list(_ROTULO.finditer(s, max(0, ate - 90), ate))):
        return None
    m = achados[-1]
    meio, palavra = s[m.end():ate], m[0].lower()
    if palavra == "f" and not re.compile(r"\(?\d\d\d*[\s.)-]+\d{4}").match(s, ate):   # "F: 3333. 4444" é fone; "F: 1000000000", a fonte do dinheiro
        return None
    if not _SO_SINAIS.fullmatch(meio):
        quem = palavra.startswith("contato") or not palavra.startswith(("cel", "e", "ramal")) and _DE_QUEM.match(meio)
        if not (com_nome and quem and _QUEM.fullmatch(meio.rstrip(_SINAIS + "@")) and not _OUTRO.search(meio)):
            return None
    ini = m.start()
    for m in reversed(achados[:-1]):   # "E-mail/telefone para contato: "
        if s[m.end():ini].strip(_SINAIS).lower() not in ("", "e", "ou"):
            break
        ini = m.start()
    return ini


def _cara_de_telefone(s: str, m: re.Match) -> bool:
    """Sem a palavra antes, só o que não parece outra coisa: com ramal ou "WhatsApp" depois, o fixo e o celular com DDD, e o celular com traço."""
    ini, ddd, celular = m.start(), (m["ddd"] or "").strip(" .:-"), m["nove"] is not None
    if re.search(r"\d[.,/-]?$", s[max(0, ini - 2):ini]) or _NUMERO_DE.search(s, max(0, ini - 30), ini):
        return False
    if re.compile(r"-[\da-f]{4}-", re.I).match(s, m.end()):   # o miolo de um código de arquivo: "9ff99b12-3456-7890-abcd-…"
        return False
    if not ddd:
        fim = s[m.start("sinal"):m.end()]
        return celular and m["nove"] == "9" and fim[0] == "-" and not re.fullmatch(rf"-{_ANO}", fim) and s[m.end():m.end() + 1] != "-"
    if _DEPOIS.match(s, m.end()):
        return True
    if not _DDD.fullmatch(ddd):
        return False
    separado = m["ddd"] != ddd or ddd.endswith(")")
    fixo = m["sinal"].strip() == "-" and s[m.end("ddd")] in "23456789"
    return ddd.startswith("(") and ddd.endswith(")") or celular and (separado or m["sinal"] == "-") or separado and fixo


def _telefones(s: str) -> list[tuple[int, int]]:
    achados, pos = [], 0   # [onde sai, fim, é telefone, onde começa o número]
    while m := _NUMERO.search(s, pos):
        # Depois do nome de alguém, 8 dígitos seguidos podem ser o código de uma escola.
        com_sinal = bool(m["ddd"] or m["sinal"] or m["nove"] and len(m["nove"]) > 1)
        rotulo = _rotulo_antes(s, m.start(), com_sinal)
        sai, fim = rotulo is not None or _cara_de_telefone(s, m), m.end()
        if sai and (r := _DEPOIS.match(s, fim)):
            fim = r.end()
        if s.count("(", m.start(), fim) > s.count(")", m.start(), fim) and (r := re.compile(r"\s*\)").match(s, fim)):
            fim = r.end()
        if sai or com_sinal:
            achados.append([m.start() if rotulo is None else rotulo, fim, sai, m.start()])
        pos = fim if sai else m.start() + len(re.match(r"\D*\d+", m[0])[0])
    # O segundo telefone de uma lista: "tel. 3333-4444 / 3333-5555".
    pares = list(zip(achados, achados[1:]))
    for a, b in pares:
        b[2] = b[2] or a[2] and a[1] <= b[3] and _ENTRE_DOIS.fullmatch(s, a[1], b[3]) is not None
    for a, b in reversed(pares):
        a[2] = a[2] or b[2] and a[1] <= b[3] and _ENTRE_DOIS.fullmatch(s, a[1], b[3]) is not None
    spans = [(ini, fim) for ini, fim, sai, _ in achados if sai]
    for r in _ROTULO.finditer(s):
        ini = _SO_SINAIS.match(s, r.end()).end()
        dois = _DOIS_DE_QUATRO.match(s, ini)
        if dois and r[0].lower() != "ramal" and 0 <= int(dois[2]) - int(dois[1]) <= 9:
            dois = None   # "Contato 2024-2025" são anos; "ramal 2024-2025" e "contato 2091-2030", não
        if (m := _DEPOIS_DO_ROTULO.match(s, ini) or _CORTADO.match(s, ini) or dois) and (de := _rotulo_antes(s, ini, False)) is not None:
            spans.append((de, m.end()))
    for m in _ERRADO.finditer(s):
        spans.append((m.start() if (de := _rotulo_antes(s, m.start(), True)) is None else de, m.end()))
    if (m := _CORTADO.search(s)) and len(re.sub(r"\D", "", m[0])) >= 7 and (de := _rotulo_antes(s, m.start(), True)) is not None:
        spans.append((de, m.end()))
    return spans


def _emails(s: str) -> list[tuple[int, int]]:
    spans = []
    for m in _EMAIL.finditer(s):
        ini = _rotulo_antes(s, m.start(), False)
        spans.append((m.start() if ini is None else ini, m.end()))
    # O cortado, só com a palavra antes ou com ponto ou número no meio: "MENIN@S" é o nome de uma entidade.
    if m := _EMAIL_CORTADO.search(s):
        ini = _rotulo_antes(s, m.start(), False)
        if ini is not None or re.search(r"[._\d].*@", m[0]):
            spans.append((m.start() if ini is None else ini, m.end()))
    return spans


def _contatos(s: str) -> list[tuple[int, int]]:
    numero = _OITO.search(s) or _NO_FIM.search(s)
    juntos: list[tuple[int, int]] = []
    for ini, fim in sorted((_telefones(s) if numero else []) + (_emails(s) if "@" in s else [])):
        if juntos and (ini <= juntos[-1][1] or _ENTRE_DOIS.fullmatch(s, juntos[-1][1], ini)):
            ini, ate = juntos.pop()
            fim = max(ate, fim)
        juntos.append((ini, fim))
    return juntos


def tem_contato(s: str) -> bool:
    return bool(_contatos(s))


def _tirar(s: str, ini: int, fim: int) -> str:
    """O texto sem o trecho, com os sinais em volta arrumados: "Aula. Contato: 3333-4444. Prazo" vira "Aula. Prazo"."""
    esq, dir_ = s[:ini].rstrip(), s[fim:].lstrip()
    if esq.endswith(("(", "[")) and dir_.startswith((")", "]")):
        esq, dir_ = esq[:-1].rstrip(), dir_[1:].lstrip()
    limpo = esq.rstrip(_SINAIS)
    sinal, esq = esq[len(limpo):].lstrip()[:1], limpo
    if not esq or esq.endswith(("(", "[")):
        return esq + dir_.lstrip(_SINAIS + "·")
    if not dir_.strip(_SINAIS):
        return esq + ("." if "." in (sinal, dir_[:1]) else "")
    if dir_[0] in ".,;)]":
        return esq + dir_
    if dir_[0].isalnum() and not re.match(r"(?:e|ou)\b", dir_):
        esq += sinal if sinal in tuple(".,;") else f" {sinal}" if sinal in tuple("-–") else ""
    return f"{esq} {dir_}"


def sem_contato(s: str | None) -> str:
    """O texto sem telefone e sem e-mail de pessoa. Sem contato nenhum, volta igual."""
    s = s or ""
    while spans := _contatos(s):   # sem o primeiro, o seguinte pode ficar perto da palavra "contato"
        for ini, fim in reversed(spans):
            s = _tirar(s, ini, fim)
    return s


def conferir_parquet(*arquivos: Path) -> None:
    """Para o programa se alguma coluna de texto tem o telefone ou o e-mail de alguém."""
    cpf.conferir_parquet(*arquivos, tem=tem_contato, candidato=_CANDIDATO, oque="telefone ou e-mail de pessoa")


def conferir_json(dados, nome: str) -> None:
    cpf.conferir_json(dados, nome, tem=tem_contato, oque="telefone ou e-mail de pessoa")
