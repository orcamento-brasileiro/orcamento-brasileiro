"""Robô das Câmaras de Alagoas com sites `<cidade>.al.leg.br` da família `legislativo-al` (14 Câmaras no PNTP 2026).

O site é Laravel com Inertia (React): a página `/servidores` traz os dados no atributo `data-page` do HTML, um JSON
com `props.items` paginado como no Laravel ({data, current_page, last_page, total, per_page}). Sem captcha, sem login.

- `?per_page=100&page=N` pagina (o padrão é 15 por página).
- `?referencia=<trecho>` filtra pelo mês, mas por trecho do texto (LIKE): `9/2026` também traz `09/2026`, e `1/2026`
  traria `11/2026`. Cada Câmara escreve o mês de um jeito, às vezes vários no mesmo site (`11/2026`, `9/2026`,
  `2026-01`, `2026-2`). Por isso o robô pede o ano inteiro (`referencia=2026`, que pega todos os jeitos) e separa os
  meses ele mesmo.
- Cada linha tem nome, regime, cargo, secretaria, referência, `valor_bruto`, `valor_liquido`, `descontos` e
  `attachments`. Há também `cpf_format` (mascarado), que o robô nunca lê.

As Câmaras publicam de dois jeitos:
1. Uma linha por pessoa e mês (Anadia, Campo Alegre, Carneiros, Inhapi...). O vereador é reconhecido pelo cargo
   (`comum.mandato`). Campo Alegre troca as colunas em vários meses (regime "VEREADOR", cargo "ELETIVO NOVO" ou
   "SUBSIDIOS VEREADORES"): quando o cargo não é um nome de cargo de verdade, vale o regime. A mesma pessoa às vezes
   aparece duas vezes no mesmo mês (o arquivo do mês foi carregado de novo): linhas iguais contam uma vez; se os
   valores forem diferentes, vale a carregada por último (o maior id).
2. Uma linha por folha ("FOLHA VEREADORES", "FOLHA EFETIVOS"...) com o total e o PDF do mês anexado (Belo Monte,
   Jacaré dos Homens, Major Isidoro, Satuba). O PDF é o "Resumo Analítico da Folha" do programa de folha, com texto:
   uma linha por vereador com matrícula, nome, admissão, cargo, bruto, descontos e líquido (Satuba tem mais colunas
   de proventos antes do bruto, e o CPF). O robô lê só o PDF da folha dos vereadores, apaga do texto tudo o que parece
   CPF antes de qualquer leitura, e só aceita a linha em que bruto − descontos = líquido. Se o mês escrito no PDF
   ("Folha: Novembro/2026", "Folha : 08/2026") não for o mês da linha do site, o arquivo fica de fora.

   Alguns desses PDFs foram feitos por cima de um modelo antigo, e numa mesma linha há dois textos desenhados no mesmo
   lugar (o de 2025 e o de 2013); extraído do jeito normal, as letras se misturam ("VVEERREEAADDOORR", "36..706020").
   O texto de cada linha é desenhado em pedaços, da esquerda para a direita; um pedaço que volta para trás e cai em
   cima de outro já desenhado é a camada de baixo, e sai. O que sobra bate com o total da folha.

Outras Câmaras de AL com o mesmo endereço `/servidores` (Cacimbinhas, Campo Grande, Girau do Ponciano, Messias...;
21/12/2026; o link do PNTP, `portal.<cidade>.al.leg.br`, já não existe) abrem para qualquer programa uma página
"Security Check Required" em vez do site: uma verificação anti-robô. O robô não tenta passar por ela; anota a barreira
(`anti-robo`) para o índice de transparência e o órgão fica como erro, com o motivo.

Câmara que não publica nada no ano corrente nem nos dois anteriores fica `sem-consulta` com o último mês que houver
(Batalha parou em 2019, e o anexo nem é PDF).
"""

from __future__ import annotations

import html
import io
import json
import re
from datetime import date
from urllib.parse import urlencode, urlsplit

from ..comum import Http, Linha, SemConsulta, anotar_barreira, mandato, sem_acento

