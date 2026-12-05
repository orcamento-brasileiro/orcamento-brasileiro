"""Robô da AGE Assessoria (<órgão>.ageassessoria.com.br): Câmaras e prefeituras do Rio Grande do Norte.

O portal é um app Next.js, um subdomínio por órgão, sem login nem captcha. O menu inteiro vem na página inicial (no
"payload" do React, como JSON): cada item tem `categoryId`, `slug`, `title` e `typeId`. A remuneração fica em
"Remuneração Nominal dos Servidores", uma subcategoria com uma tabela por ano ("... - 2026", "... - 2025"...),
lançadas à mão pelo órgão (os nomes das colunas mudam de um órgão para outro e até de um ano para outro).

Cada tabela traz na página o `tableId` e as colunas; as linhas vêm da "server action" `selectRows` do Next.js:
POST na própria página com o cabeçalho `Next-Action: <id>` e o corpo `[{"page": 1, "limit": 100, "tableId": ...}]`.
O id da ação está nos arquivos .js da página (muda a cada nova versão do portal); procura-se lá e, se não achar, usa-se
o último conhecido.

O problema: em dezembro de 2026, nenhuma tabela diz a que mês se refere. Cada tabela anual tem uma linha por pessoa,
com um valor só, e todas foram criadas de uma vez entre 27/05 e 01/06/2026 (a data está no próprio slug, que é a hora
em base 36). Sem mês, o valor não vira competência: o órgão fica "sem-consulta" com o motivo. Se o título da tabela
ou uma coluna passar a dizer o mês ("Janeiro/2026", "01/2026", coluna "Competência"), o robô coleta.

Só se leem nome, cargo, vínculo e valores; as outras colunas (lotação, admissão, carga horária) são descartadas.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:ageassessoria.com.br",)   # valores da coluna `empresa` do orgaos.csv
ACAO_CONHECIDA = "7fa3c7da189241c11b4847aefd9ce76d2d022f0a0c"   # selectRows em 05/12/2026
POR_PAGINA = 100

MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
_ITEM = re.compile(r'\{"id":"[^"]+","categoryId":"([^"]+)","icon":"[^"]*","href":(?:null|"[^"]*"),'
                   r'"slug":"([^"]+)","title":"([^"]+)","referenceId":(?:null|"[^"]*"),"typeId":"([A-Z_]+)"')
_TABELA = re.compile(r'"tableId":"([^"]+)","columns":(\[.*?\]),"messages"')
_ACAO = re.compile(r'createServerReference\)\("([0-9a-f]{40,})",[^)]*?"selectRows"\)')


def _rsc(html: str) -> str:
    """O payload do React vem como string JS dentro de <script>: tira os escapes das aspas."""
    return html.replace('\\"', '"')


class Age:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.4, tempo=45)
        self._acao: str | None = None

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"AGE {url}: {st}")
        return corpo.decode("utf-8", "replace")

    def acao(self, html: str, base: str) -> str:
        """O id da server action selectRows, procurado nos .js da página de uma tabela."""
        if self._acao is None:
            self._acao = ACAO_CONHECIDA
            for js in dict.fromkeys(re.findall(r'src="(/_next/static/chunks/[\w.-]+\.js)"', html)):
                try:
                    st, corpo = self.http.chamar(base + js, cabecalhos={"Accept": "*/*"})
                except ConnectionError:
                    continue
                if st < 400 and (m := _ACAO.search(corpo.decode("utf-8", "replace"))):
                    self._acao = m.group(1)
                    break
        return self._acao

    def linhas(self, url: str, acao: str, tabela: str, pagina: int) -> dict:
        corpo = [{"page": pagina, "limit": POR_PAGINA, "orderBy": None, "label": "$undefined",
                  "where": "$undefined", "tableId": tabela}]
        st, r = self.http.chamar(url, corpo, {"Next-Action": acao, "Accept": "text/x-component"})
        if st >= 400:
            raise ConnectionError(f"AGE {url}: selectRows {st}")
        for linha in r.decode("utf-8", "replace").splitlines():
            if linha.startswith("1:"):
                dados, falha = (json.loads(linha[2:]) + [None, None])[:2]
                if not isinstance(dados, dict):
                    raise ConnectionError(f"AGE {url}: selectRows falhou: {str(falha)[:120]}")
                return dados
        raise ConnectionError(f"AGE {url}: resposta da selectRows sem dados")


def itens_do_menu(html: str) -> list[dict]:
    """Os itens do menu do portal: categoria, slug, título e tipo (SUBCATEGORY, TABLE, EXTERNAL_LINK...)."""
    vistos, out = set(), []
    for cat, slug, titulo, tipo in _ITEM.findall(_rsc(html)):
        if slug not in vistos:
            vistos.add(slug)
            out.append({"categoria": cat, "slug": slug, "titulo": titulo, "tipo": tipo})
    return out


def secao_remuneracao(itens: list[dict]) -> dict | None:
    """A subcategoria (ou tabela) de remuneração dos servidores."""
    def nota(i):
        t = sem_acento(i["titulo"])
        if i["tipo"] not in ("SUBCATEGORY", "TABLE") or not re.search(r"REMUNERA|FOLHA DE PAGAMENTO", t):
            return 0
        return 2 if "NOMINAL" in t or "SERVIDOR" in t else 1
    melhores = sorted((i for i in itens if nota(i)), key=nota, reverse=True)
    return melhores[0] if melhores else None


def tabela_da_pagina(html: str) -> tuple[str, list[dict], str] | None:
    """(tableId, colunas, título) de uma página de tabela, ou None se a página não tiver tabela."""
    t = _rsc(html)
    m = _TABELA.search(t)
    if not m:
        return None
    resto = t[m.end():m.end() + 2000]
    tit = re.search(r'"title":"([^"]+)"', resto)
    return m.group(1), json.loads(m.group(2)), tit.group(1) if tit else ""


def mes_do_texto(s: str) -> tuple[int, int] | None:
    """'Janeiro/2026', 'JAN 2026', '01/2026', '2026-01' -> (2026, 1). Só o ano ('... - 2026') não basta."""
    t = sem_acento(s or "")
    m = re.search(r"\b(0?[1-9]|1[0-2])\s*[/\-.]\s*(20\d\d)\b", t)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"\b(20\d\d)\s*[/\-.]\s*(0[1-9]|1[0-2])\b", t)
    if m:
        return int(m.group(1)), int(m.group(2))
    for nome, n in MESES.items():
        if m := re.search(rf"\b{nome[:3]}(?:{nome[3:]})?\b\W*(?:DE\s+)?(20\d\d)\b", t):
            return int(m.group(1)), n
    return None


def _papel(titulo: str) -> str | None:
    """Que dado a coluna traz; None para as que são descartadas (lotação, admissão, carga horária...)."""
    t = re.sub(r"\s+", "", sem_acento(titulo))   # há títulos com espaço no meio: "Cargo/Fun ção"
    if t.startswith("NOME"):
        return "nome"
    if t.startswith("CARGO") and "HORA" not in t:
        return "cargo"
    if t.startswith(("VINCULO", "FORMADEINGRESSO", "REGIME", "SITUACAO")):
        return "vinculo"
    if t.startswith(("COMPETENCIA", "MES", "REFERENCIA", "PERIODO")):
        return "mes"
    if "LIQUID" in t:
        return "liquido"
    if re.search(r"BRUTO|PROVENTO|REMUNERA|SALARIO|SUBSIDIO|VENCIMENTO", t):
        return "bruto"
    return None


def _num(v) -> float | None:
    s = re.sub(r"[^\d,.\-]", "", str(v or ""))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def coletar(orgao: dict, meses: int, a: Age | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    a = a or Age()
    link = (orgao.get("link") or "").strip()
    host = urllib.parse.urlsplit(link).netloc
    if not host.endswith("ageassessoria.com.br"):
        raise SemConsulta(f"o link não é de um portal da AGE Assessoria: {link}")
    base = f"https://{host}"
    secao = secao_remuneracao(itens_do_menu(a.pagina(base + "/")))
    if not secao:
        raise SemConsulta(f"{host}: o menu do portal não tem a seção de remuneração dos servidores")
    raiz = f"{base}/c/{secao['categoria']}/{secao['slug']}"
    if secao["tipo"] == "TABLE":
        paginas = [raiz]
    else:
        filhos = re.findall(rf'href="/c/{re.escape(secao["categoria"])}/{re.escape(secao["slug"])}/([^"/?#]+)"',
                            a.pagina(raiz))
        paginas = [f"{raiz}/{f}" for f in dict.fromkeys(filhos)]
    if not paginas:
        raise SemConsulta(f"{host}: a seção \"{secao['titulo']}\" está vazia")

    tabelas = []   # (url, html, tableId, colunas, título)
    for url in paginas:
        html = a.pagina(url)
        if t := tabela_da_pagina(html):
            tabelas.append((url, html, *t))
    if not tabelas:
        raise SemConsulta(f"{host}: \"{secao['titulo']}\" não tem tabela (só arquivos ou links)")

    # O mês vem do título da tabela ou de uma coluna. Sem nenhum dos dois, o valor não tem competência.
    com_mes = [t for t in tabelas if mes_do_texto(t[4]) or any(_papel(c["title"]) == "mes" for c in t[3])]
    if not com_mes:
        anos = ", ".join(sorted({m.group(0) for t in tabelas for m in [re.search(r"20\d\d", t[4])] if m},
                                reverse=True))
        raise SemConsulta(f"{host}: só tabelas anuais ({anos or 'sem ano'}) com um valor por pessoa, sem dizer "
                          f"o mês a que o valor se refere")

    hoje = date.today().isoformat()
    por_mes: dict[tuple[int, int], list[Linha]] = {}
    publicados: set[tuple[int, int]] = set()
    cargos: set[str] = set()
    for url, html, tabela, colunas, titulo in com_mes:
        papeis = {c["slug"]: _papel(c["title"]) for c in colunas}
        if "cargo" not in papeis.values():
            continue   # sem cargo não dá para achar os eleitos
        acao = a.acao(html, base)
        mes_titulo = mes_do_texto(titulo)
        pagina, total = 1, 1
        while pagina <= total:
            d = a.linhas(url, acao, tabela, pagina)
            total = int(d.get("pages") or 1)
            pagina += 1
            for r in d.get("rows") or []:
                v = {p: str(r.get("slug_" + s) or "").strip() for s, p in papeis.items() if p}
                comp = mes_titulo or mes_do_texto(v.get("mes", ""))
                if not comp:
                    continue
                publicados.add(comp)
                cargo = re.sub(r"\s+", " ", v.get("cargo", ""))
                mand = mandato(cargo)
                if not mand:
                    continue
                cargos.add(cargo)
                por_mes.setdefault(comp, []).append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="ageassessoria", mandato=mand,
                    nome=re.sub(r"\s+", " ", v.get("nome", "")), cargo=cargo,
                    competencia=f"{comp[0]}-{comp[1]:02d}", bruto=_num(v.get("bruto")),
                    liquido=_num(v.get("liquido")), situacao=v.get("vinculo", ""), fonte=url, coletado_em=hoje))

    resumo = {"consulta": raiz, "ultimo_mes": "", "meses_publicados": 0, "cargos": "; ".join(sorted(cargos))}
    if not publicados:
        return [], resumo
    ultimo = max(publicados)
    janela = {_antes(*ultimo, n) for n in range(meses)}
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados & janela)
    out = [x for k in sorted(por_mes, reverse=True) if k in janela for x in por_mes[k]]
    return out, resumo
