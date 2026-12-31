"""Robô da cidadesmg (`<pm|cm><cidade>.cidadesmg.com.br/portaltransparencia`): 191 prefeituras e Câmaras de Minas.

O portal é JSF/PrimeFaces, sem captcha e sem login. A página de Recursos Humanos
(`/portaltransparencia/publica/recursosHumanos/recursosHumanos.xhtml`) tem a aba "Agentes Políticos"
(tabela `tblListaAgentesPoliticos`): Matrícula, Ano, Mês, Servidor, Cargo/Função, Valor Bruto, Desconto, Líquido.
Não mostra CPF. A aba "Folha de Pagamento" (`tblListaFolhaPagamento`) tem as mesmas colunas e serve de reserva.

Como a página faz:
1. GET da página: cookie de sessão, ViewState e o formulário `form1`.
2. POST ajax (Faces-Request: partial/ajax) do botão "Pesquisar" da aba, com `ano<Aba>_input` = ano e
   `mes<Aba>_input` = 0 (todos os meses). A resposta traz a tabela com `rowCount`.
3. POST ajax de paginação da tabela (`<tabela>_pagination`, `_first`, `_rows`) até ler todas as linhas.

Cloudflare: em 04/12/2026 os portais respondiam 403 ("Sorry, you have been blocked") ao cliente HTTP do Python e
aceitavam o curl com o mesmo user-agent do robô. Por decisão do usuário, este robô chama o curl (HttpCurl). Se o
portal ainda assim responder 403 da Cloudflare, o órgão fica `sem-consulta` com o motivo.
"""

from __future__ import annotations

import html
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, ver_colunas

EMPRESAS = ("outra:cidadesmg.com.br",)
CAMINHO_RH = "/portaltransparencia/publica/recursosHumanos/recursosHumanos.xhtml"
ABAS = ("AgentesPoliticos", "FolhaPagamento")   # a de agentes primeiro; a folha só se a outra não tiver eleitos
MAX_LINHAS_FOLHA = 6000   # na aba da folha (todos os servidores) não lemos anos enormes
BLOQUEIO = "bloqueio da Cloudflare (403) a visitas automáticas"


class HttpCurl(Http):
    """O comum.Http, mas pelo curl, com cookie de sessão e corpo de formulário (JSF não fala JSON).

    A Cloudflare da cidadesmg recusa a conexão do Python (403) e aceita a do curl com o mesmo user-agent do robô
    (comum.UA, que diz quem somos). O usuário decidiu usar o curl para este portal (04/12/2026).
    Mesma pausa entre chamadas e mesmas novas tentativas do comum.Http.
    """

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.pasta = tempfile.TemporaryDirectory(prefix="cidadesmg-")
        self.biscoitos = os.path.join(self.pasta.name, "cookies.txt")

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"Accept": "*/*"} | (cabecalhos or {})
        saida = os.path.join(self.pasta.name, "corpo")
        cmd = ["curl", "-sS", "-A", UA, "-b", self.biscoitos, "-c", self.biscoitos, "-o", saida,
               "-w", "%{http_code}", "--max-time", str(self.tempo)]
        for k, v in h.items():
            cmd += ["-H", f"{k}: {v}"]
        if corpo is not None:
            cmd += ["-H", "Content-Type: application/x-www-form-urlencoded; charset=UTF-8",
                    "--data-binary", "@-"]
        dados = urllib.parse.urlencode(corpo).encode() if corpo is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            r = subprocess.run(cmd + [url], input=dados, capture_output=True, timeout=self.tempo + 15)
            st = int(r.stdout.decode().strip() or 0) if r.returncode == 0 else 0
            if st:
                with open(saida, "rb") as f:
                    conteudo = f.read()
                if st < 500 or i == self.tentativas - 1:
                    return st, conteudo
                erro = st
            else:
                erro = r.stderr.decode(errors="replace").strip() or f"curl saiu com {r.returncode}"
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}


def _texto(s: str) -> str:
    s = re.sub(r"<script.*?</script>|<button.*?</button>", " ", s, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(v: str) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def endereco(link: str) -> str:
    """A página de RH no mesmo endereço do link do PNTP (que às vezes aponta para outra página do portal)."""
    link = (link or "").strip()
    if "://" not in link:
        link = "https://" + link
    host = urllib.parse.urlsplit(link).netloc
    if not host.endswith("cidadesmg.com.br"):
        raise SemConsulta(f"link fora da cidadesmg: {link}")
    return f"https://{host}{CAMINHO_RH}"


def atualizacoes(resposta: str) -> dict[str, str]:
    """{id: conteúdo} dos <update> de uma resposta parcial do JSF; erro do servidor vira ConnectionError."""
    if "<partial-response" not in resposta:
        raise ConnectionError(f"resposta não é ajax do JSF: {resposta[:120]!r}")
    erro = re.search(r"<error-message><!\[CDATA\[(.*?)\]\]>", resposta, re.S)
    if erro or "<redirect" in resposta:
        raise ConnectionError(f"JSF recusou: {erro.group(1) if erro else 'redirect'}"[:200])
    out = {}
    for m in re.finditer(r'<update id="([^"]+)">(.*?)</update>', resposta, re.S):
        out[m.group(1)] = re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(2))
    return out


