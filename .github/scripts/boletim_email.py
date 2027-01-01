"""O conteúdo do e-mail mensal: o que é novo para a pessoa e como isso é escrito (só biblioteca padrão).

Entram dois arquivos por lugar: o resumo das contas (site/src/lib/resumo.ts) e as novidades coletadas antes do envio
(pipeline: novidades_lugares.py). Sai o assunto, a prévia, o HTML e o texto puro; quem envia é o boletim.py.

"Novo" é por pessoa: o que saiu depois do último e-mail dela. A coluna `enviado` do banco guarda a chave de cada seção
das contas, `novidades_ate` (o último dia de licitações e contratos já contado) e `emendas_mes` (o último mês contado).
"""
from __future__ import annotations

import datetime as dt
import html
import re

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
DIAS_PRIMEIRO = 30    # no primeiro e-mail, "novo" é o que saiu nos últimos 30 dias
DIAS_MAXIMO = 62      # quem ficou muito tempo sem e-mail não recebe tudo o que perdeu
ITENS = 3

SERIF, SANS = "Georgia,'Times New Roman',serif", "Inter,Arial,sans-serif"
VERDE, TINTA, TEXTO, CINZA, LINHA, LINHA_FINA = "#0e6b3b", "#191919", "#3d3a33", "#5c574c", "#d3cbb9", "#e3dccb"

e = html.escape


# ---------------------------------------------------------------- palavras

def juntar(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} e {xs[-1]}"


def nomes(resumos: list[dict]) -> list[str]:
    """Os títulos; quando cidade e estado têm o mesmo nome (Rio de Janeiro), diz qual é qual."""
    titulos = [r["titulo"] for r in resumos]
    return [f"{t} ({'estado' if r['esfera'] == 'uf' else 'cidade'})" if titulos.count(t) > 1 else t
            for t, r in zip(titulos, resumos)]


def moeda(v: float) -> str:
    """"R$ 5,7 milhões", "R$ 836 mil", "R$ 940"."""
    def un(x: float, um: str, varios: str) -> str:
        x = round(x, 1)
        return f"R$ {f'{x:.1f}'.replace('.', ',').removesuffix(',0')} {um if x < 2 else varios}"
    if v >= 999_950_000:
        return un(v / 1e9, "bilhão", "bilhões")
    if v >= 999_500:
        return un(v / 1e6, "milhão", "milhões")
    return f"R$ {v / 1e3:.0f} mil" if v >= 1e3 else f"R$ {v:.0f}"


def numero(n: int) -> str:
    return f"{n:,}".replace(",", ".")


EXTENSO_F = ["", "Uma", "Duas", "Três", "Quatro", "Cinco", "Seis", "Sete", "Oito", "Nove", "Dez"]


def quantas(n: int) -> str:
    return EXTENSO_F[n] if n < len(EXTENSO_F) else numero(n)


