"""Para quem as prefeituras do Rio de Janeiro pagaram: 91 cidades pelo TCE-RJ e a capital pelo Contas Rio.

    uv run pagamentos --uf RJ                        # as 92 cidades, 2025 (uns 200 MB de JSON e 50 MB de CSV)
    uv run pagamentos --uf RJ --municipio Niterói    # só uma cidade; junta-se às que já estão no arquivo
    uv run pagamentos --uf RJ --refazer              # baixa tudo de novo

Duas fontes, porque a capital tem tribunal próprio (o TCM-RJ, que só publica painéis):

- **91 cidades: TCE-RJ.** A API de dados abertos (https://dados.tcerj.tc.br/api/v1/empenho_municipio, documentação em
  /api/v1/docs) devolve, com `jsonfull=true`, o ano inteiro de um município numa chamada: uma linha por empenho e
  mês, com a unidade (prefeitura, Câmara, fundos, autarquias, fundações, empresas da prefeitura, instituto de
  previdência), o tipo de pessoa, o CPF/CNPJ do credor, a função de governo e o movimento do mês (empenhado,
  liquidado e pago). **Não traz o nome do credor, nem o tipo de despesa (grupo, elemento, modalidade), nem a fonte do
  recurso.** O CPF vem mascarado ("12*******75").
- **A capital: Contas Rio.** A prefeitura publica um CSV por ano com todos os empenhos
  (https://riotransparente.rio.rj.gov.br/arquivos/Open_Data_EMP_{ano}.csv, 49 MB em 2025, desde 2024), com o
  favorecido (código e nome), a natureza da despesa, a **fonte do recurso detalhada no padrão do Tesouro** e a forma
  de contratação, e os valores pagos no ano (líquido e retido). O CPF de pessoa física vem inteiro: vira um número
  embaralhado (hash) na memória, só para contar pessoas, e nunca é gravado.

Sem o nome e o tipo de despesa, as cidades do TCE-RJ dependem do cadastro de CNPJ da Receita (pagamentos_cnpj.py):
a razão social dá o nome dos fornecedores, e a natureza jurídica separa o que não é fornecedor:
- pago a uma entidade pública do próprio município (o município, fundos, autarquias, fundações): é a prefeitura
  pagando a si mesma, quase sempre a folha líquida dos servidores, que vai para "folha". Se a entidade é o instituto
  de previdência, é a contribuição dos servidores e da prefeitura, uma operação entre unidades do município: fica fora
  do total, como a modalidade 91 nos outros estados; e quando quem paga é o próprio instituto, são as aposentadorias
  e pensões ("previdência");
- INSS e outros institutos de previdência: "previdência"; bancos: "dívida e bancos"; outros órgãos públicos
  (Receita Federal, Justiça, outros governos, consórcios): "outros órgãos públicos";
- empresário individual e MEI (natureza 213-5 e grupo 4): contam como pessoa física, sem o nome;
- o resto: fornecedores.
É uma aproximação: sem o grupo da despesa, a folha que uma prefeitura paga direto a cada servidor (pelo CPF) conta
como "pessoas físicas", e a que ela paga pela conta de um banco conta como "dívida e bancos". A conferência com o que
cada cidade declarou ao Tesouro (DCA) mostra o tamanho do erro no total.

A capital segue as regras de São Paulo (pagamentos_sp.py), com a fonte do recurso (FONTES/deEmenda: a emenda federal
"Pix" é a fonte 706, a estadual, 710 ou a descrição com "emenda"; pagamentos_fontes_stn.py) e a forma de contratação
(MODALIDADES/semLicitacao). O pago é o líquido mais o retido (imposto e consignações descontados na fonte).

**Só responde do Brasil?** A API do TCE-RJ respondeu da Alemanha, da França e dos EUA; o Contas Rio, só dos EUA
(check-host.net, 17/12/2026). A carga é feita daqui e fica em pipeline/referencia/pagamentos-rj.json; a publicação
automática só copia (`pagamentos --sem-baixar`).

Saída em site/public/data/indicadores/pagamentos-rj.json, com cópia em pipeline/referencia/, no formato de SP.
"""