EMPRESAS = ("legislativo-al",)
PAGINA = 100
ANOS = 3   # o ano corrente e os dois anteriores
MESES_NOME = {m: i for i, m in enumerate(("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                          "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"), 1)}


class Portal:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http()

    def fonte(self) -> str:
        return f"{self.base}/servidores"

    def pagina(self, referencia: str = "", page: int = 1) -> dict:
        """Os `props` da página /servidores (filtrada pelo trecho `referencia`)."""
        q = {"per_page": PAGINA, "page": page} | ({"referencia": referencia} if referencia else {})
        st, corpo = self.http.chamar(f"{self.fonte()}?{urlencode(q)}", cabecalhos={"Accept": "text/html"})
        if b"Security Check Required" in corpo[:5000]:
            anotar_barreira("anti-robo")
            raise ConnectionError(f"o site abre a página 'Security Check Required' em vez da consulta (verificação "
                                  f"anti-robô): {self.fonte()}")
        if st == 404:
            raise SemConsulta(f"{self.fonte()} não existe (404)")
        if st >= 400:
            raise ConnectionError(f"{self.fonte()}: {st} {corpo[:80]!r}")
        return props(corpo.decode("utf-8", "replace"))

    def todas(self, referencia: str) -> list[dict]:
        out, page = [], 1
        while True:
            itens = self.pagina(referencia, page).get("items") or {}
            out += itens.get("data") or []
            if page >= int(itens.get("last_page") or 1) or not itens.get("data"):
                return out
            page += 1

    def arquivo(self, url: str) -> bytes:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "*/*"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo


def props(pagina_html: str) -> dict:
    """O `props` do JSON que o Inertia põe na página (atributo data-page)."""
    m = re.search(r'data-page="([^"]*)"', pagina_html) or \
        re.search(r'<script[^>]*data-page[^>]*>(.*?)</script>', pagina_html, re.S)
    if not m:
        raise SemConsulta("a página /servidores não tem os dados do portal (data-page)")
    pagina = json.loads(html.unescape(m.group(1)))
    if not str(pagina.get("component") or "").endswith("Servidores/Index"):
        raise SemConsulta(f"a página /servidores mostra outra coisa ({pagina.get('component')})")
    return pagina.get("props") or {}


def base_do_link(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{p.netloc.removeprefix('www.')}"


def mes_da_referencia(ref) -> tuple[int, int] | None:
    s = str(ref or "").strip()
    m = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{4})", s) or re.fullmatch(r"(\d{4})\s*-\s*(\d{1,2})", s)
    if not m:
        return None
    a, b = (int(x) for x in m.groups())
    ano, mes = (b, a) if a <= 12 and b > 12 else (a, b)
    return (ano, mes) if 1 <= mes <= 12 else None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return valor(str(v))


def valor(s: str) -> float | None:
    """'5.193,72' e '528.62' (os dois jeitos aparecem na mesma linha do PDF)."""
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2}", s):
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2}", s):
        return float(s.replace(",", ""))
    return None


# --- linha por pessoa ---

_SEM_CARGO = re.compile(r"^\s*(ELETIV|SUBSIDIO|AGENTE\s+POLITICO\s*$|$)")
_SUBSIDIO_VEREADOR = re.compile(r"^\s*SUBSIDIOS?\s+(DE\s+|DOS\s+)?VEREADOR")


def cargo_de_mandato(r: dict) -> tuple[str, str, str] | None:
    """(mandato, cargo como está no site, a outra coluna como situação) de uma linha por pessoa, ou None."""
    cargo, regime = str(r.get("cargo") or "").strip(), str(r.get("regime") or "").strip()
    if m := mandato(cargo):
        return m, cargo, regime
    if _SEM_CARGO.search(sem_acento(cargo)) and (m := mandato(regime)):
        return m, regime, cargo   # Campo Alegre: regime "VEREADOR", cargo "ELETIVO NOVO" / "SUBSIDIOS VEREADORES"
    if _SUBSIDIO_VEREADOR.search(sem_acento(cargo)):
        return "vereador", cargo, regime
    return None


def folha_agregada(r: dict) -> bool:
    """A linha é o total de uma folha ("FOLHA VEREADORES"), não uma pessoa."""
    return sem_acento(r.get("nome") or "").strip().startswith("FOLHA ")


def folha_de_vereadores(r: dict) -> bool:
    t = sem_acento(" ".join(str(r.get(k) or "") for k in ("nome", "cargo", "regime")))
    return folha_agregada(r) and "VEREAD" in t and not re.search(r"13|DECIMO|FERIAS|RESCIS|ADIANT", t)


def pessoas(regs: list[dict], do_orgao: set[str]) -> list[tuple[dict, str, str, str]]:
    """[(linha, mandato, cargo, situação)] uma por pessoa no mês; repetida, vale a última carregada (maior id)."""
    por_nome: dict[str, list] = {}
    for r in regs:
        if folha_agregada(r) or not (mc := cargo_de_mandato(r)) or mc[0] not in do_orgao:
            continue
        if _num(r.get("valor_bruto")) is None and _num(r.get("valor_liquido")) is None:
            continue
        por_nome.setdefault(re.sub(r"\s+", " ", sem_acento(r.get("nome") or "")).strip(), []).append((r, *mc))
    return [max(rs, key=lambda x: int(x[0].get("id") or 0)) for nome, rs in por_nome.items() if nome]


# --- PDF da folha ---

_CPF = re.compile(r"[\dXx*]{3}\.?[\dXx*]{3}\.?[\dXx*]{3}-?[\dXx*]{2}(?!\d)|(?<!\d)\d{11}(?!\d)")


def camada_de_baixo(chars: list[dict]) -> set[int]:
    """Os ids dos caracteres de um texto desenhado por cima de outro na mesma linha (ver a docstring do módulo)."""
    linhas: list[tuple[float, list[dict]]] = []
    for c in chars:   # os caracteres vêm na ordem em que o PDF os desenha
        for top, cs in linhas:
            if abs(top - c["top"]) < 1.5:
                cs.append(c)
                break
        else:
            linhas.append((c["top"], [c]))
    sai: set[int] = set()
    for _, cs in linhas:
        pedacos, atual = [], []
        for c in cs:
            if atual and c["x0"] < atual[-1]["x0"] - 1:
                pedacos.append(atual)
                atual = []
            atual.append(c)
        pedacos.append(atual)
        ocupado: list[tuple[float, float]] = []   # os caracteres já desenhados (x0, x1)

        def por_cima(c):
            larg = max(c["x1"] - c["x0"], 0.1)
            return any(min(c["x1"], b) - max(c["x0"], a) > larg / 2 for a, b in ocupado)

        for p in pedacos:
            if sum(map(por_cima, p)) * 2 > len(p):
                sai |= {id(c) for c in p}
            else:
                ocupado += [(c["x0"], c["x1"]) for c in p]
    return sai


def texto_pdf(dados: bytes) -> str:
    """O texto do PDF sem a camada de baixo e sem nada que pareça CPF."""
    import pdfplumber
    partes = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for pg in pdf.pages:
            sai = camada_de_baixo(pg.chars)
            partes.append(pg.filter(lambda o, sai=sai: id(o) not in sai).extract_text() or "")
    return _CPF.sub(" ", "\n".join(partes))


def mes_do_pdf(texto: str) -> tuple[int, int] | None:
    m = re.search(r"Folha\s*:\s*(\d{1,2}|[A-Za-zÇç]+)\s*/\s*(\d{4})", texto)
    if not m:
        return None
    mes = int(m.group(1)) if m.group(1).isdigit() else MESES_NOME.get(sem_acento(m.group(1)))
    return (int(m.group(2)), mes) if mes else None


def linhas_do_pdf(texto: str) -> list[tuple[str, str, float, float]]:
    """[(nome, cargo, bruto, líquido)] das linhas "matrícula nome admissão cargo ... bruto descontos líquido"."""
    out = []
    for linha in texto.splitlines():
        m = re.match(r"^\s*\d{4,}\s+(.*)$", linha)
        if not m:
            continue
        t = m.group(1).split()
        vals = []
        while t and (v := valor(t[-1])) is not None:
            vals.insert(0, v)
            t.pop()
        if len(vals) < 3:
            continue
        nome = []
        while t and not re.search(r"\d", t[0]):
            nome.append(t.pop(0))
        while t and re.search(r"\d", t[0]):   # a data de admissão (o CPF já saiu do texto)
            t.pop(0)
        cargo = " ".join(t)
        bruto, desc, liq = vals[-3:]
        if not nome or not cargo or abs(bruto - desc - liq) > 0.02:
            continue
        out.append((" ".join(nome), cargo, bruto, liq))
    return out


# --- coleta ---


def _nome(s: str) -> str:
    return re.sub(r"\s+", " ", sem_acento(s or "")).strip()


def meses_de_outra_camara(out: list[Linha]) -> set[str]:
    """Os meses cujos nomes não aparecem em nenhum outro mês da mesma legislatura, quando os outros meses se repetem
    entre si: é a folha de outra Câmara carregada no lugar (Carneiros, 10/2026, traz os vereadores de São José da
    Tapera). Os vereadores são os mesmos de um mês para o outro dentro da legislatura (2021-2024, 2025-2028...)."""
    nomes: dict[str, set[str]] = {}
    for x in out:
        nomes.setdefault(x.competencia, set()).add(_nome(x.nome))
    fora = set()
    for comp, ns in nomes.items():
        leg = (int(comp[:4]) - 1) // 4
        outros = [v for k, v in nomes.items() if k != comp and (int(k[:4]) - 1) // 4 == leg]
        if len(ns) >= 3 and len(outros) >= 2 and not ns & set().union(*outros) and outros[0] & outros[1]:
            fora.add(comp)
    return fora


def coletar(orgao: dict, meses: int, portal: Portal | None = None,
            hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os vereadores da Câmara nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    portal = portal or Portal(base_do_link(orgao["link"]))
    hoje = hoje or date.today()
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    por_mes: dict[tuple[int, int], list[dict]] = {}
    com_eleitos: list[tuple[int, int]] = []
    for ano in range(hoje.year, hoje.year - ANOS, -1):
        for r in portal.todas(str(ano)):
            mes = mes_da_referencia(r.get("referencia"))
            if mes and mes[0] == ano:
                por_mes.setdefault(mes, []).append(r)
        com_eleitos = [m for m, rs in por_mes.items()
                       if pessoas(rs, do_orgao) or any(folha_de_vereadores(r) for r in rs)]
        if len(com_eleitos) >= meses:
            break
    so_totais = all(folha_agregada(r) for rs in por_mes.values() for r in rs)
    if not com_eleitos and so_totais:   # nada recente, ou só folhas de outros servidores (Batalha)
        ultimo = sorted(filter(None, (mes_da_referencia(r.get("referencia"))
                                      for r in (portal.pagina().get("items") or {}).get("data") or [])))
        ultimo = max([*ultimo, *por_mes]) if ultimo or por_mes else None
        if ultimo:
            raise SemConsulta(f"a Câmara não publica a folha dos vereadores nos últimos {ANOS} anos "
                              f"(o último mês na página é {ultimo[1]:02d}/{ultimo[0]})")
        raise SemConsulta("a página /servidores não tem nenhuma folha publicada")
    escolhidos = sorted(com_eleitos, reverse=True)[:meses]
    agora = hoje.isoformat()
    out: list[Linha] = []
    pdfs_lidos = pdfs_vazios = 0

    def linha(nome, m, cargo, ano, mes, bruto, liquido, situacao, fonte):
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="legislativo-al", mandato=m, nome=nome, cargo=cargo,
            competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao=situacao, fonte=fonte,
            coletado_em=agora))

    for ano, mes in escolhidos:
        regs = por_mes[(ano, mes)]
        for r, m, cargo, situacao in pessoas(regs, do_orgao):
            bruto, liq = _num(r.get("valor_bruto")), _num(r.get("valor_liquido"))
            if not bruto and liq:   # Campo Alegre 03/2026: bruto 0,00 e líquido 6.164,00 (o bruto não foi publicado)
                bruto = None
            linha(str(r.get("nome") or "").strip(), m, cargo, ano, mes, bruto, liq, situacao, portal.fonte())
        vistos_url, vistos_nome = set(), {_nome(x.nome) for x in out if x.competencia == f"{ano}-{mes:02d}"}
        for r in regs:
            if not folha_de_vereadores(r):
                continue
            for a in r.get("attachments") or []:
                url = a.get("url") or ""
                if url in vistos_url or not re.search(r"\.pdf$", url, re.I):
                    continue
                vistos_url.add(url)
                dados = portal.arquivo(url)
                if not dados.startswith(b"%PDF"):
                    pdfs_vazios += 1
                    continue
                texto = texto_pdf(dados)
                no_pdf = mes_do_pdf(texto)
                lidas = [x for x in linhas_do_pdf(texto) if mandato(x[1]) in do_orgao]
                if (no_pdf and no_pdf != (ano, mes)) or not lidas:
                    pdfs_vazios += 1
                    continue
                pdfs_lidos += 1
                for nome, cargo, bruto, liq in lidas:
                    if _nome(nome) not in vistos_nome:
                        vistos_nome.add(_nome(nome))
                        linha(nome, mandato(cargo), cargo, ano, mes, bruto, liq, "", url)
    if not out and pdfs_vazios and not pdfs_lidos:
        raise SemConsulta("a folha dos vereadores é um anexo que não se lê (PDF de imagem, de outro mês ou não-PDF)")
    fora = meses_de_outra_camara(out)
    out = [x for x in out if x.competencia not in fora]
    meses_ok = sorted({x.competencia for x in out}, reverse=True)
    resumo = {"consulta": "pdf" if pdfs_lidos and not any(x.fonte == portal.fonte() for x in out) else "servidores",
              "ultimo_mes": meses_ok[0] if meses_ok else "", "meses_publicados": len(meses_ok),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