def dia(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{'1º' if d.day == 1 else d.day} de {MESES[d.month - 1]}"


PEQUENAS = {"DE", "DA", "DO", "DAS", "DOS", "E", "EM", "PARA", "COM", "NO", "NA", "NOS", "NAS", "AO"}


def nome_empresa(s: str) -> str:
    """"BOIADEIRA MUSIC LTDA - ME" → "Boiadeira Music". A sigla ("LCM Construção") fica em maiúsculas."""
    s = re.sub(r"\s+", " ", s or "").strip()
    s = s.upper() if s.islower() else s
    marca = re.split(r"\s+[-–]\s+", s)[0]   # "DUNA PSA - COMERCIO DE VEICULOS E PECAS LTDA"
    s = marca if len(marca) >= 4 else s
    s = re.sub(r"^[\d./-]{8,}\s+", "", s)
    antes = None
    while s != antes:
        antes = s
        s = re.sub(r"(?i)(?:\s*[-–,.]\s*|\s+)(?:ltda|s[./]?\s?a|s/s|me|epp|eirell?i|mei|slu|unipessoal|sociedade an[ôo]nima|em recupera[çc][ãa]o judicial|limitada)\.?(?:\s*[-–]\s*matriz)?$", "", s).strip()

    def palavra(i: int, p: str) -> str:
        if i and p in PEQUENAS:
            return p.lower()
        return p if not re.search("[AEIOUÀ-Ü]", p) or (i == 0 and len(p) <= 3 and p not in {"SAO", "SÃO", "RIO", "BOM", "BOA", "SOL", "LUZ", "ANA", "LEO"}) else p.capitalize()
    return " ".join(palavra(i, p) for i, p in enumerate(s.split())) if s.isupper() else s


# ---------------------------------------------------------------- o que é novo

def novo_estado(r: dict, n: dict) -> dict:
    """O que fica guardado depois do envio (coluna `enviado`)."""
    return {**{s["id"]: s["chave"] for s in r["secoes"]}, "novidades_ate": n["ate"], "emendas_mes": n["mesEmendas"]}


def desde_de(enviado: dict | None, hoje: dt.date) -> dt.date:
    """O primeiro dia que conta como novo."""
    ultimo = (enviado or {}).get("novidades_ate")
    inicio = dt.date.fromisoformat(ultimo) + dt.timedelta(days=1) if ultimo else hoje - dt.timedelta(days=DIAS_PRIMEIRO)
    return max(inicio, hoje - dt.timedelta(days=DIAS_MAXIMO))


def novidades(r: dict, n: dict, enviado: dict | None, hoje: dt.date) -> dict | None:
    """O que mostrar do lugar, ou None se não há nada novo. `n` é o arquivo da coleta."""
    if "quem" not in r:
        raise SystemExit(f"o resumo de {r['alvo']} no site ainda é o antigo: publique o site antes de mandar o boletim")
    d, primeiro = n["lugares"][r["alvo"]], not enviado
    desde, ate = desde_de(enviado, hoje).isoformat(), n["ate"]
    secoes = {s["id"]: s for s in r["secoes"]}
    mudou = {k for k, s in secoes.items() if primeiro or enviado.get(k) != s["chave"]}
    # As licitações abertas valem no primeiro e-mail mesmo que sejam antigas: ainda dá tempo de acompanhar.
    lics = [x for x in d["licitacoes"] if x["publicada"] <= ate and (primeiro or x["publicada"] >= desde) and x["prazo"] >= hoje.isoformat()]
    dias = [v for k, v in d["contratos"]["dias"].items() if desde <= k <= ate]
    contratos = {"n": sum(x[0] for x in dias), "total": sum(x[1] for x in dias), "desde": desde,
                 "maiores": agrupar([x for x in d["contratos"]["maiores"] if desde <= x["publicado"] <= ate])[:ITENS]}
    emendas = d["emendas"] if d["emendas"] and (primeiro or enviado.get("emendas_mes") != d["emendas"]["mes"]) else None
    b = {"r": r, "primeiro": primeiro, "secoes": secoes, "mudou": mudou, "desde": desde, "emendas": emendas,
         "obras": [x for x in lics if x["obra"]], "compras": [x for x in lics if not x["obra"]], "contratos": contratos if contratos["n"] else None}
    return b if mudou or b["obras"] or b["compras"] or b["contratos"] or emendas else None


def agrupar(contratos: list[dict]) -> list[dict]:
    """Contratos da mesma coisa viram uma linha: "Caminhões, em 2 contratos". Sem título, cada um fica na sua."""
    grupos: dict[object, dict] = {}
    for x in contratos:
        g = grupos.setdefault(x["titulo"].lower() or id(x), {**x, "valor": 0.0, "n": 0, "empresas": set()})
        g["valor"] += x["valor"]
        g["n"] += 1
        g["empresas"].add(x["quem"])
    return sorted(grupos.values(), key=lambda x: -x["valor"])


# ---------------------------------------------------------------- as seções
# Cada seção é um dicionário, e dele saem o HTML e o texto puro:
# {"pergunta", "caixa", "barras": [(nome, de 100, cor)], "texto", "itens": [(título, detalhe, valor, link)], "link": (url, texto)}
# No texto, **isto** é negrito.

def _quem(r: dict) -> str:
    return r["quem"]


def _de(r: dict, nome: str) -> str:
    """"do Distrito Federal", "da Bahia", "de Joinville"."""
    return f"{r.get('de', 'de')} {nome}"


def _o(r: dict, nome: str) -> str:
    """Depois de "seguir": "o Distrito Federal", "a Bahia", "Joinville"."""
    return {"do": "o ", "da": "a "}.get(r.get("de"), "") + nome


def s_cem(b: dict) -> dict | None:
    r = b["r"]
    t = r.get("retrato")
    if not t or not t["areas"]:
        return None
    parecidas = "Nas cidades do mesmo tamanho" if r["esfera"] == "mun" else "Nos estados"
    cinza = "#8a8371"
    resto = 100 - sum(v for _, v in t["areas"])
    return {"caixa": True, "pergunta": f"Em {t['ano']}, de cada R$ 100 que {_quem(r)} gastou:",
            "barras": [(n, v, VERDE) for n, v in t["areas"]] + ([("Todas as outras áreas", resto, cinza)] if resto > 0 else []),
            "texto": f"No total, foram **{t['totalTexto']}**, ou **{t['porMorador']}** por morador." + (f" {parecidas}, o valor do meio é {t['mediana']}." if t["mediana"] else ""),
            "depois": t.get("aviso"),   # só no DF: o que a União paga direto, fora destas contas
            "link": (r["url"] + "#areas", "Ver todas as áreas")}


def s_andamento(b: dict) -> dict | None:
    s = b["secoes"].get("andamento")
    if not s or "andamento" not in b["mudou"] or not s.get("de100"):
        return None
    ano, ate = s["chave"].split("-")[0], s["curto"].removeprefix("as contas até ")
    entrou, pago = s["de100"]
    return {"pergunta": f"Como está {ano}, até {ate}?",
            "barras": [("Já entraram, de cada R$ 100 previstos para o ano", entrou, VERDE), ("Já foram pagos, de cada R$ 100 que pode gastar no ano", pago, VERDE)],
            "link": (f"{b['r']['url']}#ano-atual", f"Ver as contas de {ano}")}


def _itens_licitacao(xs: list[dict]) -> list[tuple]:
    return [(x["titulo"] or "Licitação sem descrição clara", f"Propostas até {dia(x['prazo'])}", moeda(x["valor"]) if x["valor"] else "valor não informado", x["url"]) for x in xs[:ITENS]]


def s_licitacoes(b: dict) -> dict | None:
    quem, obras, compras = _quem(b["r"]), b["obras"], b["compras"]
    xs, coisa, uma = (obras, "obras", "obra") if obras else (compras, "licitações", "licitação")
    if not xs:
        return None
    if b["primeiro"]:
        verbo = ("está" if len(xs) == 1 else "estão") + (" em licitação" if obras else (" aberta" if len(xs) == 1 else " abertas"))
        texto = f"**{quantas(len(xs))} {uma if len(xs) == 1 else coisa}** {verbo}."
    elif obras:
        texto = f"**{quantas(len(xs))} {uma if len(xs) == 1 else coisa}** {'entrou' if len(xs) == 1 else 'entraram'} em licitação desde {dia(b['desde'])}."
    else:
        texto = f"Abriu **{quantas(len(xs)).lower()} {uma if len(xs) == 1 else coisa}** desde {dia(b['desde'])}."
    texto += f" O valor é a estimativa {'da' if quem.startswith('a ') else 'do'} {quem[2:]}."
    if len(xs) > ITENS:
        texto += " As maiores:"
    s = {"pergunta": f"Que obras {quem} quer contratar?" if obras else f"O que {quem} quer comprar?", "texto": texto, "itens": _itens_licitacao(xs)}
    # Dos estados só se coletam as concorrências: não dá para dizer quantas outras licitações há.
    if obras and compras and b["r"]["esfera"] == "mun":
        n = len(compras)
        s["depois"] = f"Além das obras, {quantas(n).lower()} {'licitação de compra ou serviço está aberta' if n == 1 else 'licitações de compras e serviços estão abertas'}."
        if not b["primeiro"]:
            s["depois"] = s["depois"].replace("está aberta", "abriu no período").replace("estão abertas", "abriram no período")
    return s


def _item_contrato(x: dict) -> tuple:
    quem = f"{len(x['empresas'])} contratados" if len(x["empresas"]) > 1 else "" if x["pessoa"] else nome_empresa(x["quem"])
    if not x["titulo"]:   # o portal não diz o que foi contratado
        return f"Contrato com {quem}" if quem else "Contrato sem descrição", "", moeda(x["valor"]), x["url"]
    return x["titulo"], " · ".join(p for p in (quem, f"{x['n']} contratos" if x["n"] > 1 else "") if p), moeda(x["valor"]), x["url"]


def s_contratos(b: dict) -> dict | None:
    r, k = b["r"], b["contratos"]
    link = (r["url"] + "#contratos", "Ver os contratos do ano")
    if k:
        n = k["n"]
        # O nome de uma pessoa não acrescenta nada a quem lê, e a pessoa não é uma empresa: fica só o que ela foi contratada para fazer.
        itens = [_item_contrato(x) for x in k["maiores"]]
        return {"pergunta": f"O que {_quem(r)} contratou?", "itens": itens, "link": link if "contratos" in b["secoes"] else None,
                "texto": f"Publicou **{numero(n)} {'contrato' if n == 1 else 'contratos'}** desde {dia(b['desde'])}, {'no valor de' if n == 1 else 'que somam'} **{moeda(k['total'])}**."
                         + (" Os maiores:" if n > len(itens) else "")}
    s = b["secoes"].get("contratos")
    if not s or "contratos" not in b["mudou"]:
        return None
    n = s["numeros"]
    return {"pergunta": s["pergunta"], "texto": f"Publicou **{n[0]['valor']} {'contrato' if n[0]['valor'] == '1' else 'contratos'}**, que somam **{extenso(n[1]['valor'])}**. {s['texto'] or ''}".strip(), "link": link}


def extenso(curto: str) -> str:
    """"R$ 1,5 bi" → "R$ 1,5 bilhão": o resumo traz o valor curto."""
    m = re.fullmatch(r"R\$ ([\d.]+)(?:,(\d))? (mi|bi|tri)", curto)
    if not m:
        return curto
    inteiro, dec, un = int(m[1].replace(".", "")), m[2] or "0", {"mi": "milh", "bi": "bilh", "tri": "trilh"}[m[3]]
    return f"R$ {m[1]}{'' if dec == '0' else ',' + dec} {un}{'ão' if inteiro < 2 else 'ões'}"


def s_emendas(b: dict) -> dict | None:
    r, m, s = b["r"], b["emendas"], b["secoes"].get("emendas")
    ano = s if s and "emendas" in b["mudou"] else None
    if not m and not ano:
        return None
    partes, itens = [], []
    if ano:
        n = ano["numeros"]
        partes.append(f"Em {ano['chave']}, {'a cidade' if r['esfera'] == 'mun' else 'o estado'} recebeu **{extenso(n[0]['valor'])}** em emendas de deputados e senadores, ou {n[1]['valor']} por morador.")
    if m:
        a, mes = m["mes"].split("-")
        nome = MESES[int(mes) - 1] + (f" de {a}" if ano or int(mes) == 12 else "")
        quem = _quem(r)
        partes.append(f"Em {nome}, {quem} recebeu **{moeda(m['total'])}**{'' if ano else ' de deputados e senadores'}, de {quantas(m['n']).lower()} {'emenda' if m['n'] == 1 else 'emendas'}." + (" As maiores:" if m["n"] > len(m["maiores"]) else ""))
        itens = [(x["para"] or "Uso não informado", ", ".join(p for p in (x["autor"], x.get("cargo")) if p), moeda(x["valor"]), None) for x in m["maiores"]]
    return {"pergunta": "Chegou dinheiro de emenda?" if m else ano["pergunta"], "texto": " ".join(partes), "itens": itens, "link": (r["url"] + "#emendas", "Ver as emendas")}


def s_capag(b: dict) -> dict | None:
    s = b["secoes"].get("capag")
    if not s or "capag" not in b["mudou"]:
        return None
    return {"pergunta": s["pergunta"], "texto": f"A nota do Tesouro é **{s['numeros'][0]['valor']}**. {s['texto']}", "link": (b["r"]["url"] + "#capag", "Ver a nota")}


def secoes_do(b: dict) -> list[dict]:
    if b["primeiro"]:   # o retrato vem primeiro; a nota do Tesouro só aparece quando sair uma nova
        xs = [s_cem(b), s_andamento(b), s_licitacoes(b), s_contratos(b), s_emendas(b)]
    else:
        xs = [s_licitacoes(b), s_contratos(b), s_emendas(b), s_andamento(b), s_cem(b) if "contas" in b["mudou"] else None, s_capag(b)]
    return [x for x in xs if x]


# ---------------------------------------------------------------- assunto e prévia

def destaques(b: dict) -> list[str]:
    """"4 obras em licitação", "25 contratos novos"… para o assunto."""
    xs = []
    if n := len(b["obras"]):
        xs.append(f"{n} {'obra' if n == 1 else 'obras'} em licitação")
    elif n := len(b["compras"]):
        xs.append(f"{n} {'licitação aberta' if n == 1 else 'licitações abertas'}")
    if b["contratos"]:
        n = b["contratos"]["n"]
        xs.append(f"{numero(n)} {'contrato novo' if n == 1 else 'contratos novos'}")
    if b["emendas"] and len(xs) < 2:
        xs.append(f"{moeda(b['emendas']['total'])} em emendas")
    for k in ("contas", "andamento", "capag", "emendas", "contratos"):
        if len(xs) < 2 and k in b["mudou"] and not (k == "emendas" and b["emendas"]) and not (k == "contratos" and b["contratos"]):
            xs.append(b["secoes"][k]["curto"])
    return xs[:2]


def assunto(blocos: list[dict], hoje: dt.date) -> str:
    titulos = nomes([b["r"] for b in blocos])
    todos_novos = all(b["primeiro"] for b in blocos)
    if len(blocos) == 1:
        b = blocos[0]
        dono = "da prefeitura" if b["r"]["esfera"] == "mun" else "do estado" if b["r"]["uf"] != "DF" else "do governo"
        return f"{titulos[0]}: para onde vai o dinheiro {dono}" if b["primeiro"] else f"{titulos[0]}: {juntar(destaques(b))}"
    lista = juntar(titulos) if len(titulos) <= 3 else f"{', '.join(titulos[:2])} e mais {len(titulos) - 2}"
    return f"{lista}: " + ("para onde vai o dinheiro público" if todos_novos else f"as novidades de {MESES[hoje.month - 1]}")


def previa(b: dict) -> str:
    """O que aparece ao lado do assunto na caixa de entrada."""
    t = b["r"].get("retrato")
    if b["primeiro"] and t and t["areas"]:
        return f"De cada R$ 100, {juntar([f'R$ {v} foram para {n[:1].lower() + n[1:]}' if i == 0 else f'R$ {v} para {n[:1].lower() + n[1:]}' for i, (n, v) in enumerate(t['areas'])])}."
    itens = [x["titulo"] for x in [*(b["obras"] or b["compras"])[:2], *(b["contratos"] or {}).get("maiores", [])[:2]] if x["titulo"]]
    return ". ".join(x.rstrip("….") for x in itens) + "." if itens else "Veja o que saiu desde o último e-mail."


# ---------------------------------------------------------------- HTML

def _rico(t: str) -> str:
    """Escapa, põe o **negrito** e não deixa "R$ 100" quebrar no meio."""
    t = re.sub(r"\*\*(.+?)\*\*", rf'<strong style="color:{TINTA};">\1</strong>', e(t))
    return re.sub(r"R\$ (?=\d)", "R$&nbsp;", re.sub(r"(R\$ [\d.,]+) (mil|milh|bilh|trilh)", r"\1&nbsp;\2", t))


def _p(t: str, estilo: str = "margin:0;") -> str:
    return f'<p style="{estilo}font-size:16px;line-height:1.5;color:{TEXTO};">{_rico(t)}</p>'


def _barra(nome: str, v: int, cor: str) -> str:
    # Tabela, e não <div>: o Outlook do Windows não respeita a altura de um <div>.
    cheio = max(1, min(100, v))
    vazio = f'<td style="height:10px;line-height:10px;font-size:0;background:{LINHA_FINA};">&nbsp;</td>' if cheio < 100 else ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td style="padding:0 12px 5px 0;font-size:16px;line-height:1.3;color:{TINTA};">{_rico(nome)}</td>'
            f'<td align="right" valign="bottom" style="padding:0 0 5px;font-family:{SERIF};font-size:20px;font-weight:700;line-height:1.1;white-space:nowrap;color:{TINTA};">R$&nbsp;{v}</td></tr></table>'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 14px;"><tr><td width="{cheio}%" style="width:{cheio}%;height:10px;line-height:10px;font-size:0;background:{cor};">&nbsp;</td>{vazio}</tr></table>')


def _itens(itens: list[tuple]) -> str:
    linhas = ""
    for titulo, detalhe, valor, url in itens:
        nome = f'<a href="{e(url)}" style="color:{TINTA};text-decoration:underline;text-decoration-color:#a79f8c;">{e(titulo)}</a>' if url else e(titulo)
        det = f'<div style="margin-top:3px;font-size:14px;line-height:1.4;color:{CINZA};">{e(detalhe)}</div>' if detalhe else ""
        val = f"font-family:{SERIF};font-size:17px;font-weight:700;white-space:nowrap;color:{TINTA};" if valor.startswith("R$") else f"width:84px;font-size:14px;color:{CINZA};"
        linhas += (f'<tr><td valign="top" style="padding:12px 14px 12px 0;border-top:1px solid {LINHA_FINA};word-break:break-word;overflow-wrap:anywhere;font-size:16px;line-height:1.4;color:{TINTA};">{nome}{det}</td>'
                   f'<td align="right" valign="top" style="padding:12px 0;border-top:1px solid {LINHA_FINA};line-height:1.35;{val}">{_rico(valor)}</td></tr>')
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:12px 0 4px;">{linhas}</table>'


def _secao(s: dict, nivel: str) -> str:
    link = f'<a href="{e(s["link"][0])}" style="display:inline-block;padding:10px 0;font-size:15px;font-weight:600;color:{VERDE};text-decoration:underline;">{e(s["link"][1])}</a>' if s.get("link") else ""
    barras = "".join(_barra(*x) for x in s.get("barras", []))
    texto = _p(s["texto"]) if s.get("texto") else ""
    itens = _itens(s["itens"]) if s.get("itens") else ""
    depois = _p(s["depois"], "margin:8px 0 6px;") if s.get("depois") else ""
    if s.get("caixa"):
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 22px;background:#ffffff;border:1px solid {LINHA};"><tr><td style="padding:22px 20px 10px;">'
                f'<{nivel} style="margin:0 0 18px;font-family:{SERIF};font-size:22px;line-height:1.25;color:{TINTA};">{_rico(s["pergunta"])}</{nivel}>{barras}{texto}{depois}{link}</td></tr></table>')
    espaco = 14 if barras else 8
    return (f'<div style="padding:22px 0 12px;border-top:1px solid {LINHA};"><{nivel} style="margin:0 0 {espaco}px;font-family:{SERIF};font-size:20px;line-height:1.25;color:{TINTA};">'
            f'{_rico(s["pergunta"])}</{nivel}>{barras}{texto}{itens}{depois}{link}</div>')


