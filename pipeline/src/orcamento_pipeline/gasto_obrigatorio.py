"""O gasto obrigatório do governo federal (página /gastos-obrigatorios): quanto já vem decidido por lei, para onde vai e por que cresce.

    uv run gasto-obrigatorio               # baixa a planilha do Tesouro e monta o arquivo
    uv run gasto-obrigatorio --sem-baixar  # só copia a versão guardada em pipeline/referencia

Duas fontes:

- Tesouro Nacional, Resultado do Tesouro Nacional (RTN), série histórica: a aba 2.2 traz cada linha da despesa
  do governo central em R$ milhões correntes, ano a ano desde 1997, e a aba 2.2-A traz as mesmas linhas em
  proporção do PIB. É a mesma planilha de contas_federal.py (que lê só o resumo, na aba 2.1). Daqui saem o
  INSS, os servidores, o BPC, o abono e o seguro-desemprego, o Bolsa Família, a saúde obrigatória, o Fundeb,
  os precatórios, o que o governo escolhe (despesas discricionárias) por área e a contribuição ao INSS.
- pipeline/referencia/gasto-obrigatorio-manual.json, atualizado à mão, com o que só existe em PDF ou em lei:
    · "previdencia": o Boletim Estatístico da Previdência Social (mensal). Total e série de dezembro: tabela 13
      (evolução dos benefícios emitidos por clientela). Faixas de valor em pisos, o valor de cada faixa e os
      benefícios rurais: tabelas 16 e 17. "mais_de_tres" é a soma das faixas acima de três pisos.
    · "minimo": o salário mínimo de cada ano (decretos), o valor previsto no projeto de orçamento (a página só o usa
      enquanto o decreto daquele ano não sai) e o custo de cada real de aumento (Anexo de Riscos Fiscais do projeto de lei de diretrizes orçamentárias, tabela
      "Efeito do INPC e do Salário-Mínimo", em R$ milhões).
    · "regras": as leis citadas na página.

Se a planilha do Tesouro não puder ser baixada, fica a cópia versionada. Valores em R$ bilhões, salvo indicação.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import urllib.error
from datetime import datetime, timezone

import openpyxl

from . import cidades as c
from .contas_federal import PAGINA_RTN, _normal, baixar_rtn

SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "gasto-obrigatorio.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "gasto-obrigatorio.json"
MANUAL = c.RAIZ / "pipeline" / "referencia" / "gasto-obrigatorio-manual.json"
FONTE = ("Tesouro Nacional, Resultado do Tesouro Nacional (série histórica, tabelas 2.2 e 2.2-A); "
         "Ministério da Previdência Social, Boletim Estatístico da Previdência Social; "
         "projetos de lei orçamentária e de diretrizes orçamentárias (Ministério do Planejamento)")

# Linhas da aba 2.2 do RTN: início do rótulo (sem acento, minúsculo, sem travessão, espaços simples) → chave.
# Cada início traz o número da linha, então nenhum é começo de outro ("4.3.01 abono" e "4.3.01.1 abono").
LINHAS = {
    "4. despesa total": "total",
    "4.1 beneficios previdenciarios": "inss",
    "4.1.1 beneficios previdenciarios urbano": "inss_urbano",
    "4.1.2 beneficios previdenciarios rural": "inss_rural",
    "4.2 pessoal e encargos sociais": "pessoal",
    "4.3.01 abono e seguro desemprego": "abono_seguro",
    "4.3.01.1 abono": "abono",
    "4.3.01.2 seguro desemprego": "seguro",
    "4.3.05 beneficios de prestacao continuada": "bpc",
    "4.3.05.1 sentencas judiciais e precatorios de bpc": "bpc_justica",
    "4.3.07 creditos extraordinarios": "emergencia",
    "4.3.10 fundeb": "fundeb",
    "4.3.14 sentencas judiciais e precatorios": "precatorios",
    "4.4.1.2 bolsa familia": "bolsa_familia",
    "4.4.1.3 saude": "saude",
    "4.4.2 despesas discricionarias": "escolha",
    "4.4.2.1 saude": "escolha_saude",
    "4.4.2.2 educacao": "escolha_educacao",
    "4.4.2.3 defesa": "escolha_defesa",
    "4.4.2.4 transporte": "escolha_transporte",
    "4.4.2.5 administracao": "escolha_administracao",
    "4.4.2.6 ciencia e tecnologia": "escolha_ciencia",
    "4.4.2.7 seguranca publica": "escolha_seguranca",
    "4.4.2.8 assistencia social": "escolha_assistencia",
    "4.4.2.9 demais": "escolha_demais",
    "1.3 arrecadacao liquida para o rgps": "contribuicao",
    "investimento": "investimento",
}
# As linhas que a página mostra em proporção do PIB (aba 2.2-A).
NO_PIB = ("total", "inss", "pessoal", "bpc", "abono_seguro", "bolsa_familia", "saude", "escolha", "contribuicao")
AREAS = ("saude", "educacao", "defesa", "transporte", "administracao", "ciencia", "seguranca", "assistencia", "demais")
# O RTN arredonda cada linha; uma soma pode diferir do total por alguns décimos de R$ bilhão.
FOLGA = 0.3


def _rotulo(celula: object) -> str:
    """O rótulo de uma linha do RTN, sem acento e sem os travessões ("1.3 -  Arrecadação…" → "1.3 arrecadacao…")."""
    return re.sub(r"\s+", " ", re.sub(r"[-–—]", " ", _normal(celula))).strip()


def ler_aba(xlsx: bytes, aba: str, linhas: dict[str, str], fator: float, casas: int) -> dict:
    """As linhas pedidas de uma aba anual do RTN: {"anos": […], chave: [valor × fator, …]}."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True)
    tabela = list(wb[aba].iter_rows(values_only=True))
    cab = next(l for l in tabela if _normal(l[0]) == "discriminacao")
    colunas = {int(str(a).strip()): i for i, a in enumerate(cab) if re.fullmatch(r"\d{4}", str(a or "").strip())}
    anos = sorted(colunas)
    saida: dict = {"anos": anos}
    for l in tabela:
        rotulo = _rotulo(l[0])
        for inicio, chave in linhas.items():
            if chave not in saida and rotulo.startswith(inicio):
                saida[chave] = [round(v * fator, casas) if isinstance(v := l[colunas[a]], (int, float)) else None
                                for a in anos]
                break
    falta = [k for k in linhas.values() if k not in saida]
    if falta:
        raise ValueError(f"RTN, aba {aba}: linhas não encontradas: {falta}")
    return saida