from __future__ import annotations

import csv
import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

from . import cidades as c
from . import pagamentos as pb
from . import pagamentos_cnpj as cnpj
from . import pagamentos_fontes_stn as stn
from . import pagamentos_qlik as qlik
from . import pagamentos_saida
from . import pagamentos_sp as sp
from .fontes import CONTEXTO_TLS, USER_AGENT

URL_TCE = "https://dados.tcerj.tc.br/api/v1/empenho_municipio?ano={ano}&municipio={nome}&jsonfull=true"
URL_RIO = "https://riotransparente.rio.rj.gov.br/arquivos/Open_Data_EMP_{ano}.csv"
PASTA_TCE = c.RAIZ / "data" / "raw" / "tce-rj"
PASTA_RIO = c.RAIZ / "data" / "raw" / "contas-rio"
FONTE = "Tribunal de Contas do Estado do Rio de Janeiro (TCE-RJ), dados abertos de empenhos dos municípios"
FONTE_CAPITAL = "Prefeitura do Rio de Janeiro, Contas Rio (dados abertos de empenhos)"
CAPITAL = "3304557"
ENTRA = ("a prefeitura, a Câmara, os fundos, as autarquias, as fundações, as empresas que dependem do orçamento da "
         "prefeitura e o instituto de previdência")
ENTRA_CAPITAL = ("a prefeitura, a Câmara, o Tribunal de Contas do Município, os fundos (inclusive o da previdência), as "
                 "autarquias, as fundações e as empresas que dependem do orçamento da prefeitura")
# Nomes que a API do TCE-RJ escreve diferente do IBGE (sem acento, em maiúsculas).
NOMES_TCE = {"TRAJANO DE MORAES": "TRAJANO DE MORAIS"}
INTRA = -1   # pago entre unidades do próprio município: fora do total

PREV = re.compile(r"PREV")
EMPRESAS_PUBLICAS = {"2011", "2038"}   # empresa pública, sociedade de economia mista
MUNICIPAL = re.compile(r"\bMUNICIPA[LI]|\bMUNICIPIO\b")


# ---------------------------------------------------------------------------------------- 91 cidades (TCE-RJ)

def nome_api(ente: str) -> str:
    n = " ".join(pb._sem_acento(ente).split())
    return NOMES_TCE.get(n, n)


def baixar_tce(ano: int, nome: str, refazer: bool, pausa: float) -> list[dict]:
    arq = PASTA_TCE / str(ano) / f"{nome}.json"
    if not arq.exists() or refazer:
        arq.parent.mkdir(parents=True, exist_ok=True)
        url = URL_TCE.format(ano=ano, nome=urllib.parse.quote(nome))
        for tentativa in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=900, context=CONTEXTO_TLS) as r:
                    corpo = r.read()
                json.loads(corpo.decode("utf-8-sig"))   # confere antes de guardar
                break
            except (OSError, ValueError) as e:
                print(f"  {nome}: falhou ({e}); de novo em {10 * (tentativa + 1)} s", flush=True)
                time.sleep(10 * (tentativa + 1))
        else:
            raise SystemExit(f"TCE-RJ: {nome} não respondeu")
        arq.write_bytes(corpo)
        time.sleep(pausa)
    d = json.loads(arq.read_text(encoding="utf-8-sig"))
    return d["Empenhos"] if isinstance(d, dict) else d


def doc_de(x: dict) -> str:
    return re.sub(r"\D", "", x.get("CPFCNPJ") or "")