PRIMEIRO = "Este é o primeiro e-mail, com um resumo das contas. Depois, só escrevemos quando sair dado novo, no máximo uma vez por mês."


def _titulo(b: dict, nome: str, hoje: dt.date) -> str:
    return f"Para onde vai o dinheiro público {_de(b['r'], nome)}" if b["primeiro"] else f"{nome}: as novidades de {MESES[hoje.month - 1]}"


def documento(blocos: list[dict], hoje: dt.date, marca: str, sair: list[tuple[str, str]], sair_tudo: str) -> tuple[str, str, str]:
    """(assunto, HTML, texto puro). `sair` é (nome do lugar, link) de cada lugar do e-mail, na ordem dos blocos."""
    sair = [(_o(b["r"], t), u) for b, (t, u) in zip(blocos, sair)]
    titulos, varios = nomes([b["r"] for b in blocos]), len(blocos) > 1
    todos_novos = all(b["primeiro"] for b in blocos)
    ass = assunto(blocos, hoje)
    mes = f"{MESES[hoje.month - 1].capitalize()} de {hoje.year}"
    corpo, texto = [f'<p style="margin:0 0 8px;font-size:14px;font-weight:600;color:{VERDE};">{mes}</p>'], []

    def h(nivel: str, t: str, tam: int) -> str:
        return f'<{nivel} class="{nivel}" style="margin:0 0 12px;font-family:{SERIF};font-size:{tam}px;line-height:1.17;color:{TINTA};">{_rico(t)}</{nivel}>'

    if varios:
        geral = "Para onde vai o dinheiro público" if todos_novos else f"As novidades de {MESES[hoje.month - 1]}"
        corpo.append(h("h1", geral, 30))
        texto.append(geral.upper())
        if todos_novos:
            corpo.append(_p(PRIMEIRO, "margin:0 0 20px;"))
            texto.append(PRIMEIRO)
    for i, (b, nome) in enumerate(zip(blocos, titulos)):
        secoes = secoes_do(b)
        if varios:
            corpo.append(f'<div style="{"margin-top:40px;" if i else ""}padding-top:24px;border-top:3px solid {TINTA};">{h("h2", nome, 26)}</div>')
            texto.append(nome.upper())
            intro = None if todos_novos or not b["primeiro"] else f"Você começou a seguir {_o(b['r'], nome)}. Este é o resumo das contas."
        else:
            corpo.append(h("h1", _titulo(b, nome, hoje), 30))
            texto.append(_titulo(b, nome, hoje).upper())
            intro = PRIMEIRO if b["primeiro"] else None
        if intro:
            corpo.append(_p(intro, "margin:0 0 20px;"))
            texto.append(intro)
        if not b["primeiro"]:
            corpo.append('<div style="height:8px;line-height:8px;font-size:0;">&nbsp;</div>')
        corpo += [_secao(s, "h3" if varios else "h2") for s in secoes]
        texto += [_puro(s) for s in secoes]
        corpo.append(f'<p style="margin:12px 0 0;"><a href="{e(b["r"]["url"])}" style="display:block;padding:16px 20px;background:{VERDE};color:#ffffff;text-align:center;text-decoration:none;font-weight:600;font-size:17px;">Ver a página {e(_de(b["r"], nome))}</a></p>')
        texto.append(f"Ver a página {_de(b['r'], nome)}: {b['r']['url']}")
    passe = f"**Conhece alguém {_de(blocos[0]['r'], titulos[0])}?** Encaminhe este e-mail. Se achou um erro ou ficou com dúvida, é só responder."
    corpo.append(f'<div style="margin:26px 0 0;padding:20px 0 0;border-top:1px solid {LINHA};">{_p(passe)}</div>')
    porque = f"Você recebe este e-mail porque pediu para seguir {juntar([_o(b['r'], t) for b, t in zip(blocos, titulos)])}. Os números vêm do Tesouro, da CGU, do Portal Nacional de Contratações Públicas e de outras fontes oficiais."
    links = "".join(f'<a href="{e(u)}" style="display:inline-block;padding:8px 18px 8px 0;color:{VERDE};">Parar de seguir {e(t)}</a> ' for t, u in sair)
    # O espaço em branco depois da prévia impede que o começo do e-mail apareça junto dela.
    escondido = f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{e(previa(blocos[0]))}{"&#847;&zwnj;&nbsp;" * 60}</div>'
    doc = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="color-scheme" content="light"><title>{e(ass)}</title>
