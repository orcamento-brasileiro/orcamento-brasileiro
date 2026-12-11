"""A lista dos órgãos sem dado, com o motivo, para atacar no fim do projeto (pedido de 04/12/2026).

Uma linha por prefeitura e por Câmara de cada um dos 5.571 municípios que ainda não tem eleito coletado, inclusive as
que o PNTP nem avaliou. A coluna `foco_final` marca as que nenhum robô vai resolver sozinho (sem link, sem consulta,
captcha, fora do ar...): essas pedem trabalho à mão, LAI ou outra fonte. As de `foco_final = nao` só esperam o robô
da empresa delas.

A coluna `bloqueio` separa os órgãos que publicam a folha, mas atrás de uma barreira que o robô ainda não venceu
(pedido de 06/12/2026): `cpf` (pede o CPF de quem consulta), `captcha`, `login`, `anti-robo` (desafio do Cloudflare e
parecidos) e `token` (a página só responde com um token de sessão ou de aplicativo). Ela sai do motivo que o robô
gravou. Esses órgãos vão também para `bloqueados.csv`, com o link, para o trabalho à mão; os do IPM ficam fora dessa
lista, porque o IPM tem o seu próprio caminho.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from .comum import MUNICIPIOS, ORGAOS, PASTA_REF, PENDENTES, chave_orgao, gravar_csv, ler_csv, ler_estado, sem_acento

MOTIVOS = {
    # situação ou empresa → (motivo em palavras simples, precisa de foco no fim?)
    "nao-avaliado": ("o PNTP não avaliou este órgão: achar o portal à mão", True),
    "sem-fonte": ("o PNTP não achou a remuneração nominal no portal", True),
    "sem-link": ("o PNTP não guardou o link", True),
    "print": ("o PNTP só guardou um print ou arquivo em nuvem", True),
    "fora-do-ar": ("o site não respondeu na visita (fora do ar ou bloqueio de IP de fora do Brasil)", True),
    "ipm": ("o portal (IPM/Atende.Net) exige captcha: LAI ou o Tribunal de Contas", True),
    "site-proprio": ("site próprio da prefeitura, sem empresa identificada: robô sob medida ou à mão", True),
    "site-camara": ("site próprio da Câmara, sem empresa identificada: robô sob medida ou à mão", True),
    "sem-consulta": ("o portal não tem a remuneração por mês com cargo e valor", True),
    "sem-eleitos": ("a folha do portal não tem prefeito, vice nem vereador", True),
    "erro": ("o portal falhou na coleta: tentar de novo e, se seguir, ver à mão", True),
}
CAMPOS = ["uf", "municipio", "ibge", "orgao", "situacao", "empresa", "motivo", "foco_final", "bloqueio", "link",
          "erro", "atualizado_em"]
BLOQUEADOS = PASTA_REF / "bloqueados.csv"
CAMPOS_BLOQUEADOS = ["uf", "municipio", "ibge", "orgao", "bloqueio", "empresa", "link", "erro", "atualizado_em"]
# na ordem: o primeiro que casa com o motivo (em maiúsculas, sem acento) é o bloqueio
BLOQUEIOS = [
    ("cpf", re.compile(r"\bCPF\b.*\b(DE QUEM CONSULTA|DO SOLICITANTE|DO CIDADAO)|(PEDE|EXIGE|SOLICITA|INFORMAR?)\b[^.;]*\bCPF\b")),
    ("captcha", re.compile(r"CAPTCHA")),
    ("anti-robo", re.compile(r"CLOUDFLARE|TURNSTILE|JUST A MOMENT|ATTENTION REQUIRED|ANTI-?ROBO|APP CHECK"
                             r"|RESPONDE 40\d A ROBOS")),
    ("login", re.compile(r"\bLOGIN\b|\bSENHA\b|NOT_AUTHENTICATED")),
    ("token", re.compile(r"\bTOKEN\b")),
]
# o que não é barreira da folha: o contracheque do servidor com login (a folha aberta é outra página), o painel do
# servidor de hospedagem, o erro de banco do portal e o link do admpublica que veio sem o token do órgão
NAO_E_BARREIRA = re.compile(r"(CONTRA-?CHEQUE|HOLERITE|PORTAL SERVIDOR|PLESK|LOGIN FAILED)[^.;]*|LINK SEM FOLHA OU SEM TOKEN.*")


def bloqueio(r: dict) -> str:
    """O tipo de barreira do órgão ('' se não há), pelo motivo que o robô gravou."""
    if r.get("situacao") not in ("sem-consulta", "erro"):
        return "captcha" if r.get("empresa") == "ipm" else ""
    t = NAO_E_BARREIRA.sub(" ", sem_acento(r.get("erro") or "").upper())
    return next((nome for nome, rx in BLOQUEIOS if rx.search(t)), "")


def montar() -> list[dict]:
    est = {chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_estado()}
    for o in ler_csv(ORGAOS):  # órgãos do mapa que nunca passaram por um robô
        k = chave_orgao(o["uf"], o["municipio"], o["orgao"])
        est.setdefault(k, {"uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"], "ibge": o["ibge"],
                           "empresa": o["empresa"], "link": o["link"],
                           "situacao": "fonte-conhecida" if o["link"] else "sem-fonte"})
    vistos = {(r["ibge"], r["orgao"]) for r in est.values() if r.get("ibge")}
    for m in json.loads(MUNICIPIOS.read_text()):
        for orgao in ("prefeitura", "camara"):
            if (str(m["ibge"]), orgao) not in vistos:
                k = chave_orgao(m["uf"], m["nome"], orgao)
                est.setdefault(k, {"uf": m["uf"], "municipio": m["nome"], "orgao": orgao, "ibge": m["ibge"],
                                   "empresa": "", "link": "", "situacao": "nao-avaliado"})
    saida = []
    for r in est.values():
        s, e = r["situacao"], r.get("empresa") or ""
        if s == "coletado":
            continue
        if s == "fonte-conhecida":
            motivo, foco = MOTIVOS.get(e, (f"ainda sem robô para a empresa {e}", False))
        else:
            motivo, foco = MOTIVOS.get(s, (s, True))
        saida.append(r | {"motivo": motivo, "foco_final": "sim" if foco else "nao", "bloqueio": bloqueio(r)})
    saida.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"]))
    return saida


def main() -> None:
    p = montar()
    gravar_csv(PENDENTES, p, CAMPOS)
    b = [r for r in p if r["bloqueio"] and r.get("empresa") != "ipm"]
    gravar_csv(BLOQUEADOS, sorted(b, key=lambda r: (r["bloqueio"], r["uf"], r["municipio"], r["orgao"])),
               CAMPOS_BLOQUEADOS)
    print(f"{len(b)} órgãos atrás de CPF, captcha, login, anti-robô ou token em {BLOQUEADOS.name} (sem o IPM): "
          + ", ".join(f"{k} {n}" for k, n in Counter(r["bloqueio"] for r in b).most_common()))
    print(f"{len(p)} órgãos sem dado em {PENDENTES.name}; foco no fim: {sum(r['foco_final'] == 'sim' for r in p)}")
    for (motivo, foco), n in Counter((r["motivo"], r["foco_final"]) for r in p).most_common(12):
        print(f"  {n:5d}  [{'foco' if foco == 'sim' else 'robô'}] {motivo}")