def ler_rtn(xlsx: bytes) -> dict:
    """{"anos", "bi": {chave: R$ bilhões}, "pib": {chave: % do PIB}} das abas 2.2 e 2.2-A."""
    bi = ler_aba(xlsx, "2.2", LINHAS, 1 / 1000, 1)
    pib = ler_aba(xlsx, "2.2-A", {i: k for i, k in LINHAS.items() if k in NO_PIB}, 100, 2)
    if pib["anos"] != bi["anos"]:
        raise ValueError(f"RTN: as abas 2.2 e 2.2-A têm anos diferentes ({bi['anos'][-1]} e {pib['anos'][-1]})")
    anos = bi.pop("anos")
    pib.pop("anos")
    return {"anos": anos, "bi": bi, "pib": pib}


def de_cada_cem(doc: dict, chave: str, ano: int | None = None) -> float:
    """Quanto de cada R$ 100 do gasto do ano foi para a linha (último ano, se não disser qual)."""
    j = doc["anos"].index(ano) if ano else len(doc["anos"]) - 1
    return round(100 * doc["bi"][chave][j] / doc["bi"]["total"][j], 1)


def obrigatorio(doc: dict, ano: int | None = None) -> float:
    """O gasto obrigatório do ano, em R$ bilhões: tudo menos o que o governo escolhe."""
    j = doc["anos"].index(ano) if ano else len(doc["anos"]) - 1
    return round(doc["bi"]["total"][j] - doc["bi"]["escolha"][j], 1)


