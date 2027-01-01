"""De onde veio o dinheiro de cada pagamento das prefeituras: a fonte do recurso que a contabilidade marca em cada
empenho e manda ao Tribunal de Contas, e o código que marca as emendas parlamentares.

Desde 2023 (Portaria STN nº 710/2021 e Portaria Conjunta STN/SOF nº 20/2021) estados e municípios usam a mesma
tabela de fontes, de três dígitos (500 recursos livres, 540 Fundeb, 600 SUS federal, 706 transferência especial da
União, a "emenda Pix"…). Quando vem com quatro, o primeiro dígito diz o ano do dinheiro (1 do exercício, 2 de anos
anteriores, 9 condicionado) e não muda a classificação. As emendas com finalidade definida não têm fonte própria: vão
na fonte da área (600 na saúde, 700 nos convênios) com o código de acompanhamento da execução (CO) 3110 (emenda
individual da União), 3120 (bancada), 3130 (comissão), 3140 (relator) ou 3210 a 3240 (as mesmas, dos estados).
A "emenda Pix" estadual é a fonte 710. Tabela oficial: https://www.gov.br/tesouronacional/pt-br/contabilidade-e-custos/
federacao/fonte-ou-destinacao-de-recursos (planilhas de 2025 e 2026). Levantamento por estado em
docs/levantamento-fonte-recurso-tces.md.

As classes (FONTES) são as do bloco "Com que dinheiro a prefeitura pagou as contas?" da página da cidade, que começou
em São Paulo (pagamentos_sp.py) com a tabela própria do Audesp.
"""

from __future__ import annotations

import json
import re
import unicodedata

FONTES = ["Da própria prefeitura", "Fundeb", "Do governo do estado", "Do governo federal",
          "Emendas de deputados federais e senadores", "Emendas de deputados estaduais", "Emendas dos vereadores",
          "Empréstimos", "Outras"]
PROPRIO, FUNDEB, ESTADO, UNIAO, EMENDA_UNIAO, EMENDA_ESTADO, EMENDA_VEREADOR, CREDITO, OUTRAS = range(len(FONTES))
EMENDAS = (EMENDA_UNIAO, EMENDA_ESTADO)

# Códigos de acompanhamento (CO) das emendas: 3110–3141 da União, 3210–3241 dos estados (com os de calamidade, 3111,
# 3121, 3211, 3221). 3101, 3201 e 3202 são calamidade sem emenda e não entram.
CO_UNIAO = {"3110", "3111", "3120", "3121", "3130", "3140"}
CO_ESTADO = {"3210", "3211", "3220", "3221", "3230", "3240"}

# Classe de cada fonte da tabela da STN (três dígitos). O que vem de convênio de outro município ou de entidade, os
# depósitos judiciais, a venda de bens e o que a prefeitura não classificou vão para "Outras".
_CLASSES = {
    PROPRIO: "500 501 502 751 752 753 759 760 761 763 799 800 801 802 803 804",
    FUNDEB: "540 541 542 543 544 545 546",
    UNIAO: "503 550 551 552 553 569 570 573 600 601 602 603 604 605 631 635 660 700 704 707 708 709 711 712 713 714 715 "
           "716 717 718 719 720 721 722 747 750",
    ESTADO: "571 576 621 632 661 701 705 748",
    EMENDA_UNIAO: "706",
    EMENDA_ESTADO: "710",
    CREDITO: "574 634 754",
}
CLASSE_STN = {cod: classe for classe, codigos in _CLASSES.items() for cod in codigos.split()}