<style>@media (min-width:640px){{.fora{{padding:28px 0!important}}.lado{{padding-left:36px!important;padding-right:36px!important}}.h1{{font-size:34px!important}}}}</style></head>
<body style="margin:0;padding:0;background:#e9e4d8;">{escondido}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#e9e4d8;"><tr><td align="center" class="fora" style="padding:0;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#f7f4ec;font-family:{SANS};">
<tr><td class="lado" style="padding:16px 20px;background:{TINTA};font-family:{SERIF};font-size:19px;font-weight:700;line-height:24px;white-space:nowrap;color:#f7f4ec;"><img src="{marca}" width="35" height="24" alt="" style="vertical-align:-5px;margin-right:10px;border:0;">Orçamento Brasileiro</td></tr>
<tr><td class="lado" style="padding:28px 20px 32px;">
{chr(10).join(corpo)}
</td></tr></table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;font-family:{SANS};"><tr><td class="lado" style="padding:18px 20px 28px;font-size:14px;line-height:1.5;color:{TEXTO};">{e(porque)}
<div style="margin-top:6px;">{links}<a href="{e(sair_tudo)}" style="display:inline-block;padding:8px 0;color:{VERDE};">Sair de tudo</a></div></td></tr></table>
</td></tr></table></body></html>"""
    texto += [passe.replace("**", ""), f"—\n{porque}\n" + "\n".join(f"Parar de seguir {t}: {u}" for t, u in sair) + f"\nSair de tudo: {sair_tudo}\n"]
    return ass, doc, "\n\n".join(texto)


def _puro(s: dict) -> str:
    linhas = [s["pergunta"]]
    linhas += [f"  R$ {v}: {n}" for n, v, _ in s.get("barras", [])]
    if s.get("texto"):
        linhas.append(s["texto"].replace("**", ""))
    for titulo, detalhe, valor, url in s.get("itens") or []:
        linhas.append(f"- {titulo}: {valor}" + (f" ({detalhe})" if detalhe else "") + (f"\n  {url}" if url else ""))
    if s.get("depois"):
        linhas.append(s["depois"].replace("**", ""))
    if s.get("link"):
        linhas.append(f"{s['link'][1]}: {s['link'][0]}")
    return "\n".join(linhas)


def lembrete(resumos: list[dict], link: str, sair: str, marca: str, prazo: int) -> tuple[str, str, str]:
    """(assunto, HTML, texto puro) do único lembrete a quem não confirmou. O desenho é o do e-mail de confirmação
    (site/servidor/seguir.ts), com os mesmos links: o de confirmar e o de sair."""
    titulos = nomes(resumos)
    lugares = juntar([_o(r, t) for r, t in zip(resumos, titulos)])
    contas = juntar([_de(r, t) for r, t in zip(resumos, titulos)])
    contas_html = juntar([_de(r, f'<strong style="color:{TINTA};">{e(t)}</strong>') for r, t in zip(resumos, titulos)])
    ass = f"Ainda falta confirmar: seguir {lugares}"
    pedido = "Há alguns dias, alguém (esperamos que você) pediu para receber por este e-mail as novidades das contas"
    depois = "Depois disso, mandamos no máximo um e-mail por mês, e só quando sair dado novo"
    unico = f"Este é o único lembrete. Não foi você? É só ignorar: sem a confirmação, apagamos o endereço {prazo} dias depois do pedido."
    texto = "\n".join([
        f"Ainda falta um clique para seguir {lugares}.", "",
        f"{pedido} {contas}. O pedido ainda não foi confirmado. Para confirmar, abra:", link, "",
        f"{depois}.", "", unico, "", f"Parar de seguir e apagar meu endereço agora: {sair}", "", "Orçamento Brasileiro · orcamento.com.br", ""])
    doc = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="color-scheme" content="light"><title>{e(ass)}</title></head>
<body style="margin:0;padding:0;background:#e9e4d8;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#e9e4d8;"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#f7f4ec;border-top:4px solid {VERDE};">
<tr><td style="padding:32px 32px 28px;font-family:{SANS};color:{TINTA};">
<p style="margin:0 0 20px;font-family:{SERIF};font-size:19px;font-weight:700;white-space:nowrap;"><img src="{marca}" width="35" height="24" alt="" style="vertical-align:-4px;margin-right:10px;border:0;">Orçamento Brasileiro</p>
<h1 style="margin:0 0 20px;font-family:{SERIF};font-size:28px;line-height:1.2;">Ainda falta um clique para seguir {e(lugares)}</h1>
<p style="margin:0 0 24px;font-size:16px;line-height:1.55;color:{TEXTO};">{pedido} {contas_html}. O pedido ainda não foi confirmado.</p>
<p style="margin:0 0 24px;"><a href="{e(link)}" style="display:inline-block;padding:15px 26px;background:{VERDE};color:#ffffff;text-decoration:none;font-weight:600;font-size:16px;">Confirmar e seguir</a></p>
<p style="margin:0 0 20px;font-size:15px;line-height:1.55;color:{TEXTO};">{depois}: contas, obras, contratos e emendas.</p>
<p style="margin:0;padding-top:16px;border-top:1px solid {LINHA};font-size:13px;line-height:1.5;color:{CINZA};">{unico}<br><a href="{e(sair)}" style="display:inline-block;padding:8px 0;color:{VERDE};">Parar de seguir e apagar meu endereço agora</a></p>
</td></tr></table>
<p style="margin:16px 0 0;font-family:{SANS};font-size:12px;color:{CINZA};">Orçamento Brasileiro · dados abertos das contas públicas · orcamento.com.br</p>
</td></tr></table></body></html>"""
    return ass, doc, texto
