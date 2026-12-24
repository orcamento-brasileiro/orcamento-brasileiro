"""O CPF nos textos que vão para dentro do aplicativo. Além do que o site já tira (cpf.py: o número cuja conta fecha), sai o que veio cortado
ou digitado errado depois da palavra "CPF", na ponta de um nome, e o telefone. Mais rigoroso que o site: na dúvida, o número sai."""

import re

from orcamento_pipeline import cpf

# "e-CPF" é o certificado digital, um produto: o número depois dele é o do pregão.
_ROTULO = r"(?<!e-)\bcpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?"
# O mesmo sinal, com espaços em volta, entre os números: "123 - 456 - 789 - 09".
_ESPACADO = re.compile(r"[\s,;:-]*(?<!\d)(\d{3})(\W{1,3})(\d{3})\2(\d{3})[^\w,]{0,3}(\d{2})(?!\d)")
# Depois da palavra "CPF", de 9 a 12 dígitos já são o de alguém. O CNPJ fica.
_PERTO = re.compile(r"(?i)(?:[\s,;:-]*" + _ROTULO + r"|((?<!e-)\bcpf(?![a-z])\D{0,30}?))(?<!\d)"
                    r"(?!\d{2}\W?\d{3}\W?\d{3}\W{0,3}\d{4}\W{0,3}\d{2}(?!\d))\d(?:\W{0,3}\d){8,11}(?!\d)")
# Na ponta de um NOME, de 9 a 11 dígitos são o CPF, inteiro ou cortado; a raiz do CNPJ do microempreendedor novo ("12.345.678 FULANO") tem 8.
_PONTA = re.compile(r"^\W*\d(?:[\s./-]{0,3}\d){8,10}(?!\d)(?![\s./-]\d)[\s.-]*|[\s(-]*(?<!\d)(?<!\d[\s./-])\d(?:[\s./-]{0,3}\d){8,10}\)?"
                    r"(?=(?:[\s-]*(?:mei?|epp|ltda|eireli))?\W*$)", re.I)
_FONE = re.compile(r"[\s,-]*\b(?:(?:pix|tel(?:efone)?|fone|cel(?:ular)?|whats\w*|zap)\b[\s:.-]*)+\(?\d[\d\s()./-]{6,}", re.I)


def _confere(m: re.Match) -> bool:
    return cpf.cpf_valido(m[1] + m[3] + m[4] + m[5])


def tem_cpf(s: str) -> bool:
    return cpf.tem_cpf(s) or any(map(_confere, _ESPACADO.finditer(s))) or _PERTO.search(s) is not None


def texto_sem_cpf(s: str | None) -> str:
    """O texto sem CPF. Repete até não sair mais nada: tirado o primeiro número, o seguinte passa a ficar perto da palavra "CPF"."""
    s, antes = s or "", None
    while s != antes:
        antes = s
        s = _ESPACADO.sub(lambda m: "" if _confere(m) else m[0], cpf.texto_sem_cpf(s))
        s = _PERTO.sub(lambda m: m[1] or "", s).strip()
    return s


def nome_sem_cpf(s: str | None) -> str:
    """O nome de uma pessoa ou empresa sem CPF, mesmo cortado, e sem telefone."""
    return _PONTA.sub("", _FONE.sub(" ", texto_sem_cpf(s))).strip()
