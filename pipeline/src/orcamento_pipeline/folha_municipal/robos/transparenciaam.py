"""Robô do transparencia-am.com.br: Câmaras e prefeituras do Amazonas que publicam a folha em arquivos.

O portal é um WordPress da ANC (transparencia-am.com.br/a<órgão>g<grupo>/). A página do grupo 106 ("REMUNERAÇÃO") de
cada órgão lista os arquivos da folha, guardados em www.ancweb.com.br/<CIDADE>/<CM|PM>/FOLHA_REMUNERACAO/<ano>/:
`FOLPAG-MM-AAAA.(PDF|DOC|RTF|TXT|XLS)`, um por mês. O mês 13 é o 13º e há arquivos à parte de rescisão,
adiantamento e "FINAL"; só lemos a folha mensal (MM de 01 a 12) e só o TXT (o PDF de alguns órgãos é imagem).

Não há consulta: cada órgão exporta o relatório do seu sistema de folha, e o TXT sai em formatos diferentes:

- A (Fiorilli "Folha de Pagamento" analítica, a maioria): blocos com "Nome do Trabalhador", "Cargo" (com código,
  "0053 - VEREADOR(A)"), "Proventos" e "Líquido".
- B (Fiorilli "Resumo da Folha", Câmara de Benjamin Constant): colunas despejadas em blocos — k nomes (com
  matrícula), k cargos (cargo e vínculo), k CPFs, k proventos, k descontos e k líquidos.
- C ("Folha de Pagamento Analítica", Câmara de Fonte Boa): "11 - NOME   Cargo: X" e a linha de totais
  "... Qtde. Dep.: 0   vencimentos   descontos" com o líquido na linha seguinte.
- D ("FOLHA DE PAGAMENTO : BASE [mm/aaaa]", Câmara de São Sebastião do Uatumã): "0297   NOME   CTPS...",
  ": Vereador", "TOTAL VENCIMENTOS" e "LÍQUIDO DO RECIBO"; o departamento ("0001.01-PRESIDENTE") diz quem preside.
- E (Fortes Pessoal "Folha Sintética", Tonantins): só a lotação, sem cargo por linha, e as colunas de valores
  embaralhadas no texto. Não lemos.

Os arquivos trazem CPF, PIS, data de admissão e, em alguns, banco e conta. O robô só tira do texto nome, cargo,
competência, bruto e líquido; nada mais sai daqui.

O host www.ancweb.com.br recusa o TLS quando o nome vem em maiúsculas (os links da página vêm assim): baixamos com
o host em minúsculas.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:transparencia-am.com.br", "outra:ancweb.com.br")
PORTAL = "https://transparencia-am.com.br"
GRUPO_REMUNERACAO = "106"
# O PNTP às vezes dá o link de um arquivo do ancweb.com.br em vez da página do portal. A pasta não diz qual é a
# página (e a busca do WordPress não olha os links): a tabela liga as que conhecemos.
PAGINA_DA_PASTA = {"PAUINI/CM": "a2044"}
EXTRAS = 4   # arquivos a mais que lemos além de `meses`, para cobrir meses ilegíveis ou repetidos

_NUM = r"\d{1,3}(?:\.\d{3})*,\d{2}"
_MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO"]


def pagina_remuneracao(link: str) -> str:
    """https://transparencia-am.com.br/a2001g106/ a partir do link do PNTP (que às vezes aponta outro grupo)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if u.netloc.lower().endswith("ancweb.com.br"):
        pasta = "/".join(u.path.strip("/").upper().split("/")[:2])
        if pasta not in PAGINA_DA_PASTA:
            raise SemConsulta(f"link de arquivo do ancweb.com.br sem página conhecida no portal: {link}")
        return f"{PORTAL}/{PAGINA_DA_PASTA[pasta]}g{GRUPO_REMUNERACAO}/"
    m = re.match(r"/(a\d+)g\d+", u.path)
    if not u.netloc.lower().endswith("transparencia-am.com.br") or not m:
        raise SemConsulta(f"link fora do transparencia-am.com.br: {link}")
    return f"{PORTAL}/{m.group(1)}g{GRUPO_REMUNERACAO}/"


def arquivos_mensais(pagina: str) -> dict[str, str]:
    """{'AAAA-MM': url do TXT da folha mensal}, com o host em minúsculas."""
    out = {}
    for url, mes, ano in re.findall(r'href="(https?://[^"]*/FOLPAG-(\d{2})-(\d{4})\.TXT)"', pagina, re.I):
        if 1 <= int(mes) <= 12:
            out[f"{ano}-{mes}"] = re.sub(r"^https?://[^/]+", lambda m: m.group(0).lower(), url)
    return out