def tipo_tce(x: dict, unidade: str, cad: dict) -> tuple[int, str]:
    """(tipo, nome do credor) de uma linha do TCE-RJ."""
    if "FISICA" in pb._sem_acento(x.get("TipoPessoa") or ""):
        return pb.PESSOA, ""
    doc = doc_de(x).zfill(14)
    if not pb.cnpj_valido(doc):
        return pb.PESSOA, ""   # sem documento ou com um número que não é CNPJ: não dá para nomear
    nome, nat = cad.get(doc[:8], ("", ""))
    n = pb._sem_acento(nome)
    if nat in cnpj.MUNICIPAIS:
        if PREV.search(n):
            return (pb.PREVIDENCIA if PREV.search(pb._sem_acento(unidade)) else INTRA), nome
        return pb.FOLHA, nome
    if pb.PREVIDENCIA_NOME.search(n):
        return pb.PREVIDENCIA, nome
    if pb.BANCO_NOME.search(n):
        return pb.DIVIDA, nome
    # Empresa pública ou de economia mista da própria prefeitura (a companhia de limpeza, a de obras): é dinheiro que
    # fica dentro da prefeitura, como o serviço de água em SP.
    empresa_da_prefeitura = nat in EMPRESAS_PUBLICAS and MUNICIPAL.search(n)
    if cnpj.publica(nat) or pb.ORGAO_NOME.search(n) or empresa_da_prefeitura:
        return pb.ORGAO, nome
    if cnpj.e_pessoa(nat) or pb.MEI.search(n) or sp.FOLHA_NOME.search(n):
        return pb.PESSOA, ""
    return pb.EMPRESA, nome


def resumir_tce(linhas: list[dict], cad: dict) -> tuple[dict, Counter]:
    m = {"pago": 0.0, "empenhado": 0.0, "intra": 0.0, "tipos": [0.0] * len(pb.TIPOS), "pagos": set(), "pessoas": set(),
         "empresas": defaultdict(lambda: [Counter(), Counter(), 0.0, set()])}
    fora: Counter = Counter()
    for x in linhas:
        unidade = " ".join((x.get("Unidade") or "").split())
        pago, empenhado = float(x.get("Pago") or 0), float(x.get("Empenhado") or 0)
        if pb.CONSORCIO_UG.match(unidade):
            fora["consorcios"] += pago
            continue
        t, nome = tipo_tce(x, unidade, cad)
        if t == INTRA:
            m["intra"] += pago
            continue
        m["empenhado"] += empenhado
        if not pago:
            continue
        chave = (unidade, str(x.get("NumeroEmpenho")))
        m["pago"] += pago
        m["pagos"].add(chave)
        m["tipos"][t] += pago
        fora[pb.TIPOS[t]] += pago
        if t == pb.PESSOA:
            m["pessoas"].add(hash(x.get("CPFCNPJ") or ""))   # o CPF mascarado, só para contar; nunca é gravado
        elif t == pb.EMPRESA:
            doc = doc_de(x).zfill(14)
            e = m["empresas"][doc[:8]]
            e[0][nome] += 1
            e[1][doc] += pago
            e[2] += pago
            e[3].add(chave)
    empresas = sorted(m["empresas"].values(), key=lambda e: -e[2])
    resumo = {
        "pago": round(m["pago"]), "empenhado": round(m["empenhado"]), "n": len(m["pagos"]),
        "tipos": [round(v) for v in m["tipos"]], "intra": round(m["intra"]),
        "pessoas": len(m["pessoas"]), "empresas": len(m["empresas"]),
        "credores": [[qlik.nome_mais_comum(e[0]), e[1].most_common(1)[0][0], round(e[2]), len(e[3])] for e in empresas[:pb.MAIORES]],
    }
    return resumo, fora


# ---------------------------------------------------------------------------------------- capital (Contas Rio)

COLUNAS_RIO = ["Exercicio", "Codigo_Unidade_Gestora", "Descricao_Unidade_Gestora", "Codigo_Fonte_Recurso_Detalhada",
               "Descricao_Fonte_Recurso_Detalhada", "Codigo_Natureza_Despesa", "Tipo_Favorecido", "Codigo_Favorecido",
               "Descricao_Favorecido", "Nota_Empenho", "Forma_Contratacao", "Valor_Atualizado", "Valor_Liquido_Pago",
               "Valor_Retido_Pago"]


def modalidade_rio(forma: str) -> int:
    f = pb._sem_acento(forma)
    if "PREGAO" in f:
        return sp.PREGAO
    if "CONCORRENCIA" in f or "INTERNACIONAL" in f:
        return sp.CONCORRENCIA
    if "TOMADA DE PRECOS" in f or "CONVITE" in f or "LEILAO" in f or "DIALOGO" in f:
        return sp.OUTRA_LICITACAO
    if "DISPENSA" in f:
        return sp.DISPENSA
    if "INEXIGIBILIDADE" in f:
        return sp.INEXIGIVEL
    return sp.SEM_MODALIDADE