def linhas_da_tabela(trecho: str, colunas: list[str]) -> list[dict]:
    out = []
    for tr in re.finditer(r'<tr[^>]*data-ri="\d+"[^>]*>(.*?)</tr>', trecho, re.S):
        celulas = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr.group(1), re.S)]
        out.append(dict(zip(colunas, celulas)))
    return out


class Pagina:
    """Uma visita à página de RH: sessão, ViewState e os nomes do formulário."""

    def __init__(self, http: Http, url: str):
        self.http, self.url = http, url
        st, corpo = http.chamar(url, cabecalhos={"Accept": "text/html"})
        texto = corpo.decode("utf-8", "replace")
        if st == 403 and "cloudflare" in texto.lower():
            raise SemConsulta(BLOQUEIO)
        if st in (404, 410):
            raise SemConsulta(f"página de recursos humanos não existe ({st})")
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        i = texto.find('id="form1"')
        if i < 0:
            raise SemConsulta("página de recursos humanos sem o formulário de consulta")
        fim = texto.find("</form>", i)
        self.form = texto[i:fim if fim > 0 else None]
        acao = re.search(r'action="([^"]+)"', texto[max(0, i - 20):i + 600])
        partes = urllib.parse.urlsplit(url)
        self.acao = f"{partes.scheme}://{partes.netloc}" + html.unescape(acao.group(1)) if acao else url
        vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto) or \
            re.search(r'javax\.faces\.ViewState:\d+" value="([^"]+)"', texto)
        if not vs:
            raise SemConsulta("página sem ViewState (não é o portal JSF esperado)")
        self.viewstate = vs.group(1)
        self.pagina = texto

    def tem(self, aba: str) -> bool:
        return f'id="tblLista{aba}"' in self.form

    def colunas(self, aba: str) -> list[str]:
        i = self.form.find(f'id="tblLista{aba}"')
        cab = self.form[i:self.form.find("</thead>", i)]
        return [html.unescape(c) for c in re.findall(r'role="columnheader" aria-label="([^"]*)"', cab)]

    def por_pagina(self, aba: str) -> int:
        """O maior tamanho de página que a tabela oferece (o JSF recusa outro: "Unsupported rows per page")."""
        i = self.form.find(f'name="tblLista{aba}_rppDD"')
        opcoes = re.findall(r'<option value="(\d+)"', self.form[i:self.form.find("</select>", i)]) if i >= 0 else []
        return max(map(int, opcoes)) if opcoes else 10

    def botao(self, aba: str) -> str:
        for m in re.finditer(r'<button id="([^"]+)"[^>]*onclick="([^"]*)"', self.form):
            oc = html.unescape(m.group(2))
            if f"tblLista{aba}" in oc and f"ano{aba}" in oc:
                return m.group(1)
        raise SemConsulta(f"aba {aba} sem o botão de pesquisa")

    def ajax(self, campos: dict) -> dict[str, str]:
        st, corpo = self.http.chamar(self.acao, campos | {"form1": "form1", "javax.faces.ViewState": self.viewstate},
                                     AJAX)
        texto = corpo.decode("utf-8", "replace")
        if st == 403 and "cloudflare" in texto.lower():
            raise SemConsulta(BLOQUEIO)
        if st >= 400:
            raise ConnectionError(f"{self.acao}: {st}")
        ups = atualizacoes(texto)
        for k, v in ups.items():
            if "javax.faces.ViewState" in k and v.strip():
                self.viewstate = v.strip()
        return ups

    def anos(self, aba: str) -> dict[int, str]:
        """{ano: código} da lista de anos da aba. O campo do ano é um autocompletar: o servidor guarda a lista que
        mostrou e só aceita o ano escolhido nela (pelo código), não o ano digitado."""
        a = f"ano{aba}"
        ups = self.ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": a,
                         "javax.faces.partial.execute": a, "javax.faces.partial.render": a,
                         f"{a}_query": "", f"{a}_input": ""})
        itens = re.findall(r'data-item-value="([^"]*)" data-item-label="(\d{4})"', ups.get(a, ""))
        return {int(ano): valor for valor, ano in itens}

    def ano(self, aba: str, ano: int, codigo: str, limite: int | None = None) -> list[dict]:
        """Todas as linhas da aba num ano (todos os meses): escolhe o ano na lista, pesquisa e lê página a página."""
        tabela, b, a = f"tblLista{aba}", self.botao(aba), f"ano{aba}"
        self.anos(aba)  # a escolha só vale sobre a lista que o servidor acabou de mostrar
        self.ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": a, "javax.faces.partial.execute": a,
                   "javax.faces.partial.render": a, "javax.faces.behavior.event": "itemSelect",
                   "javax.faces.partial.event": "itemSelect", f"{a}_itemSelect": codigo,
                   f"{a}_input": str(ano), f"{a}_hinput": codigo})
        ups = self.ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": b,
                         "javax.faces.partial.execute": "@all",
                         "javax.faces.partial.render": f"{a} {tabela}", b: b,
                         f"{a}_input": str(ano), f"{a}_hinput": codigo, f"mes{aba}_input": "0"})
        trecho = ups.get(tabela, "")
        m = re.search(r"rowCount:(\d+)", trecho)
        total = int(m.group(1)) if m else 0
        if limite is not None and total > limite:
            return []
        colunas, n = self.colunas(aba), self.por_pagina(aba)
        out: list[dict] = []
        while len(out) < total:
            ups = self.ajax({"javax.faces.partial.ajax": "true", "javax.faces.source": tabela,
                             "javax.faces.partial.execute": tabela, "javax.faces.partial.render": tabela,
                             tabela: tabela, f"{tabela}_pagination": "true", f"{tabela}_first": str(len(out)),
                             f"{tabela}_rows": str(n), f"{tabela}_skipChildren": "true",
                             f"{tabela}_encodeFeature": "true"})
            novas = linhas_da_tabela(ups.get(tabela, ""), colunas)
            if not novas:
                break
            out += novas
        return out


