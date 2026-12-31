"""O quadro de pessoal de cada órgão (quantos servidores em cada vínculo, a soma da folha e mais) e a folha guardada.

    uv run folha-municipal quadro --robo betha [--uf SC] [--municipio ...] [--orgao prefeitura] [--limite 20]
                                  [--sortear] [--paralelo N] [--refazer] [--sem-guardar]
    uv run folha-municipal publicar-servidores [--enviar]   # confere CPF e envia a folha guardada ao bucket

Para o índice de gestão (docs/indice-gestao/metodologia.md, seção "Folha e compras dos portais"). Para cada órgão que o
robô já coleta, abre a folha inteira do último mês completo (dezembro por último: o bruto traz 13º e férias), com o
mesmo cliente do robô, guarda a folha (abaixo) e conta:
- quantos registros caem em cada grupo de vínculo: efetivo, efetivo em cargo de confiança, comissionado, temporário,
  CLT, agente político, conselho tutelar, estagiário, aposentado ou pensionista, cedido, prestador, e "indistinto"
  (o valor da RAIS, "servidor regido pelo regime jurídico único", que mistura efetivo e comissionado);
- a soma do bruto e do líquido do mês (para conferir com a despesa com pessoal que a prefeitura declara ao Tesouro);
- o subsídio do prefeito no mês e quantos registros têm bruto maior que ele (no município, o teto é o subsídio do
  prefeito: Constituição, art. 37, XI). É sinal, não prova: o bruto de muitos portais soma verbas indenizatórias,
  que ficam fora do teto;
- quantos dos que estão na folha entraram em cada mês dos últimos 36 (a data de admissão), e por grupo nos últimos 12;
- quantos estão em cada área, pela lotação (educação, saúde, assistência, obras e cidade, administração, outras);
- os valores do vínculo que o portal usa, com a contagem, para revisar a tradução;
- na Portal TP, do mesmo web service: as diárias pagas em 12 meses, a lista de cargos de confiança e a frota (EXTRAS).

Robôs: betha, nucleogov, portaltp e ipm. Na IPM vale a API aberta de pessoal (o cadastro do dia, sem captcha), que dá o
vínculo, a lotação e a admissão, mas não o salário do mês. A Fiorilli fica para depois: contar pede percorrer a
tabela página a página.

Duas saídas, com regras diferentes:
- o quadro (pipeline/referencia/folha-municipal/quadro/<robô>.csv, vai para o git): só números e categorias. Os
  valores do vínculo ("Comissionado", "Contrato prazo determinado") são categorias, não pessoas;
- a folha guardada (data/folha-municipal/servidores-mensal/<robô>/<AAAA-MM>/<ibge>-<órgão>.parquet, fora do git):
  uma linha por servidor, com nome, cargo, vínculo, lotação, admissão, situação, bruto, líquido e, na Portal TP, as
  verbas; a matrícula entra embaralhada (`pessoa`), para seguir a mesma pessoa de um mês para outro. Decisão do dono
  do projeto (20/12/2026): a folha é pública no portal de cada prefeitura (Lei 12.527/2011, art. 8º; STF, ARE
  652.777) e pode ir ao bucket público, enviada do Mac depois de passar pelo `.github/scripts/sem-cpf.py`. O CPF
  nunca é lido para o registro, nem mascarado. `--sem-guardar` só conta.

A tradução dos valores do vínculo para os grupos: pipeline/referencia/folha-municipal/vinculos.csv (valor → grupo,
revisado à mão, de um município ou de todos, com o motivo) vence; o resto passa pelas REGRAS abaixo, na ordem.

Saída: pipeline/referencia/folha-municipal/quadro/<robô>.csv, uma linha por órgão; cada rodada atualiza os órgãos
que contou e deixa os outros como estavam (`--refazer` repete só os que não ficaram "contado").
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from . import comum

PASTA = comum.PASTA_REF / "quadro"
TRADUCAO = comum.PASTA_REF / "vinculos.csv"
ROBOS = ("betha", "nucleogov", "portaltp", "ipm")
MAX_REGISTROS = 30000

GRUPOS = ["efetivo", "efetivo_comissao", "comissionado", "temporario", "clt", "politico", "conselho", "estagiario",
          "aposentado", "cedido", "prestador", "indistinto", "outros"]
# Na ordem: o primeiro que casar vence. Os valores vêm sem acento, em maiúsculas.
REGRAS = [
    ("aposentado", r"APOSENT|INATIV|PENSION|PENSAO|\bAPOS\b"),
    ("estagiario", r"ESTAGI|APRENDIZ"),
    ("conselho", r"CONSELH|HONORIF"),                     # agente honorífico: conselheiro, jurado, mesário
    ("cedido", r"CEDID|CEDEN|DISPOSI|RECEBID|PERMUTA"),
    # "\bELETIV", não "ELETIV": processo sELETIVo não é cargo eletivo
    ("politico", r"\bPREFEIT[OA]|\bVICE\b|\bSECRETARI(O|A|OS|AS)\b(?!\s+(ESCOLAR|DE\s+ESCOLA))|VEREAD|AGENTES?\s+POLIT"
                 r"|POLITIC|\bELETIV|\bELEIT|CARGO\s+ELET|MANDATO|SUBSIDIO"),
    # ACS e ACE admitidos por processo seletivo público (EC 51/2006): emprego permanente, não contrato temporário
    ("efetivo", r"\bE\.?\s?C\.?\s?(N\S{0,2}\s?)?51\b|\bACS\b.{0,5}\bACE\b|ACS\W?ACE|AGENTES?\s+COMUN"),
    # contrato por prazo indeterminado é emprego permanente, não temporário ("DETERM" casava com "INDETERMINADO" até
    # 20/12/2026): CLT, ou efetivo quando o vínculo diz estatutário
    ("efetivo", r"(INDETERM|\bP\W?IND\b).*ESTATUT|ESTATUT.*(INDETERM|\bP\W?IND\b)"),
    ("clt", r"INDETERM(?!.*\bACT\b)|\bP\W?IND\b"),
    ("comissionado", r"NAO[\s-]*EFETIV"),                 # "servidor público não efetivo" (código 35 da RAIS)
    ("efetivo", r"NAO[\s-]*COMISS"),                      # "admissão anterior a 05/10/83 (não comissionado)"
    ("comissionado", r"SEM\s+VINC\w*\.?\s+EFETIV"),
    ("clt", r"EX\W*FUN\w*\W*CONFIAN"),             # "Celetista (Ex.Fun.Confiança)", Dois Córregos-SP           # "Comissionado SEM Vinc Efetivo" (Sombrio-SC)
    # "CARGO COMISSAO - REC INTERNO" (Lagoa da Prata-MG): cargo em comissão de recrutamento limitado, só para efetivos
    ("efetivo_comissao", r"COM\s+VINC\w*\.?\s+EFETIV|ESTATUT.{0,15}COMISS|COMISS.*\bRECR?\w*\.?\s+(INTERNO|LIMITADO)"),
    ("efetivo_comissao", r"EFETIV.{0,15}COMISS?|COMISS?.{0,15}EFETIV|EFETIVO\s*-\s*F\.?C\b|FUNCAO\s+GRATIFICADA"),
    ("comissionado", r"COMISS|\bCOMIS\b|\bCC\b|LIVRE\s+NOMEA|CONFIANCA|AD\s*NUTUM|EXCLUSIVAMENTE\s+EM|REQUISITAD"),
    # REDA: Regime Especial de Direito Administrativo, o contrato temporário da Bahia
    # abreviações vistas no censo de 20/12/2026: "CONT. PRAZO DETER", "Cont. Temp.", "CONTR ADMIN"; professor
    # "convocado" (MS) e "função pública" (MG) são contratos sem concurso
    ("temporario", r"TEMPOR|CONTRAT|DETERM|EMERGENC|EXCEPCIONAL|SELETIV|\bPSS\b|\bACT\b|DESIG|\bREDA\b"
                   r"|\bCONTR?\b|\bTEMP\b|PRAZO\s+DET|CONVOCAD|FUNCAO\s+PUBLICA"),
    # agente de combate às endemias sem "contrato" no vínculo: o mesmo regime do ACS (Lei 11.350/2006)
    ("efetivo", r"COMBATE\s+(AS\s+|A\s+)?ENDEMIA"),
    ("prestador", r"AUTONOM|PRESTA|CREDENCIAD|TERCEIR|BOLSIST|\bBOLSA\b|MAIS\s+MEDIC|CONTRIB\W*INDIV|AVULSO"),
    # no RPPS só entra servidor efetivo: "Serv Efet Prev Cap", "REG JUR UNICO - RPPS", "Reg.Jur.Unico/Ipasem"
    ("efetivo", r"\bRPPS\b|PREV\w*\s+CAP|IPASEM"),
    ("efetivo", r"\bEFET\b|/EF\b|\bESTAT|ESTABILIZ"),
    ("indistinto", r"REGIME\s+JURIDICO\s+UNICO|SERVIDOR\s+REGIDO|REG\W*JUR\W*UNICO|REG\W+REGIME\s+JURIDICO"),
    # estabilitário: estável pelo art. 19 do ADCT, sem concurso, mas permanente
    ("efetivo", r"EFETIV|ESTATUT|CONCURS|ESTAVE|ESTABILITARI|PERMANENTE|CARREIRA|\bEST\.?\s*C/|EMPREGO\s+PUBLICO|\bEMP\.?\s+PUB\b"
                r"|\bRJU\b"),
    ("clt", r"\bCLT\b|\bC\.L\.T\b|CELETIST|EMPREGAD"),
]
AREAS = [
    ("educacao", r"EDUCA|ESCOL|ENSINO|CRECHE|\bCMEI|\bEMEF|\bEMEI|\bCEI\b|FUNDEB|MAGISTERIO|PROFESSOR"),
    ("saude", r"SAUDE|HOSPITA|\bUBS\b|\bPSF\b|\bESF\b|SAMU|\bFMS\b|\bCAPS\b|SANITAR|EPIDEMIO|POLICLINICA|PRONTO"),
    ("assistencia", r"ASSIST|SOCIAL|\bCRAS\b|\bCREAS\b|TUTELAR|HABITAC"),
    ("obras_cidade", r"OBRAS|INFRA|URBAN|VIACAO|TRANSPORT|LIMPEZA|SERVICOS\s+PUBLICOS|ESTRADA|RODOVI|SANEAMENT"
                     r"|ILUMINA|TRANSITO|MOBILIDADE|MEIO\s+AMBIENTE"),
    ("administracao", r"ADMINISTRA|GABINETE|FAZENDA|FINAN|PLANEJ|GOVERNO|PROCURAD|JURIDIC|CONTROL|RECURSOS\s+HUMANOS"
                      r"|GESTAO|TRIBUT|ARRECAD|ORCAMENT|COMUNICA|LICITA|COMPRAS|CAMARA|LEGISLATIV"),
]
# Outros dados do mesmo portal, quando a empresa publica (por ora, só a Portal TP): diárias pagas nos 12 meses até o
# mês da folha, o tamanho da lista de cargos de confiança e a frota (quantos veículos, quantos não são do município,
# idade mediana em anos).
EXTRAS = ["diarias_12m_n", "diarias_12m_soma", "confianca_lista", "frota_n", "frota_de_terceiros", "frota_idade_mediana"]
CAMPOS = (["uf", "municipio", "orgao", "ibge", "empresa", "robo", "situacao", "mes", "registros", "campo_vinculo",
           "campo_lotacao", "campo_admissao"] + GRUPOS +
          ["sem_vinculo", "com_bruto", "bruto_soma", "liquido_soma", "subsidio_prefeito", "acima_prefeito",
           "admitidos_12m", "admissoes_mes", "areas", "valores_vinculo"] + EXTRAS +
          ["guardadas", "colunas", "detalhe", "consultado_em", "versao"])


def _norm(s) -> str:
    return re.sub(r"\s+", " ", comum.sem_acento(str(s or "")).upper()).strip()


def _chave(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", _norm(s))


def ler_traducao() -> dict[tuple[str, str], str]:
    """{(ibge, valor): grupo}; ibge vazio vale para todos os órgãos."""
    return {((r.get("ibge") or "").strip(), _norm(r["valor"])): r["grupo"] for r in comum.ler_csv(TRADUCAO)
            if r.get("grupo") in GRUPOS}


# Cargo em comissão só para direção, chefia e assessoramento (Constituição, art. 37, V)
CARGO_DE_CHEFIA = (r"ASSESS|\bASS\.?\s+(DE|ESP|TEC)|ASSISTENTE\s+(ESPECIAL|DE\s+GABINETE|EXECUTIVO|DE\s+GOVERNO)"
                   r"|DIRET|CHEF|COORDEN|GERENT|GERENC|SUPERINTEND|SECRETARI(O|A)?\b(?!\s+(ESCOLAR|DE\s+ESCOLA))"
                   r"|SUPERVIS|ADJUNT|OUVIDOR|CONTROLAD|GABINETE|DIRIGENT|ENCARREG|GESTOR|SUBPREFEIT|PRESIDENT"
                   r"|ADMINISTRADOR\s+REGIONAL|PROCURADOR"
                   # símbolos de cargo em comissão: "CAS-3" em Cruzeiro do Sul-AC (assessoramento, lotação "nomeados")
                   r"|\b(CAS|DAS|CC)\s?-?\s?\d"
                   # nome genérico ("CARGO EM COMISSAO" em Lagoa Vermelha-RS, "CARGO CONFIANCA - 02" em Santa Rosa-RS):
                   # não diz a função, então não conta como cargo fora de chefia
                   r"|COMISS|CONFIAN|\bCC\b"
                   # abreviações: "DIR. TÉCNICO", "ENC. PROG.", "COORD PEDAG", "SEC MUNICIPAL SAUDE", "DIVISÃO DE APOIO"
                   r"|\bDIR\b|\bENC\b|\bCOORD|\bSEC\.?\s+(MUN|DE\b|EXEC|ADJ|GERAL)|DIVISAO|DEPARTAMENTO|\bDEPTO\b")


def grupo(valor: str, traducao: dict | None = None, ibge: str = "", cargo: str | None = None) -> str:
    """O grupo do valor do vínculo. Com o `cargo`, o "servidor público não efetivo" (o código 35 da RAIS, que junta
    comissionados e contratados por lei especial) é comissionado só em cargo de chefia; nos outros, temporário. Em
    Içara-SC, dos 712 "não efetivos", 400 eram professores ACT e quase todo o resto, equipe do PSF (20/12/2026)."""
    v = _norm(valor)
    if not v:
        return ""
    if traducao:
        for chave in ((ibge, v), ("", v)):
            if chave in traducao:
                return traducao[chave]
    for g, rx in REGRAS:
        if re.search(rx, v):
            if g == "comissionado" and cargo is not None and re.search(r"NAO[\s-]*EFETIV", v) and "COMISS" not in v:
                c = _norm(cargo)
                return "indistinto" if not c else "comissionado" if re.search(CARGO_DE_CHEFIA, c) else "temporario"
            return g
    return "outros"


def area(lotacao: str) -> str:
    v = _norm(lotacao)
    if not v:
        return ""
    for a, rx in AREAS:
        if re.search(rx, v):
            return a
    return "outras"


def mes_de(valor) -> str | None:
    """'AAAA-MM' de uma data como os portais escrevem: 31/01/2020, 2020-01-31, 2020-01-31T00:00:00, 01/2020."""
    s = str(valor or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-\d{2}", s) or re.match(r"\d{1,2}/(\d{1,2})/(\d{4})", s) or \
        re.match(r"(\d{1,2})/(\d{4})$", s)
    if not m:
        return None
    a, b = m.groups()
    ano, mes = (int(a), int(b)) if len(a) == 4 else (int(b), int(a))
    return f"{ano}-{mes:02d}" if 1900 < ano < 2100 and 1 <= mes <= 12 else None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _sim(v) -> bool:
    return _norm(v) in ("SIM", "S", "TRUE", "1", "X")


def achar_campo(chaves: list[str], rx: str | list[str], rotulos: dict[str, str] | None = None) -> str | None:
    """A primeira chave cujo nome (ou rótulo) casa com o padrão, comparado sem acento e sem espaço. Numa lista de
    padrões, o primeiro padrão que achar alguma chave vence. Coluna de valor nunca vale: em Capixaba-AC, a Betha tem
    "valorGeralRegimeGeral" ("Valor geral RGPS R$"), que casava com REGIME e virava o vínculo (20/12/2026)."""
    chaves = [k for k in chaves if not (re.match(r"VALOR|VL[A-Z]|TOTAL", _chave(k))
                                        or (rotulos and "R$" in str(rotulos.get(k, ""))))]
    for padrao in [rx] if isinstance(rx, str) else rx:
        for k in chaves:
            if re.search(padrao, _chave(k)) or (rotulos and re.search(padrao, _chave(rotulos.get(k, "")))):
                return k
    return None


def escolher_mes(totais: list[tuple[tuple[int, int], int]], preferido: str | None = None
                 ) -> tuple[tuple[int, int], int]:
    """Dos últimos meses (do mais novo ao mais velho) com o total de registros, o `preferido` (o último mês em que o
    robô achou os eleitos pagos) ou o mais novo; em qualquer caso, com pelo menos metade do maior. O mês corrente pode
    estar pela metade: em 20/12/2026, Jaguariaíva tinha um registro em dezembro e Itaguara, sem o prefeito."""
    maior = max(t for _, t in totais)
    if not maior:
        raise comum.SemConsulta("nenhum registro nos últimos meses")
    bons = [x for x in totais if x[1] >= maior / 2]
    # dezembro por último: o bruto de dezembro traz 13º e férias (em Mandaguaçu, 60 servidores "acima do prefeito" e,
    # em Jaguariaíva, a folha do mês dava 1,9 vez o gasto mensal declarado); a contagem por vínculo quase não muda
    bons = [x for x in bons if x[0][1] != 12] or bons
    return next((x for x in bons if f"{x[0][0]}-{x[0][1]:02d}" == preferido), bons[0])


def _mes_do_estado(o: dict) -> str | None:
    m = (o.get("ultimo_mes") or "")[:7]
    return m if re.fullmatch(r"\d{4}-\d{2}", m) else None


RX_VINCULO = comum.COLUNAS["vinculo"].pattern
RX_ADMISSAO_TIPO = r"TIPOADMISS|FORMAINVESTID|FORMADEINVESTID|TIPODEADMISS"
RX_ADMISSAO_DATA = r"^DATA(DE)?ADMISS|^DTADMISS|^ADMISSAO$|^DATAADMISSAO"
RX_LOTACAO = [r"LOTAC", r"SECRETARIA", r"DEPARTAMENTO|DIVISAO", r"ORGANOGRAMA", r"LOCALDETRAB|LOCALTRAB",
              r"CENTRODECUSTO|CENTROCUSTO"]
RX_EFETIVO_COMISSAO = r"EFETIVOEMCARGOCOMISS|EFETIVOEMCOMISS"


@dataclass
class Folha:
    """A folha de um mês de um órgão, na memória. Cada registro: vinculo, bruto, liquido, admissao, lotacao, cargo,
    efetivo_comissao, id (para não contar duas vezes)."""
    mes: str
    registros: list[dict]
    colunas: list[str] = field(default_factory=list)
    campos: dict[str, str] = field(default_factory=dict)   # {"vinculo": nome no portal, "lotacao": ..., "admissao": ...}
    detalhe: str = ""
    faltando: int = 0                     # registros do mês que a leitura não alcançou (sem valor no filtro)
    efetivo_comissao: int | None = None   # quando o "efetivo em cargo comissionado" só está no filtro: o total
    extras: dict = field(default_factory=dict)   # colunas de EXTRAS
    fonte: str = ""                              # o endereço público da consulta (vai junto da folha guardada)


def contar(folha: Folha, traducao: dict | None = None, ibge: str = "") -> dict:
    """Só números: a lista de registros é descartada aqui."""
    pessoas: dict = {}
    for i, r in enumerate(folha.registros):
        k = r.get("id") or i
        p = pessoas.get(k)
        if p is None:
            pessoas[k] = dict(r)
        else:  # mais de uma linha da mesma pessoa no mês: soma os valores, mantém o resto da primeira
            for c in ("bruto", "liquido"):
                if r.get(c) is not None:
                    p[c] = (p.get(c) or 0) + r[c]
    folha.registros = []
    out = {g: 0 for g in GRUPOS} | {"sem_vinculo": folha.faltando}
    valores, areas, adm_mes, adm_grupo = Counter(), Counter(), Counter(), Counter()
    bruto = liquido = 0.0
    com_bruto = com_liquido = 0
    prefeito = [p["bruto"] for p in pessoas.values() if p.get("bruto") and comum.mandato(p.get("cargo") or "") == "prefeito"]
    subsidio = max(prefeito) if prefeito else None
    acima = 0
    try:
        ano, mes = map(int, folha.mes[:7].split("-"))
        ref = ano * 12 + mes
    except ValueError:
        ref = None
    for p in pessoas.values():
        v = (p.get("vinculo") or "").strip()
        g = grupo(v, traducao, ibge, p.get("cargo") or "") if v else ""
        if g == "efetivo" and p.get("efetivo_comissao"):
            g = "efetivo_comissao"
        if g:
            out[g] += 1
            valores[v[:80]] += 1
        else:
            out["sem_vinculo"] += 1
        if p.get("bruto") is not None:
            com_bruto += 1
            bruto += p["bruto"]
            if subsidio and p["bruto"] > subsidio + 0.005 and g != "politico" and \
                    comum.mandato(p.get("cargo") or "") not in ("prefeito", "vice-prefeito"):
                acima += 1
        if p.get("liquido") is not None:
            liquido += p["liquido"]
            com_liquido += 1
        a = area(p.get("lotacao") or "")
        areas[a or "sem_lotacao"] += 1
        m = mes_de(p.get("admissao"))
        if m and ref:
            dist = ref - (int(m[:4]) * 12 + int(m[5:]))
            if 0 <= dist < 36:
                adm_mes[m] += 1
            if 0 <= dist < 12:
                adm_grupo[g or "sem_vinculo"] += 1
    if folha.efetivo_comissao:   # contado pelo filtro: sai dos efetivos (é efetivo, no cargo de confiança)
        n = min(folha.efetivo_comissao, out["efetivo"])
        out["efetivo"] -= n
        out["efetivo_comissao"] += n
    out.update({
        "registros": len(pessoas) + folha.faltando, "com_bruto": com_bruto,
        "bruto_soma": round(bruto, 2) if com_bruto else "", "liquido_soma": round(liquido, 2) if com_liquido else "",
        "subsidio_prefeito": round(subsidio, 2) if subsidio else "", "acima_prefeito": acima if subsidio else "",
        "admitidos_12m": json.dumps(dict(adm_grupo), ensure_ascii=False) if adm_grupo else "",
        "admissoes_mes": json.dumps(dict(sorted(adm_mes.items())), ensure_ascii=False) if adm_mes else "",
        "areas": json.dumps(dict(areas.most_common()), ensure_ascii=False),
        # mais de 60 valores diferentes não é uma lista de categorias: aí os valores não são gravados
        "valores_vinculo": json.dumps(dict(valores.most_common(40)), ensure_ascii=False) if len(valores) <= 60
        else json.dumps({"(valores demais)": len(valores)}),
        "mes": folha.mes, "colunas": "; ".join(folha.colunas), "detalhe": folha.detalhe,
        "campo_vinculo": folha.campos.get("vinculo", ""), "campo_lotacao": folha.campos.get("lotacao", ""),
        "campo_admissao": folha.campos.get("admissao", ""),
    } | {k: folha.extras.get(k, "") for k in EXTRAS})
    return out


# --- a folha guardada (com nome) ---

PASTA_SERVIDORES = comum.PASTA_DADOS / "servidores-mensal"
CAMPOS_SERVIDOR = ["uf", "municipio", "orgao", "ibge", "robo", "empresa", "competencia", "pessoa", "nome", "cargo",
                   "vinculo", "grupo", "unidade", "lotacao", "area", "admissao", "situacao", "bruto", "liquido",
                   "salario_base", "verbas", "fonte", "consultado_em"]
_LETRAS = "abcdefghijklmnopqrstuvwxyz"


def pessoa(o: dict, matricula) -> str:
    """A chave da pessoa no órgão, a mesma de um mês para outro: a matrícula embaralhada, só com letras. A matrícula
    pública não é segredo; o embaralhamento é para que uma matrícula de 11 dígitos não pareça CPF na conferência que
    roda antes de enviar ao bucket (`.github/scripts/sem-cpf.py`). Sem matrícula, vazio."""
    if matricula in (None, ""):
        return ""
    d = hashlib.blake2b(f"{o.get('ibge')}|{o.get('orgao')}|{matricula}".encode(), digest_size=10).digest()
    return "".join(_LETRAS[b % 26] for b in d)


def data_iso(valor) -> str:
    """'AAAA-MM-DD' de 31/01/2020, 2020-01-31 ou 2020-01-31T00:00:00; vazio se não for data."""
    t = str(valor or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t) or re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if not m:
        return ""
    a, b, c = m.groups()
    ano, mes, dia = (int(a), int(b), int(c)) if len(a) == 4 else (int(c), int(b), int(a))
    try:
        return date(ano, mes, dia).isoformat()
    except ValueError:
        return ""


_ONZE = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[\s.-]?\s?\d{2}(?!\d)")


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return all((sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 == int(d[n]) for n in (9, 10))


def _limpo(x) -> str:
    """Espaços em um só e, por garantia, "[CPF]" no lugar de 11 dígitos que conferem como CPF. Os outros 11 dígitos
    ficam: são o código da despesa na lotação (Anchieta-ES) ou o número do processo no cargo (Terra Roxa-PR)."""
    t = re.sub(r"\s+", " ", str(x or "")).strip()
    return _ONZE.sub(lambda m: "[CPF]" if cpf_valido(re.sub(r"\D", "", m.group(0))) else m.group(0), t)


def gravar_servidores(robo: str, o: dict, folha: Folha, traducao: dict | None = None, pasta=None,
                      hoje: str | None = None):
    """Grava a folha do mês do órgão, uma linha por registro, em
    data/folha-municipal/servidores-mensal/<robô>/<AAAA-MM>/<ibge>-<órgão>.parquet. Devolve o caminho (None se não
    houver o que gravar). O CPF nunca entra: os leitores não o copiam para o registro."""
    import csv

    import duckdb
    if not folha.registros or not re.fullmatch(r"\d{4}-\d{2}", folha.mes):
        return None
    hoje = hoje or date.today().isoformat()
    ibge = str(o.get("ibge") or "")
    linhas = []
    for r in folha.registros:
        v = _limpo(r.get("vinculo"))
        g = grupo(v, traducao, ibge, r.get("cargo") or "") if v else ""
        if g == "efetivo" and r.get("efetivo_comissao"):
            g = "efetivo_comissao"
        linhas.append({
            "uf": o.get("uf", ""), "municipio": o.get("municipio", ""), "orgao": o.get("orgao", ""), "ibge": ibge,
            "robo": robo, "empresa": o.get("empresa") or robo, "competencia": folha.mes,
            "pessoa": pessoa(o, r.get("id")), "nome": _limpo(r.get("nome")), "cargo": _limpo(r.get("cargo")),
            "vinculo": v, "grupo": g, "unidade": _limpo(r.get("unidade")), "lotacao": _limpo(r.get("lotacao")),
            "area": area(r.get("lotacao") or ""), "admissao": data_iso(r.get("admissao")),
            "situacao": _limpo(r.get("situacao")), "bruto": r.get("bruto"), "liquido": r.get("liquido"),
            "salario_base": r.get("salario_base"),
            "verbas": _limpo(json.dumps(r["verbas"], ensure_ascii=False)) if r.get("verbas") else "",
            "fonte": folha.fonte, "consultado_em": hoje})
    destino = (pasta or PASTA_SERVIDORES) / robo / folha.mes / f"{ibge}-{o.get('orgao', '')}.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_csv, tmp_pq = destino.with_name(destino.name + ".csv.tmp"), destino.with_name(destino.name + ".tmp")
    with tmp_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_SERVIDOR)
        w.writeheader()
        w.writerows(linhas)
    numeros = ", ".join(f"TRY_CAST({c} AS DOUBLE) AS {c}" for c in ("bruto", "liquido", "salario_base"))
    lit = (lambda x: "'" + str(x).replace("'", "''") + "'")
    con = duckdb.connect()
    try:
        con.execute(f"COPY (SELECT * REPLACE ({numeros}) FROM read_csv({lit(tmp_csv)}, header=true, all_varchar=true))"
                    f" TO {lit(tmp_pq)} (FORMAT parquet, COMPRESSION zstd)")
    finally:
        con.close()
        tmp_csv.unlink(missing_ok=True)
    tmp_pq.replace(destino)
    return destino


def _texto(r: dict) -> list[str]:
    return [k for k, v in r.items() if isinstance(v, str) and re.search(r"[A-Za-zÀ-ÿ]", v)]


# --- Betha ---

def ler_betha(o: dict) -> Folha:
    """A linha da Betha só traz as colunas da tabela ("tabular"); o que está só no filtro (o vínculo em Cruz Machado,
    a lotação e a matrícula em quase todas) é contado pelo filtro: um pedido por valor do vínculo, e a linha recebe o
    valor do pedido."""
    from .robos import betha
    b = betha.Betha()
    portal, do_link = betha.ler_link(o["link"])
    hoje = date.today()

    def meses_de(consulta):
        c = b.campos(portal, consulta)
        if not c:
            return c, []
        # meses depois do atual ficam de fora: Jaguariaíva tinha 01/2027 e 02/2027, com 1 e 3 registros, em 20/12/2026
        return c, sorted((m for m in (betha._mes(x) for x in b.valores(portal, consulta, c["competencia"]))
                          if m and m <= (hoje.year, hoje.month)), reverse=True)

    # a consulta gravada no estado primeiro; sem meses, a que o robô acha pelo link (em 10 prefeituras do Acre, a
    # gravada, 191823 em Capixaba, não respondia; a do link, 33451, tinha 264 meses, 20/12/2026)
    consulta = int(o["consulta"]) if str(o.get("consulta") or "").isdigit() else None
    c, meses = meses_de(consulta) if consulta else (None, [])
    if not meses:
        achada, _ = b.achar_consulta(portal, do_link or b.incorporada(portal, o["link"]))
        if achada and achada != consulta:
            consulta = achada
            c, meses = meses_de(consulta)
    if not c:
        raise comum.SemConsulta(f"consulta {consulta} sem cargo, valor e mês")
    if not meses:
        raise comum.SemConsulta("sem mês publicado")
    filtros = b.api(portal, f"/consulta/{consulta}/filtros") or []
    tabular = b.api(portal, f"/consulta/{consulta}/tabular") or []
    rot = {f["key"]: (f.get("label") or (f.get("propriedade") or {}).get("title") or f["key"]) for f in filtros + tabular}
    na_linha = list(dict.fromkeys(f["key"] for f in tabular))
    so_filtro = [k for k in dict.fromkeys(f["key"] for f in filtros) if k not in na_linha]
    pref = _mes_do_estado(o)
    olhar = meses[:3] + [m for m in meses[3:] if m == pref]
    totais = []
    for ano, mes in olhar:
        r = b.api(portal, f"/busca-textual/{consulta}?offset=0&limit=1&hiperlink=false",
                  {c["competencia"]: [f"{mes:02d}/{ano}"]}) or {}
        totais.append(((ano, mes), int(r.get("totalHits") or 0)))
    primeiro = escolher_mes(totais, pref)
    maior = max(t for _, t in totais)
    candidatos = [primeiro] + [x for x in totais if x != primeiro and x[1] >= maior / 2]
    k_vinc = achar_campo(na_linha, RX_VINCULO, rot) or achar_campo(na_linha, RX_ADMISSAO_TIPO, rot)
    k_vinc_f = None if k_vinc else (achar_campo(so_filtro, RX_VINCULO, rot) or achar_campo(so_filtro, RX_ADMISSAO_TIPO, rot))
    k_lot = achar_campo(na_linha, RX_LOTACAO, rot)
    k_adm = achar_campo(na_linha, RX_ADMISSAO_DATA, rot)
    k_efc = achar_campo(na_linha, RX_EFETIVO_COMISSAO, rot)
    k_efc_f = None if k_efc else achar_campo(so_filtro, RX_EFETIVO_COMISSAO, rot)
    k_mat = achar_campo(na_linha, r"^MATRICULA$|^MATRICULASERVIDOR$", rot)
    k_uni = achar_campo(na_linha, [r"^ORGAO$", r"^NOMEENTIDADE$|^ENTIDADE$"], rot)

    def registro(r, vinculo=None):
        return {"vinculo": vinculo if vinculo is not None else (str(r.get(k_vinc) or "") if k_vinc else ""),
                "bruto": betha._num(r.get(c["bruto"])) if c.get("bruto") else None,
                "liquido": betha._num(r.get(c["liquido"])) if c.get("liquido") else None,
                "admissao": r.get(k_adm) if k_adm else None, "lotacao": r.get(k_lot) if k_lot else "",
                "cargo": str(r.get(c["cargo"]) or ""), "efetivo_comissao": _sim(r.get(k_efc)) if k_efc else False,
                "id": r.get(k_mat) if k_mat else None, "nome": r.get(c["nome"]) if c.get("nome") else "",
                "situacao": r.get(c["situacao"]) if c.get("situacao") else "", "unidade": r.get(k_uni) if k_uni else ""}

    valores_vinc = b.valores(portal, consulta, k_vinc_f) if k_vinc_f else []

    def ler_mes(ano, mes, total):
        comp = {c["competencia"]: [f"{mes:02d}/{ano}"]}
        regs, faltando, detalhe = [], 0, f"consulta {consulta}"
        if k_vinc_f:
            for v in valores_vinc:
                regs += [registro(r, str(v)) for r in b.linhas(portal, consulta, comp | {k_vinc_f: [v]})]
            faltando = max(total - len(regs), 0)
            detalhe += f"; vínculo contado pelo filtro ({faltando} registros sem valor de vínculo)"
        else:
            regs = [registro(r) for r in b.linhas(portal, consulta, comp)]
        return comp, regs, faltando, detalhe

    # o mês pode vir com o valor zerado (em 20/12/2026, 15 prefeituras da Betha tinham novembro com mais da metade dos
    # servidores com bruto 0, Dourados-MS inteira); tenta o mês seguinte da lista uma vez. Se também vier zerado, o
    # portal não publica o valor (Toropi-RS: zero também em outubro e setembro), e o detalhe diz isso
    pulado = ""
    for (ano, mes), total in candidatos[:2]:
        if total > MAX_REGISTROS:
            raise comum.SemConsulta(f"{total} registros no mês, acima do limite da contagem")
        comp, regs, faltando, detalhe = ler_mes(ano, mes, total)
        zerados = sum(1 for r in regs if not r["bruto"]) if c.get("bruto") else 0
        if not regs or zerados <= len(regs) / 2:
            break
        pulado = f"{mes:02d}/{ano}"
    detalhe += f"; {pulado} veio com o bruto zerado" if pulado and zerados <= len(regs) / 2 else ""
    detalhe += f"; valor zerado no portal: {zerados} de {len(regs)}" if regs and zerados > len(regs) / 2 else ""
    efc_filtro = None
    if k_efc_f:
        sim = [v for v in b.valores(portal, consulta, k_efc_f) if _sim(v)]
        efc_filtro = sum(int((b.api(portal, f"/busca-textual/{consulta}?offset=0&limit=1&hiperlink=false",
                                    comp | {k_efc_f: [v]}) or {}).get("totalHits") or 0) for v in sim)
    k_v = k_vinc or k_vinc_f
    return Folha(f"{ano}-{mes:02d}", regs, [rot[k] for k in dict.fromkeys(na_linha + so_filtro)],
                 {"vinculo": rot.get(k_v, "") + (" (filtro)" if k_vinc_f else ""), "lotacao": rot.get(k_lot, ""),
                  "admissao": rot.get(k_adm, "")}, detalhe, faltando, efc_filtro,
                 fonte=betha.PORTAL.format(portal=portal, consulta=consulta))


# --- Portal TP ---

def ler_portaltp(o: dict) -> Folha:
    from .robos import portaltp
    p = portaltp.PortalTP(portaltp.host_do_link(o["link"]))
    candidatos = []
    if re.fullmatch(r"\d{4}-\d{2}", o.get("ultimo_mes") or ""):
        candidatos.append(tuple(map(int, o["ultimo_mes"].split("-"))))
    candidatos += [m for m in portaltp._meses_para_tras(date.today(), 8) if m not in candidatos]
    candidatos = [m for m in candidatos if m[1] != 12] + [m for m in candidatos if m[1] == 12]   # ver escolher_mes
    # dois meses com folha, para não ficar com uma folha avulsa: em Canavieiras-BA, outubro/2026 tinha só 6 pessoas
    lidos = {}
    for m in candidatos:
        regs = p.mes(*m)
        if regs:
            lidos[m] = regs
            if len(lidos) == 2:
                break
    if not lidos:
        raise comum.SemConsulta("nenhum mês com folha nos últimos 8")
    (ano, mes), _ = escolher_mes([(m, len(r)) for m, r in lidos.items()], _mes_do_estado(o))
    regs = lidos[(ano, mes)]
    chaves = sorted({k for r in regs[:50] for k in _texto(r) if not re.match(r"(nome|valor)_rem\d+", k)})
    k_vinc = achar_campo(chaves, RX_VINCULO) or achar_campo(chaves, RX_ADMISSAO_TIPO)
    k_lot = achar_campo(chaves, RX_LOTACAO) or ("local" if "local" in chaves else None)
    k_adm = achar_campo(sorted({k for r in regs[:50] for k in r}), RX_ADMISSAO_DATA)
    out = [{"vinculo": str(r.get(k_vinc) or "") if k_vinc else "", "bruto": portaltp.bruto(r),
            "liquido": portaltp.verba(r, r"l[ií]quid"), "admissao": r.get(k_adm) if k_adm else None,
            "lotacao": r.get(k_lot) if k_lot else "", "cargo": str(r.get("cargo") or ""),
            "id": r.get("matricula") or None, "nome": r.get("nome"), "situacao": r.get("situacao"),
            "unidade": r.get("unidade_gestora"), "verbas": _verbas_portaltp(r)} for r in regs]
    return Folha(f"{ano}-{mes:02d}", out, chaves, {"vinculo": k_vinc or "", "lotacao": k_lot or "", "admissao": k_adm or ""},
                 extras=extras_portaltp(p, ano, mes), fonte=portaltp.FONTE.format(host=p.host))


def _verbas_portaltp(r: dict) -> dict:
    """As verbas do mês com nome e valor ("Salario Base", "Indenizacoes", "Abate Teto"...): é o que permite separar o
    que conta para o teto."""
    from .robos import portaltp
    out = {}
    for i in range(1, 41):
        nome, valor = r.get(f"nome_rem{i:02d}"), portaltp._num(r.get(f"valor_rem{i:02d}"))
        if nome and valor:
            out[str(nome).strip()] = round(out.get(str(nome).strip(), 0) + valor, 2)
    return out


def _ws(p, op: str, **q) -> list[dict]:
    """Uma operação do web service da Portal TP (`/api/transparencia.asmx/<op>`), que devolve JSON dentro de XML."""
    import xml.etree.ElementTree as ET
    from urllib.parse import urlencode
    st, corpo = p.http.chamar(f"https://{p.host}/api/transparencia.asmx/{op}" + (f"?{urlencode(q)}" if q else ""))
    if st >= 400:
        raise ConnectionError(f"{op}: {st}")
    d = json.loads(ET.fromstring(corpo).text or "[]")
    return d if isinstance(d, list) else []


def extras_portaltp(p, ano: int, mes: int) -> dict:
    """Diárias, cargos de confiança e frota, do mesmo web service da folha. Cada um que falhar fica em branco.

    - json_diarias?ano&mes: uma linha por pagamento de diária (elemento 3.3.90.14), com o valor; "Anulação" desconta.
    - json_cargos_confianca?ano&mes: a lista dos cargos de confiança ocupados no mês (confere com o vínculo da folha:
      em 20/12/2026, Pedro Canário-ES tinha 152 na lista e 155 comissionados na folha; Baixo Guandu-ES, 703 e 689).
    - json_frota_veiculos: os veículos, com o ano de fabricação e a propriedade ("Compõe o Patrimônio do Município"
      ou locado/cedido).
    O `json_obras`, apesar do nome, devolve todos os empenhos do mês e fica de fora."""
    from .robos import portaltp
    out = {}
    try:
        n, soma, meses = 0, 0.0, 0
        for a, m in portaltp._meses_para_tras(date(ano, mes, 1), 12):
            regs = _ws(p, "json_diarias", ano=a, mes=m)
            meses += bool(regs)
            for r in regs:
                v = portaltp._num(r.get("valor")) or 0.0
                anula = "ANULA" in _norm(r.get("especie"))
                n += 0 if anula else 1
                soma += -abs(v) if anula else v
        if meses:
            out |= {"diarias_12m_n": n, "diarias_12m_soma": round(soma, 2)}
    except (ConnectionError, ValueError, OSError):
        pass
    try:
        regs = _ws(p, "json_cargos_confianca", ano=ano, mes=mes)
        if regs:
            out["confianca_lista"] = len({r.get("matricula") or i for i, r in enumerate(regs)})
    except (ConnectionError, ValueError, OSError):
        pass
    try:
        regs = _ws(p, "json_frota_veiculos")
        if regs:
            idades = sorted(ano - int(r["ano_fabricacao"]) for r in regs
                            if str(r.get("ano_fabricacao") or "").isdigit() and 1950 < int(r["ano_fabricacao"]) <= ano + 1)
            out |= {"frota_n": len(regs),
                    "frota_de_terceiros": sum(1 for r in regs if not re.search(r"PATRIMONIO|PROPRI", _norm(r.get("propriedade")))
                                              and _norm(r.get("propriedade"))),
                    "frota_idade_mediana": max(idades[len(idades) // 2], 0) if idades else ""}
    except (ConnectionError, ValueError, OSError):
        pass
    return out


# --- Núcleo Gov (e Megasoft) ---

# folhas que não são a mensal (no servidores_cnt de São Luís de Montes Belos há até uma "DIARIA")
NAO_MENSAL = re.compile(r"13|DECIMO|AUXILIO|FERIAS|RESCIS|ADIANT|COMPLEMENT|ABONO|DIARIA")
LEGISLATIVO = re.compile(r"CAMARA|LEGISLATIV")


def orgaos_nucleogov(ng, modulo: str, orgao: str) -> list[str | None]:
    """Os órgãos da folha a ler. O servidores_cnt (e o frl) mostra por padrão só o órgão principal ("orgao_filtrado")
    e deixa de fora os fundos: em Itaberaí, em 20/12/2026, a prefeitura tinha 405 registros e o fundo do FUNDEB, 850.
    A prefeitura é tudo o que não é Câmara; a Câmara, só ela. [None] quando o módulo não separa por órgão."""
    if modulo not in ("servidores_cnt", "servidores_frl"):
        return [None]
    lista = ng.um(f"{modulo}/listarOrgaos")
    if not isinstance(lista, list) or not lista:
        return [None]
    quer_camara = orgao == "camara"
    ids = [str(x["id"]) for x in lista if isinstance(x, dict) and x.get("id") is not None
           and bool(LEGISLATIVO.search(_norm(x.get("valor")))) == quer_camara]
    return ids or [None]


def ler_nucleogov(o: dict) -> Folha:
    from .robos import megasoft, nucleogov
    if "/recursos-humanos" in (o.get("link") or ""):
        raise comum.SemConsulta("portal novo (Supabase): a contagem ainda não lê")
    # pausa maior que a do robô: a contagem pede muito mais (todos os órgãos, três meses), e em 20/12/2026, com 3 em
    # paralelo, nove portais passaram a responder vazio por um tempo (por isso a Núcleo Gov vai uma cidade por vez)
    ng = nucleogov.NucleoGov(nucleogov.base_do_link(o["link"]), comum.Http(pausa=1.0))
    try:
        modulo, primeira = nucleogov.achar_modulo(ng)
    except nucleogov.Recusado as recusa:
        ng = nucleogov.achar_megasoft(o, None)
        if not ng:
            raise comum.SemConsulta(f"{recusa}; e não há portal Megasoft que confirme o órgão") from None
        modulo, primeira = "megasoft-direto", None
    regs = []
    if modulo.startswith("megasoft"):
        ult = ng.ultimo_megasoft()
        if not ult:
            raise comum.SemConsulta("megasoft: nenhum mês com folha paga")
        totais = []
        for ano, mes in megasoft._antes(*ult, 3):
            r = ng.um("megasoft/servidores", ano=str(ano), mes=f"{mes:02d}", pagina=1, tamanhoDaPagina=1) or {}
            totais.append(((ano, mes), int(r.get("total") or 0)))
        (ano, mes), _ = escolher_mes(totais, _mes_do_estado(o))
        pagina = 1
        while len(regs) < MAX_REGISTROS:
            r = ng.um("megasoft/servidores", ano=str(ano), mes=f"{mes:02d}", pagina=pagina,
                      tamanhoDaPagina=megasoft.PAGINA) or {}
            d = r.get("registros") or []
            regs += d
            if len(d) < megasoft.PAGINA or pagina * megasoft.PAGINA >= int(r.get("total") or 0):
                break
            pagina += 1
        regs = [x for x in regs if "NAO PAGO" not in _norm(x.get("situacaoPagamento"))]
        detalhe = f"módulo {modulo}"
    else:
        um = (primeira or {}).get("ultimoMes") or {}
        if not um.get("ano"):
            raise comum.SemConsulta(f"{modulo}: a API não diz o último mês")
        orgaos = orgaos_nucleogov(ng, modulo, o["orgao"])
        filtro = (lambda oid: {"orgao": oid} if oid else {})
        totais = []
        for ano, mes in megasoft._antes(int(um["ano"]), int(um["mes"]), 3):
            t = sum(int((ng.um(f"{modulo}/listar", ano=str(ano), mes=f"{mes:02d}", limit="0, 1", **filtro(oid))
                         or {}).get("total") or 0) for oid in orgaos)
            totais.append(((ano, mes), t))
        (ano, mes), _ = escolher_mes(totais, _mes_do_estado(o))
        for oid in orgaos:
            ini = 0
            while ini < MAX_REGISTROS and len(regs) < MAX_REGISTROS:
                r = ng.um(f"{modulo}/listar", ano=str(ano), mes=f"{mes:02d}", limit=f"{ini}, 500", **filtro(oid)) or {}
                d = r.get("dados") or []
                regs += d
                ini += 500
                if not d or ini >= int(r.get("total") or 0):
                    break
        regs = [x for x in regs if not NAO_MENSAL.search(_norm(x.get("tipo_folha") or x.get("tipo") or ""))]
        detalhe = f"módulo {modulo}" + (f", {len(orgaos)} órgãos" if orgaos != [None] else "")
    chaves = sorted({k for r in regs[:50] for k in _texto(r)} - {"nome", "cpf", "cpf_mascarado"})
    k_vinc = achar_campo(chaves, RX_VINCULO) or achar_campo(chaves, RX_ADMISSAO_TIPO)
    k_lot = achar_campo(chaves, RX_LOTACAO)
    k_adm = achar_campo(sorted({k for r in regs[:50] for k in r}), RX_ADMISSAO_DATA)
    out = [{"vinculo": str(r.get(k_vinc) or "") if k_vinc else "",
            "bruto": _num(r.get("total_proventos", r.get("proventos"))),
            "liquido": _num(r.get("total_liquido", r.get("liquido", r.get("totalLiquido")))),
            "admissao": r.get(k_adm) if k_adm else None, "lotacao": r.get(k_lot) if k_lot else "",
            "cargo": str(r.get("cargo") or ""), "id": r.get("matricula") or r.get("chave"), "nome": r.get("nome"),
            "situacao": r.get("situacao") or r.get("situacao_servidor"), "unidade": r.get("orgao")} for r in regs]
    try:
        fonte = ng.fonte(modulo)
    except (KeyError, AttributeError, TypeError):
        fonte = ng.base
    return Folha(f"{ano}-{mes:02d}", out, chaves, {"vinculo": k_vinc or "", "lotacao": k_lot or "", "admissao": k_adm or ""},
                 detalhe, fonte=fonte)


# --- IPM (API aberta de pessoal: o cadastro do dia) ---

def ler_ipm(o: dict) -> Folha:
    from . import ipm_salario_base as isb
    host = urlsplit(o.get("link") or "").hostname or ""
    if not host.endswith(".atende.net"):
        raise comum.SemConsulta(f"link fora do atende.net: {o.get('link')}")
    fonte = f"https://{host}{isb.ROTA}"
    regs, pagina = [], 1
    while len(regs) < MAX_REGISTROS:
        d = isb.ler_pagina(fonte, pagina)
        regs += d.get("registros") or []
        if pagina >= int(d.get("totalPaginas") or 0):
            break
        pagina += 1
        time.sleep(1.25)   # o mesmo ritmo do ipm-salario-base
    isb.validar_entidades({str(r.get("entidade") or "").strip() for r in regs}, o)
    regs = [r for r in regs if isb.tipo_entidade(str(r.get("entidade") or "")) == o["orgao"]]
    if not regs:
        raise comum.SemConsulta(f"a API de pessoal não tem entidade do tipo {o['orgao']}")
    chaves = sorted({k for r in regs[:50] for k in _texto(r)} - {"nome", "cpf"})
    k_vinc = achar_campo(chaves, RX_VINCULO) or achar_campo(chaves, RX_ADMISSAO_TIPO)
    k_lot = achar_campo(chaves, RX_LOTACAO)
    k_adm = "admissao" if any(r.get("admissao") for r in regs[:50]) else None
    out = [{"vinculo": str(r.get(k_vinc) or "") if k_vinc else "", "bruto": None, "liquido": None,
            "admissao": r.get("admissao"), "lotacao": r.get(k_lot) if k_lot else "",
            "cargo": str(r.get("cargo") or r.get("funcao") or ""),
            "id": f'{r.get("entidade")}|{r["matricula"]}' if r.get("matricula") else None, "nome": r.get("nome"),
            "situacao": r.get("situacao"), "unidade": r.get("entidade"), "salario_base": _num(r.get("salarioBase"))}
           for r in regs]
    return Folha(date.today().strftime("%Y-%m"), out, chaves,
                 {"vinculo": k_vinc or "", "lotacao": k_lot or "", "admissao": k_adm or ""},
                 f"API aberta de pessoal, cadastro de {date.today().isoformat()} (sem salário do mês)", fonte=fonte)


LEITORES = {"betha": ler_betha, "nucleogov": ler_nucleogov, "portaltp": ler_portaltp, "ipm": ler_ipm}


def orgaos_do_robo(robo: str) -> list[dict]:
    """Os órgãos que o robô já coletou (o portal responde e o estado diz a consulta e o último mês). Na IPM, todos os
    órgãos do mapa com portal Atende.Net: o robô da folha mensal esbarra no Turnstile, a API de pessoal não."""
    if robo == "ipm":
        return [o for o in comum.ler_csv(comum.ORGAOS)
                if o["empresa"] == "ipm" and ".atende.net" in (o.get("link") or "")]
    return [o for o in comum.ler_csv(comum.estado_do_robo(robo)) if o.get("situacao") == "coletado"]


def um_orgao(robo: str, o: dict, traducao: dict, guardar: bool = True) -> dict:
    base = {k: o.get(k, "") for k in ("uf", "municipio", "orgao", "ibge")} | {
        "empresa": o.get("empresa") or robo, "robo": robo, "consultado_em": date.today().isoformat()}
    try:
        folha = LEITORES[robo](o)
    except comum.SemConsulta as e:
        return base | {"situacao": "sem-consulta", "detalhe": comum.texto_do_erro(e, tipo=False)}
    except Exception as e:  # noqa: BLE001 — um portal fora do ar não para a rodada
        if not isinstance(e, (ConnectionError, TimeoutError, OSError, ValueError, KeyError)):
            traceback.print_exc()
        return base | {"situacao": "erro", "detalhe": comum.texto_do_erro(e)}
    guardadas = ""
    if guardar:   # antes de contar: a contagem descarta os registros
        try:
            guardadas = len(folha.registros) if gravar_servidores(robo, o, folha, traducao) else 0
        except Exception as e:  # noqa: BLE001 — uma falha ao gravar não para a contagem
            guardadas = f"erro: {comum.texto_do_erro(e, 150)}"
    linha = base | contar(folha, traducao, str(o.get("ibge") or "")) | {"guardadas": guardadas}
    linha["situacao"] = "contado" if linha["campo_vinculo"] else "sem-vinculo"
    return linha


def main(robo: str, ufs: set[str] | None = None, municipios: set[str] | None = None,
         orgaos_filtro: set[str] | None = None, limite: int | None = None, sortear: bool = False,
         paralelo: int | None = None, refazer: bool = False, guardar: bool = True) -> list[dict]:
    paralelo = paralelo or (1 if robo == "nucleogov" else 3)
    arq = PASTA / f"{robo}.csv"
    feitos = {comum.chave_orgao(r["uf"], r["municipio"], r["orgao"]) for r in comum.ler_csv(arq)
              if r["situacao"] == "contado"} if refazer else set()
    orgaos = [o for o in orgaos_do_robo(robo) if (not ufs or o["uf"] in ufs)
              and (not municipios or o["municipio"] in municipios) and (not orgaos_filtro or o["orgao"] in orgaos_filtro)
              and comum.chave_orgao(o["uf"], o["municipio"], o["orgao"]) not in feitos]
    if sortear:
        random.Random(20261220).shuffle(orgaos)
    if limite:
        orgaos = orgaos[:limite]
    print(f"quadro {robo}: {len(orgaos)} órgãos", flush=True)
    traducao = ler_traducao()
    versao = comum.versao_do_codigo()
    with comum.trava_gravacao(comum.PASTA_DADOS / "quadro", f".{robo}.lock"):   # a trava fica fora do git
        guardadas = {comum.chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in comum.ler_csv(arq)}
        novas = []
        with ThreadPoolExecutor(paralelo) as ex:
            futuros = {ex.submit(um_orgao, robo, o, traducao, guardar): o for o in orgaos}
            for i, f in enumerate(as_completed(futuros), 1):
                linha = f.result() | {"versao": versao}
                novas.append(linha)
                print(f"  [{i}/{len(orgaos)}] {linha['uf']} {linha['municipio']} ({linha['orgao']}): {linha['situacao']}"
                      f" {linha.get('registros', '')} {linha.get('campo_vinculo', '')}", flush=True)
                if i % 20 == 0 or i == len(orgaos):
                    for n in novas:
                        guardadas[comum.chave_orgao(n["uf"], n["municipio"], n["orgao"])] = n
                    novas = []
                    comum.gravar_csv(arq, sorted(guardadas.values(), key=lambda r: (r["uf"], r["municipio"], r["orgao"])),
                                     CAMPOS)
    conta = Counter(r["situacao"] for r in guardadas.values())
    print(f"gravado em {arq.relative_to(comum.RAIZ)}: {dict(conta)}")
    return list(guardadas.values())


def publicar_servidores(enviar: bool = False) -> int:
    """Envia a folha guardada ao bucket público (b2://orcamento-brasileiro-dados/folha-municipal/servidores-mensal),
    do Mac. Antes, roda `.github/scripts/sem-cpf.py --digito` na pasta inteira e para se achar em qualquer texto um
    número com os dígitos verificadores de CPF (os outros 11 dígitos seguidos são códigos de despesa e números de
    processo). Sem `enviar`, só confere. Devolve quantos arquivos há."""
    import subprocess
    import sys

    from . import publicar
    arquivos = sorted(PASTA_SERVIDORES.rglob("*.parquet"))
    if not arquivos:
        raise SystemExit(f"nada em {PASTA_SERVIDORES}: rode `folha-municipal quadro` antes")
    confere = comum.RAIZ / ".github" / "scripts" / "sem-cpf.py"
    r = subprocess.run([sys.executable, str(confere), "--digito", str(PASTA_SERVIDORES)], check=False)
    if r.returncode:
        raise SystemExit("a conferência achou o que parece CPF: nada foi enviado")
    print(f"{len(arquivos)} arquivos conferidos, sem CPF")
    if enviar:
        publicar._b2("sync", "--compare-versions", "size", str(PASTA_SERVIDORES),
                     f"b2://{publicar.BUCKET}/{publicar.PREFIXO}/servidores-mensal")
        print(f"enviado: {publicar.URL}/servidores-mensal/")
    return len(arquivos)


def resumo(linhas: list[dict]) -> dict[str, dict]:
    """Por grupo, a parte dos ativos (sem aposentados, estagiários e agentes políticos) em cada órgão contado."""
    fora = {"aposentado", "estagiario", "politico"}
    out = defaultdict(dict)
    for r in linhas:
        if r.get("situacao") != "contado":
            continue
        n = {g: int(r.get(g) or 0) for g in GRUPOS}
        ativos = sum(v for g, v in n.items() if g not in fora)
        if ativos:
            out[(r["uf"], r["municipio"], r["orgao"])] = {g: n[g] / ativos for g in GRUPOS if g not in fora}
    return out