def valor_rio(s: str) -> float:
    s = (s or "").strip()
    return pb.valor(s) if s and s != "-" else 0.0


def resumir_rio(arq, ano: int) -> tuple[dict, dict]:
    m = sp.Acumulador()
    fora = {"linhas": 0, "outro_ano": 0, "fontes": Counter(), "favorecidos": Counter()}
    with arq.open(encoding="latin-1", newline="") as f:
        r = csv.reader(f, delimiter=";")
        cab = [x.strip() for x in next(r)]
        if faltam := [k for k in COLUNAS_RIO if k not in cab]:
            raise SystemExit(f"Contas Rio: faltam as colunas {faltam}; o arquivo mudou")
        i = {k: cab.index(k) for k in COLUNAS_RIO}
        for l in r:
            if len(l) < len(cab):
                continue
            fora["linhas"] += 1
            if l[i["Exercicio"]].strip() != str(ano):
                fora["outro_ano"] += 1
                continue
            tipo = l[i["Tipo_Favorecido"]].strip()
            codigo = l[i["Codigo_Favorecido"]].strip()
            pessoa = tipo == "PF"
            doc = re.sub(r"\D", "", codigo).zfill(14) if tipo == "PJ" else ""
            nat = re.sub(r"\D", "", l[i["Codigo_Natureza_Despesa"]])   # 339039: categoria, grupo, modalidade, elemento
            pago = valor_rio(l[i["Valor_Liquido_Pago"]]) + valor_rio(l[i["Valor_Retido_Pago"]])
            descricao_fonte = l[i["Descricao_Fonte_Recurso_Detalhada"]]
            fonte = stn.classificar(l[i["Codigo_Fonte_Recurso_Detalhada"]], descricao_fonte)
            if pago:
                fora["fontes"][(l[i["Codigo_Fonte_Recurso_Detalhada"]][:4], descricao_fonte.strip()[:70], sp.FONTES[fonte])] += pago
                fora["favorecidos"][tipo] += pago
            m.somar(qlik.Linha(
                chave=f"{l[i['Codigo_Unidade_Gestora']]}|{l[i['Nota_Empenho']]}", unidade=l[i["Descricao_Unidade_Gestora"]],
                doc=doc, nome=" ".join(l[i["Descricao_Favorecido"]].split()) if tipo != "PF" else "",
                pessoa_fisica=True if tipo != "PJ" and tipo != "ES" else False if tipo == "PJ" else None,
                grupo=nat[1:2], modalidade=nat[2:4], elemento=nat[4:6],
                empenhado=valor_rio(l[i["Valor_Atualizado"]]), pago=pago,
            ), doc_pessoa=codigo if pessoa else "", fonte=fonte, modalidade=modalidade_rio(l[i["Forma_Contratacao"]]))
    return m.resumo(), fora


# ---------------------------------------------------------------------------------------- carga

def conferir_cpf(mun: dict) -> None:
    """Nenhum número de 11 dígitos nem nome de pessoa nas listas que vão para o site."""
    for resumo in mun.values():
        for lista in ("credores", "deEmenda", "semLicitacao"):
            for credor in resumo.get(lista, []):
                if pagamentos_saida.CPF_NO_NOME.search(credor[0]) or not pb.cnpj_valido(credor[1]):
                    raise SystemExit(f"RJ: credor que parece pessoa física em {lista} ({credor[0][:20]}…); nada foi gravado")