def conferir(doc: dict) -> list[str]:
    """Os erros de soma do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    bi = doc["bi"]
    for j, ano in enumerate(doc["anos"]):
        def soma(chaves, total, nome):
            partes = [bi[k][j] for k in chaves]
            # Nos primeiros anos da série o Tesouro não abre a linha em partes: vêm zeradas.
            if bi[total][j] is None or any(p is None for p in partes) or not any(partes):
                return
            if abs(sum(partes) - bi[total][j]) > FOLGA:
                erros.append(f"{ano}: {nome} somam {sum(partes):.1f}, não {bi[total][j]}")
        soma(("inss_urbano", "inss_rural"), "inss", "INSS urbano e rural")
        soma(("abono", "seguro"), "abono_seguro", "abono e seguro-desemprego")
        soma([f"escolha_{a}" for a in AREAS], "escolha", "as áreas do que o governo escolhe")
        if bi["total"][j] and bi["escolha"][j] and not 0 < bi["escolha"][j] < bi["total"][j]:
            erros.append(f"{ano}: o que o governo escolhe ({bi['escolha'][j]}) não cabe no total ({bi['total'][j]})")
    if not bi["escolha"][-1]:
        erros.append(f"{doc['anos'][-1]}: falta o que o governo escolhe no último ano")
    p = doc["previdencia"]
    if sum(p["faixas"].values()) != p["beneficios"]:
        erros.append(f"previdência: as faixas somam {sum(p['faixas'].values())}, não {p['beneficios']}")
    if p["rgps"] + p["assistenciais"] + p["especiais"] != p["beneficios"]:
        erros.append("previdência: INSS, assistenciais e especiais não somam o total de benefícios")
    if not p["um_rgps"] + p["um_assistenciais"] <= p["faixas"]["um"]:
        erros.append("previdência: os benefícios de um piso por tipo passam do total da faixa")
    if p["serie"][-1][:2] != [p["mes"], p["beneficios"]]:
        erros.append("previdência: o último ponto da série não é o mês do boletim")
    anos_minimo = [ano for ano, _ in doc["minimo"]["valores"]]
    if anos_minimo != sorted(set(anos_minimo)):
        erros.append("salário mínimo: os anos não estão em ordem ou se repetem")
    if int(p["mes"][:4]) not in anos_minimo:
        erros.append(f"salário mínimo: falta o valor de {p['mes'][:4]}, o ano do boletim da Previdência")
    cr = doc["minimo"]["custo_por_real"]
    partes = cr["inss"] + cr["bpc"] + cr["rmv"] + cr["abono"] + cr["seguro"]
    if abs(partes - cr["despesa"]) > 0.2:
        erros.append(f"salário mínimo: as partes do custo por real somam {partes:.1f}, não {cr['despesa']}")
    return erros


def montar(rtn: dict, manual: dict, origem: dict) -> dict:
    return {"fonte": FONTE, "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rtn": origem, **rtn, **manual}


def resumo(doc: dict) -> str:
    ano = doc["anos"][-1]
    p, m = doc["previdencia"], doc["minimo"]
    previsto = m.get("previsto")
    falta_decreto = previsto and previsto["ano"] > m["valores"][-1][0]
    return (f"{ano}: gasto de R$ {doc['bi']['total'][-1]} bi; obrigatório R$ {obrigatorio(doc)} bi "
            f"({100 - de_cada_cem(doc, 'escolha'):.1f} de cada R$ 100); INSS R$ {doc['bi']['inss'][-1]} bi "
            f"({de_cada_cem(doc, 'inss')}); o governo escolhe R$ {doc['bi']['escolha'][-1]} bi ({de_cada_cem(doc, 'escolha')})\n"
            f"  {p['mes']}: {p['beneficios'] / 1e6:.1f} milhões de benefícios, {100 * p['faixas']['um'] / p['beneficios']:.1f}% de um salário mínimo\n"
            f"  salário mínimo: R$ {m['valores'][-1][1]} em {m['valores'][-1][0]}"
            f"{f', R$ {previsto['valor']} previsto para {previsto['ano']}' if falta_decreto else ''}; cada real custa R$ {m['custo_por_real']['despesa']} milhões")


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    manual = json.loads(MANUAL.read_text(encoding="utf-8"))
    anterior = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else None
    try:
        xlsx, url, nome = baixar_rtn()
        rtn, origem = ler_rtn(xlsx), {"url": url, "pagina": PAGINA_RTN, "arquivo": nome}
    except (urllib.error.URLError, OSError, ValueError, KeyError, StopIteration) as erro:
        if not anterior:
            raise
        print(f"  aviso: RTN falhou ({erro}); mantendo o da cópia versionada", flush=True)
        rtn, origem = {k: anterior[k] for k in ("anos", "bi", "pib")}, anterior["rtn"]
    doc = montar(rtn, manual, origem)
    erros = conferir(doc)
    if erros:
        aviso = "gasto obrigatório: as contas não fecham:\n  " + "\n  ".join(erros)
        if not anterior:
            raise SystemExit(aviso)
        # A planilha nova veio diferente do esperado: a página fica com a última versão conferida.
        print(f"  aviso: {aviso}\n  mantendo a cópia versionada", flush=True)
        copiar_referencia()
        raise SystemExit(1)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