# Os nomes oficiais (planilhas da STN de 2025 e 2026), para os tribunais que mandam só a descrição da fonte.
NOMES = {
    "500": 'Recursos não Vinculados de Impostos',
    "501": 'Outros Recursos não Vinculados',
    "502": 'Recursos não vinculados da compensação de impostos',
    "503": 'Apoio financeiro da União em decorrência de estado de calamidade pública',
    "540": 'Transferências do FUNDEB - Impostos e Transferências de Impostos',
    "541": 'Transferências do FUNDEB - Complementação da União - VAAF',
    "542": 'Transferências do FUNDEB - Complementação da União - VAAT',
    "543": 'Transferências do FUNDEB - Complementação da União - VAAR',
    "544": 'Recursos de Precatórios do FUNDEF',
    "545": 'Recursos de Precatórios do FUNDEB (2007- 2020)',
    "546": 'Transferências do FUNDEB - Complementação da União - ETI',
    "550": 'Transferência do Salário-Educação',
    "551": 'Transferências de Recursos do FNDE referentes ao Programa Dinheiro Direto na Escola (PDDE)',
    "552": 'Transferências de Recursos do FNDE referentes ao Programa Nacional de Alimentação Escolar (PNAE)',
    "553": 'Transferências de Recursos do FNDE Referentes ao Programa Nacional de Apoio ao Transporte Escolar (PNATE)',
    "569": 'Outras Transferências de Recursos do FNDE',
    "570": 'Transferências do Governo Federal referentes a Convênios e Instrumentos Congêneres vinculados à Educação',
    "571": 'Transferências do Estado referentes a Convênios e Instrumentos Congêneres vinculados à Educação',
    "572": 'Transferências de Municípios referentes a Convênios e Instrumentos Congêneres vinculados à Educação',
    "573": 'Royalties e Participação Especial de Petróleo e Gás Natural Vinculados à Educação - Lei nº 12.858/2013',
    "574": 'Operações de Crédito Vinculadas à Educação',
    "575": 'Outras Transferências de Convênios e Instrumentos Congêneres vinculados à Educação',
    "576": 'Transferências de Recursos dos Estados para programas de educação',
    "599": 'Outros Recursos Vinculados à Educação',
    "600": 'Transferências Fundo a Fundo de Recursos do SUS provenientes do Governo Federal - Bloco de Manutenção das Ações e Serviços Públicos de Saúde',
    "601": 'Transferências Fundo a Fundo de Recursos do SUS provenientes do Governo Federal - Bloco de Estruturação da Rede de Serviços Públicos de Saúde',
    "602": 'Transferências Fundo a Fundo de Recursos do SUS provenientes do Governo Federal - Bloco de Manutenção das Ações e Serviços Públicos de Saúde – Recursos destinados ao enfrentamento da COVID-19 no bojo da ação 21C0',
    "603": 'Transferências Fundo a Fundo de Recursos do SUS provenientes do Governo Federal - Bloco de Estruturação da Rede de Serviços Públicos de Saúde – Recursos destinados ao enfrentamento da COVID-19 no bojo da ação 21C0',
    "604": 'Transferências provenientes do Governo Federal destinadas ao vencimento dos agentes comunitários de saúde e dos agentes de combate às endemias',
    "605": 'Assistência financeira da União destinada à complementação ao pagamento dos pisos salariais para profissionais da enfermagem',
    "621": 'Transferências Fundo a Fundo de Recursos do SUS provenientes do Governo Estadual',
    "622": 'Transferências Fundo a Fundo de Recursos do SUS provenientes dos Governos Municipais',
    "631": 'Transferências do Governo Federal referentes a Convênios e Instrumentos Congêneres vinculados à Saúde',
    "632": 'Transferências do Estado referentes a Convênios e Instrumentos Congêneres vinculados à Saúde',
    "633": 'Transferências de Municípios referentes a Convênios Instrumentos Congêneres vinculados à Saúde',
    "634": 'Operações de Crédito vinculadas à Saúde',
    "635": 'Royalties e Participação Especial de Petróleo e Gás Natural vinculados à Saúde - Lei nº 12.858/2013',
    "636": 'Outras Transferências de Convênios e Instrumentos Congêneres vinculados à Saúde',
    "659": 'Outros Recursos Vinculados à Saúde',
    "660": 'Transferência de Recursos do Fundo Nacional de Assistência Social - FNAS',
    "661": 'Transferência de Recursos dos Fundos Estaduais de Assistência Social',
    "662": 'Transferências de Recursos dos Fundos Municipais de Assistência Social',
    "665": 'Transferências de Convênios e Instrumentos Congêneres vinculados à Assistência Social',
    "669": 'Outros Recursos Vinculados à Assistência Social',
    "700": 'Outras Transferências de Convênios ou Instrumentos Congêneres da União',
    "701": 'Outras Transferências de Convênios ou Instrumentos Congêneres dos Estados',
    "702": 'Outras Transferências de Convênios ou Instrumentos Congêneres dos Municípios',
    "703": 'Outras Transferências de Convênios ou Instrumentos Congêneres de outras Entidades',
    "704": 'Transferências da União Referentes a Compensações Financeiras pela Exploração de Recursos Naturais',
    "705": 'Transferências dos Estados Referentes a Compensações Financeiras pela Exploração de Recursos Naturais',
    "706": 'Transferência Especial da União',
    "707": 'Transferências da União – inciso I do art. 5º da Lei Complementar 173/2020',
    "708": 'Transferência da União Referente à Compensação Financeira de Recursos Minerais',
    "709": 'Transferência da União referente à Compensação Financeira de Recursos Hídricos',
    "710": 'Transferência Especial dos Estados',
    "711": 'Demais Transferências Obrigatórias não Decorrentes de Repartições de Receitas',
    "712": 'Transferências Fundo a Fundo de Recursos do Fundo Penitenciário - FUNPEN',
    "713": 'Transferências Fundo a Fundo de Recursos do Fundo de Segurança Pública - FSP',
    "714": 'Transferências Fundo a Fundo de Recursos do Fundo de Amparo ao Trabalhador - FAT',
    "715": 'Transferências Destinadas ao Setor Cultural - LC nº 195/2022 – Art. 5º - Audiovisual',
    "716": 'Transferências Destinadas ao Setor cultural - LC nº 195/2022 – Art. 8º - Demais Setores da Cultura',
    "717": 'Assistência Financeira Transporte Coletivo – Art. 5º, Inciso IV, EC nº 123/2022',
    "718": 'Auxílio Financeiro – Outorga Crédito Tributário ICMS – Art. 5º, Inciso V, EC nº 123/2022',
    "719": 'Transferências da Política Nacional Aldir Blanc de Fomento à Cultura - Lei nº 14.399/2022',
    "720": 'Transferências da União Referentes às participações na exploração de Petróleo e Gás Natural destinadas ao FEP - Lei 9.478/1997',
    "721": 'Transferências da União Referentes a Cessão Onerosa de Petróleo – Lei nº 13.885/2019',
    "722": 'Transferências do Fundo de Equalização Federativa (FEF) - LC nº 212/2025 – Propag',
    "747": 'Outras Vinculações de Transferências da União',
    "748": 'Outras Vinculações de Transferências dos Estados',
    "749": 'Outras vinculações de transferências',
    "750": 'Recursos da Contribuição de Intervenção no Domínio Econômico - CIDE',
    "751": 'Recursos da Contribuição para o Custeio do Serviço de Iluminação Pública - COSIP',
    "752": 'Recursos Vinculados ao Trânsito',
    "753": 'Recursos Provenientes de Taxas, Contribuições e Preços Públicos',
    "754": 'Recursos de Operações de Crédito',
    "755": 'Recursos de Alienação de Bens/Ativos - Administração Direta',
    "756": 'Recursos de Alienação de Bens/Ativos - Administração Indireta',
    "757": 'Recursos de Depósitos Judiciais – Lides das quais o Ente faz parte',
    "758": 'Recursos de Depósitos Judiciais – Lides das quais o Ente não faz parte',
    "759": 'Recursos Vinculados a Fundos',
    "760": 'Recursos de Emolumentos, Taxas e Custas',
    "761": 'Recursos Vinculados ao Fundo de Combate e Erradicação da Pobreza',
    "762": 'Recursos de Alienação de Ativos - Cessão de Direitos Creditórios',
    "763": 'Recursos Próprios dos Estados Vinculados ao Propag - LC nº 212/2025',
    "799": 'Outras Vinculações Legais',
    "800": 'Recursos Vinculados ao RPPS - Fundo em Capitalização (Plano Previdenciário)',
    "801": 'Recursos Vinculados ao RPPS - Fundo em Repartição (Plano Financeiro)',
    "802": 'Recursos Vinculados ao RPPS - Taxa de Administração',
    "803": 'Recursos Vinculados ao Sistema de Proteção Social dos Militares (SPSM)',
    "804": 'Demais Recursos Previdenciários',
    "860": 'Recursos Extraorçamentários Vinculados a Precatórios',
    "861": 'Recursos Extraorçamentários Vinculados a Depósitos Judiciais',
    "862": 'Recursos de Depósitos de Terceiros',
    "863": 'Recursos a distribuir - Comitê Gestor IBS',
    "869": 'Outros Recursos Extraorçamentários',
    "880": 'Recursos Próprios dos Consórcios',
    "898": 'Recursos a Classificar',
    "899": 'Outros Recursos Vinculados',
}