def rodar(ano: int, so: list[str] | None, pausa: float, refazer: bool = False) -> None:
    entes = {str(e["cod_ibge"]): e["ente"] for e in c.baixar_entes() if e["esfera"] == "M" and e["uf"] == "RJ"}
    pedidos = {pb._chave(n) for n in so} if so else None
    escolhidos = {i: n for i, n in entes.items() if not pedidos or pb._chave(n) in pedidos}
    if pedidos and len(escolhidos) < len(pedidos):
        raise SystemExit(f"RJ: não achei {sorted(pedidos - {pb._chave(n) for n in escolhidos.values()})} entre os municípios")
    mun: dict[str, dict] = {}

    if CAPITAL in escolhidos:
        arq = sp.baixar(URL_RIO.format(ano=ano), PASTA_RIO / f"Open_Data_EMP_{ano}.csv", refazer)
        capital, fora = resumir_rio(arq, ano)
        capital.update(fonte=FONTE_CAPITAL, entra=ENTRA_CAPITAL)
        mun[CAPITAL] = capital
        print(f"capital (Contas Rio): {qlik.br(fora['linhas'])} empenhos, pago R$ {qlik.br(capital['pago'] / 1e9, 2)} bi"
              f" (mais R$ {qlik.br(capital['intra'] / 1e9, 2)} bi entre unidades)", flush=True)
        print("  favorecidos (R$ mi):", {k: round(v / 1e6) for k, v in fora["favorecidos"].most_common()})
        print("  fontes (R$ mi), código | descrição → como entra:")
        for (cod, desc, classe), v in sorted(fora["fontes"].items(), key=lambda kv: -kv[1])[:40]:
            print(f"    {cod} | {desc} → {classe}: {round(v / 1e6)}")
        emendas = {k: round(v / 1e6, 1) for k, v in fora["fontes"].items() if k[2].startswith("Emendas")}
        print("  emendas (R$ mi):", emendas)

    brutos = {}
    for ibge, ente in sorted(escolhidos.items(), key=lambda kv: kv[1]):
        if ibge == CAPITAL:
            continue
        linhas = baixar_tce(ano, nome_api(ente), refazer, pausa)
        if not linhas:
            print(f"  {ente}: a API do TCE-RJ não devolveu nada para {nome_api(ente)!r}; ficou de fora", flush=True)
            continue
        brutos[ibge] = linhas
    raizes = {doc_de(x).zfill(14)[:8] for ls in brutos.values() for x in ls
              if "JUR" in pb._sem_acento(x.get("TipoPessoa") or "") and pb.cnpj_valido(doc_de(x).zfill(14))}
    cad = cnpj.cadastro(raizes)
    print(f"  {qlik.br(len(raizes))} raízes de CNPJ; {qlik.br(len(cad))} achadas no cadastro da Receita", flush=True)
    total = Counter()
    for ibge, linhas in brutos.items():
        resumo, fora = resumir_tce(linhas, cad)
        mun[ibge] = resumo
        total.update(fora)
        print(f"  {entes[ibge]}: {qlik.br(len(linhas))} linhas, pago R$ {qlik.br(resumo['pago'] / 1e6, 1)} mi"
              f" (folha {resumo['tipos'][pb.FOLHA] / max(resumo['pago'], 1):.0%}, entre unidades R$ {qlik.br(resumo['intra'] / 1e6, 1)} mi)")
    if total:
        print("  TCE-RJ por tipo (R$ mi):", {k: round(v / 1e6) for k, v in total.items()})

    if sem_nome := qlik.completar_nomes(mun):
        print(f"  {sem_nome} fornecedores sem nome nem no cadastro de CNPJ: aparecem pelo CNPJ")
    conferir_cpf(mun)
    destino, referencia = qlik.saida("RJ")
    if so and referencia.exists():
        antigo = json.loads(referencia.read_text(encoding="utf-8"))
        if antigo.get("ano") == ano:
            mun = {**antigo["mun"], **mun}
    doc = {"fonte": FONTE, "ano": ano, "uf": "RJ", "tipos": pb.TIPOS, "entra": ENTRA, "fontes": sp.FONTES,
           "modalidades": sp.MODALIDADES, "mun": dict(sorted(mun.items()))}
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for arq in (destino, referencia):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(texto, encoding="utf-8")
    print(f"RJ {ano}: {len(mun)} municípios, pago R$ {qlik.br(sum(m['pago'] for m in mun.values()) / 1e9, 2)} bi")
    print(f"saída: {destino.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {referencia.relative_to(c.RAIZ)}")
    pagamentos_saida.conferir("RJ", ano, mun)