def _campo(r: dict, *rotulos: str) -> str:
    for k, v in r.items():
        if any(re.fullmatch(rx, k, re.I) for rx in rotulos):
            return v
    return ""


def _mes_da_linha(r: dict) -> tuple[int, int] | None:
    a, m = _campo(r, r"ano"), _campo(r, r"m[eê]s")
    return (int(a), int(m)) if a.isdigit() and m.isdigit() and 1 <= int(m) <= 12 else None


def ler_aba(p: Pagina, aba: str, meses: int, hoje: date) -> dict[tuple[int, int], list[dict]]:
    """{(ano, mês): linhas} dos últimos `meses` meses publicados na aba (do ano mais novo da lista para trás)."""
    por_mes: dict[tuple[int, int], list[dict]] = {}
    limite = MAX_LINHAS_FOLHA if aba == "FolhaPagamento" else None
    vistas = set()
    for ano, codigo in sorted(p.anos(aba).items(), reverse=True):
        if ano > hoje.year:
            continue
        for r in p.ano(aba, ano, codigo, limite):
            mes, chave = _mes_da_linha(r), tuple(r.values())
            if mes and mes[0] == ano and chave not in vistas:  # só o ano pedido, sem linha repetida
                vistas.add(chave)
                por_mes.setdefault(mes, []).append(r)
        if len(por_mes) >= meses:
            break
    return {k: por_mes[k] for k in sorted(por_mes, reverse=True)[:meses]}


def coletar(orgao: dict, meses: int, http: Http | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    hoje = hoje or date.today()
    url = endereco(orgao.get("link", ""))
    p = Pagina(http or HttpCurl(), url)
    abas = [a for a in ABAS if p.tem(a)]
    if not abas:
        raise SemConsulta("página de recursos humanos sem a tabela de agentes políticos nem a da folha")
    if not any(p.anos(a) for a in abas):
        raise SemConsulta("o portal não tem nenhum ano de folha publicado (lista de anos vazia)")
    por_mes, usada, publicados = {}, abas[0], 0
    for aba in abas:
        lido = ler_aba(p, aba, meses, hoje)
        if aba == abas[0]:
            publicados = len(lido)
        if any(mandato(_campo(r, r"cargo.*")) for rs in lido.values() for r in rs):
            por_mes, usada, publicados = lido, aba, len(lido)
            break
    ultimo = max(por_mes) if por_mes else None
    cargos = sorted({_campo(r, r"cargo.*") for rs in por_mes.values() for r in rs if mandato(_campo(r, r"cargo.*"))})
    resumo = {"consulta": {"AgentesPoliticos": "agentes-politicos", "FolhaPagamento": "folha"}[usada],
              "meses_publicados": publicados, "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}" if ultimo else "",
              "cargos": "; ".join(cargos)}
    out = []
    hoje_txt = hoje.isoformat()
    for (ano, mes), rs in sorted(por_mes.items()):
        for r in rs:
            ver_colunas(list(r), completo=True)   # as colunas da tabela
            cargo = _campo(r, r"cargo.*")
            m = mandato(cargo)
            if not m:
                continue
            deslig = _campo(r, r"data deslig.*")
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="cidadesmg", mandato=m,
                nome=_campo(r, r"servidor", r"nome"), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(_campo(r, r"valor bruto", r"bruto")), liquido=_num(_campo(r, r"valor l[ií]quido", r"l[ií]quido")),
                situacao=f"desligado em {deslig}" if deslig else "", fonte=url, coletado_em=hoje_txt))
    return out, resumo