def _num(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return round(float(s.replace(".", "").replace(",", ".")), 2)
    except ValueError:
        return None


def competencia(texto: str) -> str | None:
    """O mês da folha escrito no próprio arquivo."""
    for pad in (r"M[êe]s/Ano:?\s*(\d{2})/(\d{4})", r"BASE\s*\[\s*(\d{2})/(\d{4})"):
        m = re.search(pad, texto)
        if m and 1 <= int(m.group(1)) <= 12:
            return f"{m.group(2)}-{m.group(1)}"
    m = re.search(r"([A-Za-zçÇ]+)/(\d{4})\s*-\s*Seq", texto)
    if m and sem_acento(m.group(1)) in _MESES:
        return f"{m.group(2)}-{_MESES.index(sem_acento(m.group(1))) + 1:02d}"
    return None


def formato(texto: str) -> str | None:
    if "Nome do Trabalhador" in texto:
        return "A"
    if "RESUMO DA FOLHA DE PAGAMENTO" in texto and re.search(r"Matr[íi]cula\s+Nome", texto):
        return "B"
    if "Folha de Pagamento Analítica" in texto:
        return "C"
    if re.search(r"FOLHA DE PAGAMENTO\s*:\s*BASE\s*\[", texto):
        return "D"
    if "Fortes Pessoal" in texto or "Folha Sintética" in texto:
        return "E"
    return None


# --- formato A -------------------------------------------------------------------------------------------------

_ROTULOS = {"MATRICULA", "NOME DO TRABALHADOR", "ADMISSAO", "CARGO", "QTD. DEP", "CPF:", "PIS:", "ADMISSAO CARGO",
            "FOLHA MENSAL", "FOLHA DE PAGAMENTO"}
_NOME = re.compile(r"^[A-ZÀ-ÜÇ][A-ZÀ-ÜÇ'´`.\- ]*[A-ZÀ-ÜÇ]$")
_CARGO = re.compile(r"(?:^|\s)\d{3,4}\s*-\s*([A-Za-zÀ-ü].*)$")


def _pedacos(texto: str) -> list[str]:
    return [p.strip() for p in re.split(r"\t|\r?\n|\s{2,}", texto) if p.strip()]


def _registro_a(trecho: str) -> dict | None:
    nome = cargo = None
    for p in _pedacos(trecho):
        if nome is None:
            q = re.sub(r"^Nome do Trabalhador\s*", "", p).strip()
            if " " in q and _NOME.match(q) and sem_acento(q) not in _ROTULOS:
                nome = q
                continue
        if cargo is None and (m := _CARGO.search(p)):
            cargo = m.group(1).strip()
        if nome and cargo:
            break
    bruto = liquido = None
    # Duas formas: rótulos numa linha e valores na seguinte ("Proventos Descontos Líquido" / "7.000,00 ... "), ou
    # cada rótulo seguido do valor ("Proventos 7.000,00" ou "Proventos\n7.000,00"). Vale a que vem primeiro: os
    # totais da unidade ("Total Subdivisão: 11  Proventos 94.433,33 ...") vêm no fim do trecho do último registro
    # (no layout de um valor por linha, intercalados com os do registro, que vêm antes).
    tabela = re.search(r"Proventos[ \t]+Descontos[ \t]+L[íi]quido[ \t]*\r?\n([^\n]*)", trecho)
    solto = re.search(rf"Proventos\s+({_NUM})", trecho)
    if tabela and (not solto or tabela.start() < solto.start()):
        nums = re.findall(_NUM, tabela.group(1))
        if len(nums) >= 3:
            bruto, liquido = nums[-3], nums[-1]
    elif solto:
        bruto = solto.group(1)
        if m := re.search(rf"L[íi]quido\s+({_NUM})", trecho[solto.end():]):
            liquido = m.group(1)
    if not cargo or bruto is None:
        return None
    r = {"nome": nome or "(sem nome no arquivo)", "cargo": cargo, "bruto": _num(bruto), "liquido": _num(liquido)}
    # A prefeitura de Uatumã põe no mesmo arquivo um segundo registro do prefeito só com "P 004 DIARIAS DE VIAGEM":
    # fica, mas marcado, para não parecer um segundo salário.
    proventos = re.findall(r"(?:^|\s)P\s+\d{3}\s+([A-Za-zÀ-ü][^\t\r\n]*?)(?:\t|\s{2,}|\s+\d)", trecho)
    if proventos and all("DIARIA" in sem_acento(p) for p in proventos):
        r["tipo"] = "diárias de viagem"
    return r


def ler_a(texto: str) -> list[dict]:
    partes = re.split(r"(?=Nome do Trabalhador)", texto)
    return [r for p in partes[1:] if (r := _registro_a(p))]


# --- formato B -------------------------------------------------------------------------------------------------

_NOME_B = re.compile(r"^\d+\s*-\s*\d\s+([A-ZÀ-ÜÇ].*)$")
_DINHEIRO = re.compile(rf"^{_NUM}$")
_SO_DIGITOS = re.compile(r"^[\d.\-*/ ]+$")


def ler_b(texto: str) -> list[dict]:
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    out, i, n = [], 0, len(linhas)
    while i < n:
        if not _NOME_B.match(linhas[i]):
            i += 1
            continue
        nomes, junto = [], []
        while i < n and (m := _NOME_B.match(linhas[i])):
            # Às vezes o cargo vem colado no nome: "MARA ... BAPTISTAChefe do Arquivo Legislativo CC-7  CARGO ..."
            g = re.match(r"^(.*?[A-ZÀ-ÜÇ])([A-ZÀ-ÜÇ][a-zà-üç].*)$", m.group(1).strip())
            nomes.append((g.group(1) if g else m.group(1)).strip())
            junto.append(re.split(r"\s{2,}", g.group(2))[0].strip() if g else None)
            i += 1
        k = len(nomes)
        cargos = []
        while i < n and len(cargos) < junto.count(None) and not _NOME_B.match(linhas[i]):
            if not _SO_DIGITOS.match(linhas[i]) and not _DINHEIRO.match(linhas[i]):
                cargos.append(re.split(r"\s{2,}", linhas[i])[0].strip())
            elif _DINHEIRO.match(linhas[i]):
                break
            i += 1
        valores = []
        while i < n and len(valores) < 3 * k and not _NOME_B.match(linhas[i]):
            if _DINHEIRO.match(linhas[i]):
                valores.append(linhas[i])
            elif not _SO_DIGITOS.match(linhas[i]):
                break
            i += 1
        if len(cargos) != junto.count(None) or len(valores) != 3 * k:
            continue   # bloco quebrado: não adivinhamos quem ganha o quê
        soltos = iter(cargos)
        cargos = [c if c is not None else next(soltos) for c in junto]
        v = [_num(x) for x in valores]
        if any(abs(v[j] - v[k + j] - v[2 * k + j]) > 0.02 for j in range(k)):
            continue   # as colunas não fecham (provento - desconto = líquido): bloco desalinhado

        for j in range(k):
            out.append({"nome": nomes[j], "cargo": cargos[j], "bruto": _num(valores[j]),
                        "liquido": _num(valores[2 * k + j])})
    return out


# --- formato C -------------------------------------------------------------------------------------------------

_INICIO_C = re.compile(r"^\s*\d+\s+-\s+(.+?)\s+Cargo:\s*(.+?)\s*$", re.M)


def ler_c(texto: str) -> list[dict]:
    achados = list(_INICIO_C.finditer(texto))
    out = []
    for a, b in zip(achados, achados[1:] + [None]):
        trecho = texto[a.end(): b.start() if b else len(texto)]
        m = re.search(rf"Qtde\.\s*Dep\.:\s*\d+\s+({_NUM})\s+({_NUM})\s+({_NUM})", trecho)
        if not m:
            continue
        out.append({"nome": a.group(1).strip(), "cargo": a.group(2).strip(), "bruto": _num(m.group(1)),
                    "liquido": _num(m.group(3))})
    return out


# --- formato D -------------------------------------------------------------------------------------------------

_INICIO_D = re.compile(r"^\s*\d{3,6}\s+(\S.*?)\s{2,}CTPS", re.M)


def ler_d(texto: str) -> list[dict]:
    achados = list(_INICIO_D.finditer(texto))
    out = []
    for a, b in zip(achados, achados[1:] + [None]):
        trecho = texto[a.end(): b.start() if b else len(texto)]
        cargo = re.search(r"^:\s*([A-Za-zÀ-ü][^\r\n]*?)\s*$", trecho, re.M)
        venc = re.search(rf"TOTAL VENCIMENTOS\s+({_NUM})", trecho)
        liq = re.search(rf"L[ÍI]QUIDO DO RECIBO\s+({_NUM})", trecho)
        if not cargo or not venc:
            continue
        deptos = re.findall(r"DEPTO\s*:\s*[\d.]+\s*-\s*([^\r\n]+)", texto[: a.start()])
        c = cargo.group(1).strip()
        if deptos and "PRESIDENTE" in sem_acento(deptos[-1]) and "PRESIDENTE" not in sem_acento(c):
            c = f"{c} (depto. {deptos[-1].strip()})"
        out.append({"nome": a.group(1).strip(), "cargo": c, "bruto": _num(venc.group(1)),
                    "liquido": _num(liq.group(1)) if liq else None})
    return out


LEITORES = {"A": ler_a, "B": ler_b, "C": ler_c, "D": ler_d}
SITUACAO = {"A": "folha mensal", "B": "resumo da folha (mensal, férias e rescisões)", "C": "folha mensal",
            "D": "folha mensal"}


def mandato_do_cargo(cargo: str, camara: bool) -> str | None:
    """Na Câmara, "Vereador (depto. PRESIDENTE)" já cai em vereador; "PRESIDENTE" sozinho também é vereador."""
    m = mandato(cargo)
    if m or not camara:
        return m
    if re.match(r"\s*(VICE[\s\-_.]*)?PRESIDENTE\b|\s*AGENTE\s+POLITICO\b", sem_acento(cargo)):
        return "vereador"
    return None


def _texto(dados: bytes) -> str:
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = pagina_remuneracao(orgao["link"])
    h = http or Http(pausa=0.5, tentativas=3, tempo=60)
    st, corpo = h.chamar(url, cabecalhos={"Accept": "text/html"})
    if st == 404:
        raise SemConsulta(f"o portal não tem a página de remuneração do órgão ({url})")
    if st != 200:
        raise ConnectionError(f"{url}: {st}")
    arquivos = arquivos_mensais(_texto(corpo))
    if not arquivos:
        raise SemConsulta("a página de remuneração não tem os arquivos TXT da folha mensal")
    camara = orgao.get("orgao") == "camara"
    lidos: dict[str, tuple[str, list[dict]]] = {}   # competência -> (formato, registros)
    formatos: set[str] = set()
    for mes_arq in sorted(arquivos, reverse=True)[: meses + EXTRAS]:
        if len(lidos) >= meses:
            break
        st, dados = h.chamar(arquivos[mes_arq], cabecalhos={"Accept": "text/plain,*/*"})
        if st == 404:
            continue
        if st != 200:
            raise ConnectionError(f"{arquivos[mes_arq]}: {st}")
        texto = _texto(dados)
        fmt = formato(texto)
        formatos.add(fmt or "?")
        if fmt not in LEITORES:
            continue
        # O mês escrito no arquivo manda (Benjamin Constant pôs a folha de 09/2026 no arquivo de 08/2026).
        comp = competencia(texto) or mes_arq
        if comp in lidos:
            continue
        lidos[comp] = (fmt, LEITORES[fmt](texto))
        del texto, dados
    if not lidos:
        if formatos <= {"E"}:
            raise SemConsulta("a folha está no relatório 'Folha Sintética' do Fortes Pessoal: sem cargo por linha "
                              "e com as colunas de valores embaralhadas no texto")
        raise SemConsulta(f"os arquivos TXT da folha estão num formato que o robô não lê ({sorted(formatos)})")
    ultimos = sorted(lidos, reverse=True)[:meses]
    hoje = date.today().isoformat()
    out, vistos = [], set()
    for comp in ultimos:
        fmt, registros = lidos[comp]
        for r in registros:
            m = mandato_do_cargo(r["cargo"], camara)
            if not m:
                continue
            chave = (r["nome"], r["cargo"], comp, r["bruto"], r["liquido"])
            if chave in vistos:
                continue
            vistos.add(chave)
            out.append(Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                             municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="transparenciaam",
                             mandato=m, nome=r["nome"], cargo=r["cargo"], competencia=comp, bruto=r["bruto"],
                             liquido=r["liquido"], situacao=r.get("tipo") or SITUACAO[fmt], fonte=url,
                             coletado_em=hoje))
    resumo = {"consulta": url, "meses_publicados": len(ultimos), "ultimo_mes": ultimos[0],
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