def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().upper()


def _chave(s: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", sem_acento(s)).split())


_POR_NOME = {_chave(nome): cod for cod, nome in NOMES.items()}


def partes(codigo: str) -> tuple[str, str]:
    """A fonte de três dígitos da STN e o código de acompanhamento que vier junto no mesmo número.

    "706" → ("706", ""); "1706" e "2706" (o ano do dinheiro na frente) → ("706", ""); "16003110" → ("600", "3110");
    "1500000100" (fonte detalhada do Contas Rio) → ("500", "0001"). Um número que não é fonte da STN → ("", "")."""
    d = re.sub(r"\D", "", codigo or "")
    co = ""
    if len(d) >= 4 and d[0] in "129":
        d, co = d[1:4], d[4:8] if len(d) >= 8 else ""
    return (d, co) if len(d) == 3 and "500" <= d <= "999" else ("", "")


def codigo_stn(codigo: str) -> str:
    """O código de três dígitos da STN: "1706" e "2706" (o ano do dinheiro na frente) viram "706"."""
    return partes(codigo)[0]


def codigo_pelo_nome(descricao: str) -> str:
    """O código da STN pela descrição da fonte, quando o tribunal não manda o código ("Transferência Especial da União"
    → "706"). Vale o nome oficial, sem acento, caixa ou pontuação; senão, algumas descrições comuns."""
    k = _chave(descricao)
    if not k:
        return ""
    if k in _POR_NOME:
        return _POR_NOME[k]
    if "TRANSFERENCIA ESPECIAL" in k:
        return "710" if "ESTADO" in k else "706" if "UNIAO" in k else ""
    return ""


# Para as descrições que não são o nome oficial: a emenda parlamentar escrita por extenso ("convênios dos estados
# originários de emendas parlamentares"; nunca a "Emenda Constitucional 29" da saúde) e a origem do dinheiro.
_EMENDA = re.compile(r"(?<!NAO )(?<!SEM )\bEMENDAS?\b(?! CONSTITUCIONA)")
_UNIAO = re.compile(r"\bUNIAO\b|FEDERA|\bFNDE\b|\bFNAS\b|\bFNS\b|SALARIO EDUCACAO|166 A")
_ESTADO = re.compile(r"\bESTAD")


def _pela_descricao(k: str) -> int:
    """A classe só pela descrição, sem código e sem nome oficial ("Transferências Federais", como no Contas Rio)."""
    if "FUNDEB" in k:
        return FUNDEB
    if "OPERACOES DE CREDITO" in k or "OPERACAO DE CREDITO" in k:
        return CREDITO
    if _UNIAO.search(k):
        return UNIAO
    if _ESTADO.search(k):
        return ESTADO
    if "NAO VINCULADOS" in k or "RECURSOS ORDINARIOS" in k:
        return PROPRIO
    return OUTRAS


def classe(codigo: str = "", co: str = "", descricao: str = "") -> int:
    """A classe (posição em FONTES) de um pagamento, pela fonte da STN (o código ou, sem ele, a descrição) e pelo
    código de acompanhamento (CO), à parte ou no mesmo número da fonte.

    1. O CO de emenda vale mais que a fonte: a emenda individual para a saúde vem na fonte 600 com o CO 3110.
    2. As fontes 706 e 710 são as transferências especiais (a "emenda Pix").
    3. Uma descrição que fala em emenda parlamentar vira emenda do lado de onde vem a fonte (da União, do estado ou,
       se é dinheiro da própria prefeitura, dos vereadores); sem saber o lado, "Outras".
    4. Sem nada disso, a classe da fonte; sem código nem nome oficial, a origem escrita na descrição."""
    fonte, co_junto = partes(codigo)
    co = re.sub(r"\D", "", co or "")[:4] or co_junto
    if co in CO_UNIAO:
        return EMENDA_UNIAO
    if co in CO_ESTADO:
        return EMENDA_ESTADO
    fonte = fonte or codigo_pelo_nome(descricao)
    base = CLASSE_STN.get(fonte) if fonte else None
    if base in EMENDAS:
        return base
    k = _chave(descricao)
    if _EMENDA.search(k):
        lado = base if base is not None else _pela_descricao(k)
        if lado == ESTADO or (lado != UNIAO and _ESTADO.search(k) and not _UNIAO.search(k)):
            return EMENDA_ESTADO
        if lado == UNIAO or _UNIAO.search(k):
            return EMENDA_UNIAO
        if lado == PROPRIO:
            return EMENDA_VEREADOR   # emenda ao orçamento da própria cidade, com dinheiro dela
        return OUTRAS
    if base is not None:
        return base
    return _pela_descricao(k) if k and not fonte else OUTRAS


# Estados em que a marcação foi conferida com o que o Portal da Transparência diz ter chegado de emenda a cada cidade
# (docs/levantamento-fonte-recurso-tces.md, "Qualidade"): só neles o bloco aparece no site. Nos outros, o arquivo guarda
# a fonte de cada cidade ("fontes" e "deEmenda"), mas sem os rótulos, e a página não mostra o bloco. SP, RJ (só a capital,
# pelo Contas Rio, PR #302) e MT gravam os rótulos sozinhos (pagamentos_sp.py, pagamentos_rj.py e pagamentos_mt.py) e
# entram aqui para a cópia não tirá-los.
NO_SITE: set[str] = {"SP", "RJ", "PB", "ES", "PR", "RS", "TO", "GO", "MT"}


def rotulos(uf: str, mun: dict) -> dict:
    """{"fontes": FONTES} para o arquivo do estado, se ele tem a fonte e está em NO_SITE; senão, {}."""
    if uf in NO_SITE and any("fontes" in m for m in mun.values()):
        return {"fontes": FONTES}
    return {}


def no_site(doc: dict) -> dict:
    """O arquivo de um estado como vai para o site: com os rótulos se o estado está em NO_SITE, sem eles se não está.
    Assim a lista NO_SITE vale também para os arquivos já gravados, na cópia da referência (pagamentos --sem-baixar)."""
    if doc.get("uf") is None:
        return doc
    resto = {k: v for k, v in doc.items() if k not in ("fontes", "mun")}
    return {**resto, **rotulos(doc["uf"], doc.get("mun", {})), "mun": doc.get("mun", {})}


def imprimir(contagem, maiores: int = 40) -> None:
    """O pago (R$ mi) por fonte e código de emenda como saiu do arquivo, e a classe em que entrou: para conferir a carga."""
    total = sum(contagem.values()) or 1
    por_classe = [0.0] * len(FONTES)
    for chave, v in contagem.items():
        por_classe[FONTES.index(chave[-1])] += v
    print("  fonte do recurso, de cada R$ 100 pagos:", ", ".join(f"{FONTES[i]} {100 * v / total:.1f}" for i, v in enumerate(por_classe) if v))
    for chave, v in sorted(contagem.items(), key=lambda kv: -kv[1])[:maiores]:
        print(f"    R$ {v / 1e6:10.1f} mi  {' | '.join(map(str, chave))}")
    emendas = [(k, v) for k, v in contagem.items() if k[-1] in (FONTES[EMENDA_UNIAO], FONTES[EMENDA_ESTADO])]
    if emendas:
        print("  só as emendas:")
        for chave, v in sorted(emendas, key=lambda kv: -kv[1])[:20]:
            print(f"    R$ {v / 1e6:10.1f} mi  {' | '.join(map(str, chave))}")


# ---------------------------------------------------------------------------------------- conferência

def _postos(xs: list[float]) -> list[float]:
    ordem = sorted(range(len(xs)), key=lambda i: xs[i])
    p = [0.0] * len(xs)
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and xs[ordem[j + 1]] == xs[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            p[ordem[k]] = (i + j) / 2
        i = j + 1
    return p


def correlacao_postos(a: list[float], b: list[float]) -> float | None:
    """Correlação de Spearman (pelos postos): 1 quando as cidades que mais receberam são as que mais marcaram."""
    if len(a) < 5:
        return None
    pa, pb_ = _postos(a), _postos(b)
    ma, mb = sum(pa) / len(pa), sum(pb_) / len(pb_)
    cov = sum((x - ma) * (y - mb) for x, y in zip(pa, pb_))
    va, vb = sum((x - ma) ** 2 for x in pa), sum((y - mb) ** 2 for y in pb_)
    return cov / (va * vb) ** 0.5 if va and vb else None


def medir(uf: str, doc: dict | None = None) -> dict:
    """Que parte do dinheiro de emenda que o Portal da Transparência diz ter pago à prefeitura (e aos fundos dela) no ano
    aparece marcada como emenda nos pagamentos que ela informou ao tribunal. A conta não fecha por construção (o que
    chega num ano pode ser gasto no outro, e a marcação vale para o gasto, não para a chegada), mas uma marcação que
    funciona fica na mesma ordem de grandeza e nas mesmas cidades; uma que não funciona fica perto de zero."""

    from . import cidades as c

    ref = c.RAIZ / "pipeline" / "referencia"
    if doc is None:   # o arquivo gravado do estado; ou outro, como o cache de uma carga pela metade (--cache)
        doc = json.loads((ref / ("pagamentos.json" if uf == "PB" else f"pagamentos-{uf.lower()}.json")).read_text(encoding="utf-8"))
    ano = str(doc["ano"])
    federal = json.loads((ref / "emendas.json").read_text(encoding="utf-8"))["mun"]
    estaduais = json.loads((ref / "emendas-estaduais.json").read_text(encoding="utf-8"))
    tem_estadual = uf in estaduais["estados"] and estaduais["estados"][uf].get("pago") and int(ano) in estaduais["estados"][uf]["anos"]
    r = {"uf": uf, "ano": int(ano), "cidades": 0, "pago": 0.0, "outras": 0.0}
    pares = {"federal": [], "estadual": []}
    for ibge, m in doc["mun"].items():
        if "fontes" not in m:
            continue
        r["cidades"] += 1
        r["pago"] += m["pago"]
        r["outras"] += m["fontes"][OUTRAS]
        pares["federal"].append((m["fontes"][EMENDA_UNIAO], (federal.get(ibge, {}).get(ano) or [0, 0])[1]))
        if tem_estadual:
            e = estaduais["mun"].get(ibge, {}).get(ano) or {}
            # g = [prefeitura, entidades, estado]; sem g (o estado não diz quem recebe), a cidade não entra.
            if e.get("g") or not e:
                pares["estadual"].append((m["fontes"][EMENDA_ESTADO], e["g"][0] if e else 0))
    for nome, ps in pares.items():
        if not ps:
            continue
        marcado, chegou = sum(p[0] for p in ps), sum(p[1] for p in ps)
        com = [p for p in ps if p[1] > 0]
        r[nome] = {
            "marcado": round(marcado), "transparencia": round(chegou), "razao": round(marcado / chegou, 3) if chegou else None,
            # Das cidades que receberam emenda segundo o Portal, quantas marcaram algum pagamento como emenda.
            "cidadesComEmenda": len(com), "marcaram": sum(1 for p in com if p[0] > 0),
            "marcaramSemReceber": sum(1 for p in ps if p[0] > 0 and p[1] == 0),
            "correlacao": (lambda x: round(x, 2) if x is not None else None)(correlacao_postos([p[0] for p in ps], [p[1] for p in ps])),
        }
    return r


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Confere a fonte do recurso de cada estado com as emendas do Portal da Transparência.")
    ap.add_argument("--uf", nargs="+", required=True)
    ap.add_argument("--cache", help="medir pelo cache de uma carga pela metade (data/raw/tce-xx/resumos-AAAA.json), com uma --uf só")
    args = ap.parse_args()
    for uf in args.uf:
        if args.cache:
            mun = json.loads(open(args.cache, encoding="utf-8").read())
            r = medir(uf.upper(), {"ano": int(re.search(r"(\d{4})", args.cache).group(1)), "mun": mun})
        else:
            r = medir(uf.upper())
        print(f"{r['uf']} {r['ano']}: {r['cidades']} cidades com a fonte; 'Outras' = {100 * r['outras'] / (r['pago'] or 1):.1f}% do pago")
        for nome in ("federal", "estadual"):
            if x := r.get(nome):
                print(f"  emenda {nome}: marcado R$ {x['marcado'] / 1e6:,.1f} mi, Transparência R$ {x['transparencia'] / 1e6:,.1f} mi"
                      f" (razão {x['razao']}); das {x['cidadesComEmenda']} cidades que receberam, {x['marcaram']} marcaram;"
                      f" {x['marcaramSemReceber']} marcaram sem ter recebido; correlação {x['correlacao']}")
