"""Partes comuns: a linha de despesa, de onde veio o dinheiro (a fonte), o credor sem CPF e os arquivos."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import asdict, dataclass, fields
from datetime import date
from pathlib import Path

from ..cidades import RAIZ
from ..folha_municipal.comum import ORGAOS, Http, SemConsulta, chave_orgao, ler_csv, sem_acento  # noqa: F401
from ..pagamentos import cnpj_valido
from ..pagamentos_sp import (CREDITO, EMENDA_ESTADO, EMENDA_UNIAO, EMENDA_VEREADOR, ESTADO, FONTES, FUNDEB, OUTRAS,
                             PROPRIO, UNIAO)

PASTA_REF = RAIZ / "pipeline" / "referencia" / "despesa-municipal"   # pequeno, vai para o git
PASTA_ESTADO = PASTA_REF / "estado"
# Grande e com nome de fornecedor: fica fora do git; só vai ao bucket com ordem do dono.
PASTA_DADOS = Path(os.environ.get("DESPESA_MUNICIPAL_DADOS") or RAIZ / "data" / "despesa-municipal")


@dataclass
class Despesa:
    """Um empenho, com o que foi liquidado e pago dele. Pessoa física sai sem nome, sem CPF e sem histórico."""
    ibge: int | None
    uf: str
    municipio: str
    empresa: str
    unidade: str           # o órgão ou fundo da prefeitura que empenhou ("F M SAUDE", "FUNDEB"...)
    empenho: str
    data: str              # AAAA-MM-DD, a data do empenho
    tipo_credor: str       # empresa | pessoa | sem documento
    credor: str            # nome (vazio para pessoa física)
    cnpj: str              # 14 dígitos (vazio para pessoa física)
    empenhado: float
    liquidado: float
    pago: float
    fonte_codigo: str      # como a prefeitura informou ("1.81.000", "1.706", "17060000"...)
    fonte: str             # a descrição da fonte
    origem: str            # a fonte em português simples (uma de FONTES)
    elemento: str
    modalidade: str        # a modalidade de licitação que a prefeitura informou
    historico: str
    consulta: str          # o endereço do módulo de despesa no portal


CAMPOS = [f.name for f in fields(Despesa)]
CAMPOS_ESTADO = ["uf", "municipio", "ibge", "empresa", "situacao", "consulta", "ano", "linhas", "pago",
                 "pago_emenda", "erro", "atualizado_em", "link"]

# Um CPF inteiro, com ou sem pontos: nunca pode ir para o arquivo (no histórico, por exemplo).
CPF = re.compile(r"(?<!\d)\d{3}\.?\s?\d{3}\.?\s?\d{3}\s*-?\s*\d{2}(?!\d)")


def numero(v) -> float:
    """1234.5, "1.234,50", "R$ 1.234,50" ou vazio -> float."""
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def data_iso(d: str) -> str:
    """"31/12/2025" -> "2025-12-31"; o que já vem em ISO fica."""
    m = re.match(r"\s*(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else (d or "")[:10]


def credor(doc: str, nome: str) -> tuple[str, str, str]:
    """(tipo, nome, CNPJ). Só a empresa (CNPJ válido) sai com nome e documento; o CPF nunca é guardado, nem
    mascarado, e o nome da pessoa física também não."""
    digitos = re.sub(r"\D", "", doc or "")
    # o nome do MEI pode trazer o CPF do dono ("JOAO DA SILVA 12345678901"): sai
    nome = " ".join(CPF.sub("", nome or "").split())
    if len(digitos) == 14 and cnpj_valido(digitos):
        return "empresa", nome, digitos
    if digitos or re.search(r"[xX*]", doc or ""):   # CPF inteiro ou mascarado ("032.xxx.xxx-52")
        return "pessoa", "", ""
    return "sem documento", nome, ""


def historico_limpo(texto: str, tipo: str) -> str:
    """O histórico do empenho só para empresas, sem números que pareçam CPF (o de pessoa física costuma trazer o
    nome de quem viajou ou recebeu)."""
    if tipo == "pessoa":
        return ""
    return CPF.sub("***", " ".join((texto or "").split()))[:400]


# A fonte do recurso. Goiás usa a tabela do TCM-GO ("1.81.000 - Emendas Parlamentares Individuais",
# "1.82.000 - Emenda P.I Transferência Especial", "1.37.000 - Emendas Parl Ind. final definida Estados"); o resto do
# país usa a da STN (1.706/17060000 "Transferência Especial da União", 1.710 "dos Estados"). A descrição decide
# quase sempre; o código só quando ela não diz.
_STN = re.compile(r"^\s*[0-9]\.?([5-8]\d\d)\b|^\s*[0-9]([5-8]\d\d)\d{4}\b")
# TCM-GO: grupo (1 do ano, 2 superávit) + fonte de 2 dígitos + detalhamento: "1.81.000", "181.000", "2.37".
# 80 transferência especial, 81 finalidade definida e 82 bancada são emendas federais; 37, emenda estadual.
_TCMGO = re.compile(r"^\s*[12]\.?(\d\d)(?:\.\d{3})?\s*$")


def origem(codigo: str, descricao: str) -> int:
    d = sem_acento(descricao or "")
    m = _STN.match(codigo or "")
    stn = (m.group(1) or m.group(2)) if m else ""
    g = _TCMGO.match(codigo or "")
    if g and "EMENDA" not in d and g.group(1) in ("80", "81", "82", "37"):
        return EMENDA_ESTADO if g.group(1) == "37" else EMENDA_UNIAO
    if "EMENDA" in d or "TRANSFERENCIA ESPECIAL" in d or "TRANSF. ESPECIAL" in d or stn in ("706", "710"):
        if "ESTAD" in d or stn == "710":
            return EMENDA_ESTADO
        if "VEREAD" in d or "IMPOSITIVA MUNICIPAL" in d:
            return EMENDA_VEREADOR
        return EMENDA_UNIAO
    if "FUNDEB" in d:
        return FUNDEB
    if re.search(r"ORDINARI|NAO VINCULAD|IMPOSTO|PROPRI|TAXA|COSIP|CONTRIBUICAO DE ILUMINACAO|RPPS|PREVIDENCI", d):
        return PROPRIO
    if "ESTAD" in d:
        return ESTADO
    if re.search(r"UNIAO|FEDERA|\bSUS\b|FNDE|FNAS|\bFNS\b|SALARIO.EDUCACAO|PNAE|PNATE|ROYALT|COMPENSAC|CIDE", d):
        return UNIAO
    if "CREDITO" in d or "OPERAC" in d:
        return CREDITO
    if g:   # a descrição é só o detalhamento ("Atenção Primária", "PNAE"): vale o grupo da fonte no TCM-GO
        return _GRUPO_TCMGO.get(g.group(1), OUTRAS)
    return OUTRAS


# O grupo da fonte na tabela do TCM-GO (visto nas listas de fontes de Abadiânia e Anápolis em 16/12/2026).
_GRUPO_TCMGO = {**dict.fromkeys(("00", "01", "02", "03", "06", "16", "17", "51", "77"), PROPRIO),
                **dict.fromkeys(("18", "19"), FUNDEB),
                **dict.fromkeys(("07", "09", "14", "15", "20", "21", "22", "23", "29", "34", "70", "78", "95"), UNIAO),
                **dict.fromkeys(("24", "25", "26", "27", "31", "32"), ESTADO),
                "90": CREDITO}


def ehemenda(o: int) -> bool:
    return o in (EMENDA_UNIAO, EMENDA_ESTADO)


# --- arquivos ---


def arquivo_dados(robo: str, ano: int) -> Path:
    return PASTA_DADOS / f"{robo}-{ano}.csv"


def estado_do_robo(robo: str) -> Path:
    return PASTA_ESTADO / f"{robo}.csv"


def gravar_csv(arq: Path, linhas: list[dict], campos: list[str]) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    tmp.replace(arq)


def juntar(robo: str, ano: int, novas: list[Despesa], refeitos: set[int]) -> int:
    """Troca no arquivo do robô as linhas das cidades refeitas pelas novas; as outras cidades ficam."""
    arq = arquivo_dados(robo, ano)
    antigas = [r for r in ler_csv(arq) if int(r["ibge"] or 0) not in refeitos] if arq.exists() else []
    todas = antigas + [asdict(d) for d in novas]
    todas.sort(key=lambda r: (r["uf"], r["municipio"], r["data"], r["empenho"]))
    checar_cpf(todas)
    gravar_csv(arq, todas, CAMPOS)
    return len(todas)


def checar_cpf(linhas: list[dict]) -> None:
    """A checagem de 11 dígitos: nenhuma linha pode ter um CPF válido em campo nenhum."""
    from ..pagamentos import cpf_valido

    for r in linhas:
        for campo, v in r.items():
            for m in re.finditer(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)", str(v)):
                if cpf_valido(re.sub(r"\D", "", m.group(0))):
                    raise SystemExit(f"CPF no campo {campo} ({r.get('municipio')}, empenho {r.get('empenho')}): "
                                     "nada foi gravado")


def hoje() -> str:
    return date.today().isoformat()


__all__ = ["CAMPOS", "CAMPOS_ESTADO", "CPF", "Despesa", "FONTES", "Http", "SemConsulta", "chave_orgao", "credor",
           "data_iso", "ehemenda", "historico_limpo", "numero", "origem"]
