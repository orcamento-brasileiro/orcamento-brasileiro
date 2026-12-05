"""Robô do w3dTransparencia (w3d.app.br): Câmaras e prefeituras de Pernambuco.

O site do órgão (WordPress, w3d.app.br/<órgão>/recursos-humanos/servidores-e-remuneracoes/) só embute num iframe a
consulta de verdade, uma grade do ScriptCase em w3d.app.br/transparencia/<órgão>/Consulta_Folha_Servidor_Remuneracao/.
Sem captcha nem login (o "ADM" do cabeçalho é a área de quem publica, que não usamos):

1. `GET .../Consulta_Folha_Servidor_Remuneracao/` abre a sessão (cookie PHPSESSID) e traz o `script_case_init`,
   que vai em todos os pedidos seguintes.
2. `POST index.php` com `nmgp_opcao=ajax_add_grid_search&parm=<campo>` acrescenta um filtro à grade e devolve o
   seletor dele, com todas as opções: os cargos (`cargo`) e os anos (`anofolha`) que a folha tem.
3. `POST index.php` com `nmgp_opcao=ajax_navigate&opc=grid_search&parm=<campo>_DYN_eq_DYN_<valor>##@@<valor>`
   aplica o filtro (cada campo guarda o seu na sessão; filtrar o mesmo campo de novo troca o valor). A resposta é
   JSON com o HTML da grade: um registro por servidor, mês e tipo de folha, com ano, mês, nome, vínculo, cargo e os
   totais de vantagens (bruto), descontos e líquido, mais os lançamentos (com o tipo de folha: NORMAL, EXTRA...).
   O CPF vem mascarado e a data de admissão também está lá: nenhum dos dois é lido.
4. `opc=muda_qt_linhas&parm=50` aumenta a página (a tela oferece 10, 20 e 50; com 500 o servidor às vezes cai); `opc=rec&parm=<n>` vai para o registro n.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:w3d.app.br",)
RAIZ = "https://w3d.app.br"
APP = "Consulta_Folha_Servidor_Remuneracao"
POR_PAGINA = 50   # o maior que a tela oferece; com 500, a Câmara de Águas Belas responde 500 (sem corpo)
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão (os filtros da grade ficam na sessão)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h |= {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def consulta(link: str) -> str:
    """O endereço da grade de remuneração do órgão, a partir do link do PNTP (a página do site ou a própria grade)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if u.netloc.lower() not in ("w3d.app.br", "www.w3d.app.br"):
        raise SemConsulta(f"link fora do w3d.app.br: {link}")
    partes = [p for p in u.path.split("/") if p]
    if partes and partes[0] == "transparencia":
        partes = partes[1:]
    if not partes or not re.fullmatch(r"[\w-]+", partes[0]):
        raise SemConsulta(f"link sem a pasta do órgão: {link}")
    return f"{RAIZ}/transparencia/{partes[0]}/{APP}/"


def _num(s: str | None) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _opcoes(resposta: str) -> list[str]:
    """Os valores do seletor que o `ajax_add_grid_search` devolve (sem o "Todos")."""
    try:
        v = " ".join(json.loads(resposta).get("grid_add") or [])
    except ValueError:
        return []
    out = []
    for o in re.findall(r'<option value="([^"]*)"', v, re.I):
        valor = html.unescape(o).split("##@@")[0]
        if valor and valor not in out:
            out.append(valor)
    return out


def _campo(corpo: str, campo: str, n: str) -> str:
    """O valor de um campo do registro n da grade: `<span id="id_sc_field_<campo>_<n>">[rótulo[<br>]]valor</span>`
    (a Câmara de Lagoa do Ouro põe `<br>` depois do rótulo; a de Águas Belas, não)."""
    m = re.search(r'id="id_sc_field_' + campo + "_" + n + r'">(?:<span[^>]*>[^<]*</span>\s*(?:<br>)?)?(.*?)</span>', corpo, re.S)
    return _txt(m.group(1)) if m else ""


def ler_grade(corpo: str) -> list[dict]:
    """Os registros da grade: ano, mês, nome, cargo, vínculo, bruto, líquido e os tipos de folha dos lançamentos.
    Nada de CPF nem data de admissão (estão na grade, não são lidos)."""
    ns = re.findall(r'id="id_sc_field_mesdescricao_(\d+)"', corpo)
    inicios = [corpo.find(f'id="id_sc_field_mesdescricao_{n}"') for n in ns] + [len(corpo)]
    out = []
    for i, n in enumerate(ns):
        # O ano do registro: o `anofolha` da grade principal (os lançamentos têm um `anofolha` com outra numeração).
        ano = re.findall(r'css_anofolha_grid_line\s+sc-col[^>]*>\s*<span id="id_sc_field_anofolha_' + n
                         + r'">(?:<span[^>]*>[^<]*</span>\s*(?:<br>)?)?\s*(\d{4})', corpo)
        bloco = corpo[inicios[i]:inicios[i + 1]]   # o registro e os lançamentos dele
        tipos = sorted({_txt(t) for t in re.findall(r'id="id_sc_field_tipofolha_\d+">(.*?)</span>', bloco, re.S)} - {""})
        out.append({"ano": int(ano[0]) if ano else None,
                    "mes": MESES.get(sem_acento(_campo(corpo, "mesdescricao", n))),
                    "nome": _campo(corpo, "servidor", n), "cargo": _campo(corpo, "cargo", n),
                    "vinculo": _campo(corpo, "vinculo", n),
                    "bruto": _num(_campo(corpo, "totalvantagens", n)),
                    "liquido": _num(_campo(corpo, "valorliquido", n)), "tipos": tipos})
    return out


def _contagem(barra: str) -> tuple[int, int, int] | None:
    """(primeiro, último, total) de "[1 a 10 de 793 ]" na barra de baixo."""
    m = re.search(r"\[\s*(\d+)\s*a\s*(\d+)\s*de\s*(\d+)\s*\]", _txt(barra))
    return tuple(int(x) for x in m.groups()) if m else None


class Portal:
    """Uma sessão aberta na grade de remuneração de um órgão."""

    def __init__(self, url: str, s: Sessao | None = None):
        self.url, self.s = url, s or Sessao()
        st, pag = self.s.pedir(url)
        if st == 404:
            raise SemConsulta(f"a grade de remuneração não existe ({url})")
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        m = re.search(r'name="script_case_init" value="(\d+)"', pag)
        if not m or "id_sc_field_mesdescricao" not in pag and "Registros não encontrados" not in pag:
            raise SemConsulta("a página não tem a grade de remuneração do ScriptCase")
        self.init = m.group(1)
        self.seq = 0
        self.qt = False
        self.cargos = self._filtro("cargo")
        self.anos = sorted({int(a) for a in self._filtro("anofolha") if a.isdigit()}, reverse=True)
        if not self.cargos or not self.anos:
            raise SemConsulta("a grade não tem os filtros de cargo e ano")

    def _post(self, form: dict) -> dict:
        st, r = self.s.pedir(self.url + "index.php", {"script_case_init": self.init} | form)
        if st != 200:
            raise ConnectionError(f"{self.url}index.php: {st} {r[:150]!r}")
        try:
            j = json.loads(r)
        except ValueError:
            raise ConnectionError(f"{self.url}index.php: resposta sem JSON {r[:150]!r}") from None
        if isinstance(j, dict) and j.get("ss_time_out"):
            raise ConnectionError("a sessão do portal expirou")
        return j

    def _filtro(self, campo: str) -> list[str]:
        self.seq += 1
        st, r = self.s.pedir(self.url + "index.php", {"nmgp_opcao": "ajax_add_grid_search", "script_case_init": self.init,
                                                     "parm": campo, "seq": str(self.seq), "origem": "grid"})
        if st != 200:
            raise ConnectionError(f"{self.url}index.php: {st} {r[:150]!r}")
        return _opcoes(r)

    def _navegar(self, opc: str, parm: str) -> tuple[list[dict], tuple[int, int, int] | None]:
        j = self._post({"nmgp_opcao": "ajax_navigate", "opc": opc, "parm": parm})
        valores = {x.get("field"): x.get("value") or "" for x in j.get("setValue") or []}
        if "sc_grid_body" not in valores:
            raise ConnectionError(f"{self.url}: a grade não veio na resposta de {opc}")
        return ler_grade(valores["sc_grid_body"]), _contagem(valores.get("sc_grid_toobar_bot", ""))

    def aplicar(self, campo: str, valor: str) -> tuple[list[dict], tuple[int, int, int] | None]:
        """Aplica o filtro `campo = valor` (somado aos de outros campos); devolve só a primeira página."""
        return self._navegar("grid_search", f"{campo}_DYN_eq_DYN_{valor}##@@{valor}")

    def filtrar(self, campo: str, valor: str) -> list[dict]:
        """Aplica o filtro `campo = valor` (somado aos de outros campos) e devolve todos os registros, todas as páginas."""
        regs, cont = self.aplicar(campo, valor)
        if cont and cont[1] < cont[2] and not self.qt:
            regs, cont = self._navegar("muda_qt_linhas", str(POR_PAGINA))
            self.qt = True
        while cont and cont[1] < cont[2]:
            mais, novo = self._navegar("rec", str(cont[1] + 1))
            if not mais or not novo or novo[1] <= cont[1]:
                raise ConnectionError(f"{self.url}: a paginação parou no registro {cont[1]} de {cont[2]}")
            regs += mais
            cont = novo
        return regs


def mandato_do_cargo(cargo: str, camara: bool) -> str | None:
    """O mandato pelo cargo. Na Câmara, "PRESIDENTE" sozinho (a Câmara de Águas Belas usa) é vereador; na
    prefeitura não (presidente de comissão, de conselho)."""
    m = mandato(cargo)
    if m or not camara:
        return m
    return "vereador" if re.match(r"\s*(VICE[\s\-_.]*)?PRESIDENTE\b", sem_acento(cargo)) else None


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = consulta(orgao["link"])
    p = portal or Portal(url)
    camara = orgao.get("orgao") == "camara"
    cargos = [c for c in p.cargos if mandato_do_cargo(c, camara)]
    # Um registro por pessoa, mês e tipo de folha; fica a folha NORMAL (a EXTRA, de acerto, fica de fora). Se a mesma
    # pessoa tiver dois registros NORMAL no mesmo mês, os valores são somados.
    achados: dict[tuple, dict] = {}
    meses_vistos: set[str] = set()
    for ano in p.anos:
        if len(meses_vistos) >= meses or not cargos:
            break
        p.aplicar("anofolha", str(ano))   # sem ler as páginas: são todos os cargos do ano
        for cargo in cargos:
            for r in p.filtrar("cargo", cargo):
                if r["ano"] is None or r["mes"] is None or not r["nome"]:
                    # Melhor um erro do que um "sem-eleitos" falso se a grade mudar de formato.
                    raise ValueError(f"registro da grade sem ano, mês ou nome (formato novo?): cargo {cargo}, ano {ano}")
                m = mandato_do_cargo(r["cargo"], camara)
                if not m or not r["mes"] or r["ano"] != ano or (r["tipos"] and "NORMAL" not in r["tipos"]):
                    continue
                comp = f"{ano}-{r['mes']:02d}"
                chave = (r["nome"], r["cargo"], comp)
                if chave in achados:
                    a = achados[chave]
                    a["bruto"] = None if a["bruto"] is None or r["bruto"] is None else round(a["bruto"] + r["bruto"], 2)
                    a["liquido"] = None if a["liquido"] is None or r["liquido"] is None else round(a["liquido"] + r["liquido"], 2)
                    a["registros"] += 1
                    continue
                achados[chave] = r | {"mandato": m, "competencia": comp, "registros": 1}
                meses_vistos.add(comp)
    ultimos = sorted(meses_vistos, reverse=True)[:meses]
    quero = set(ultimos)
    hoje = date.today().isoformat()
    out = [Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="w3d", mandato=a["mandato"], nome=a["nome"], cargo=a["cargo"],
                 competencia=a["competencia"], bruto=a["bruto"], liquido=a["liquido"],
                 situacao=("+".join(a["tipos"]) or "") + (f" ({a['registros']} registros)" if a["registros"] > 1 else ""),
                 fonte=url, coletado_em=hoje)
           for a in achados.values() if a["competencia"] in quero]
    resumo = {"consulta": url, "meses_publicados": len(ultimos), "ultimo_mes": ultimos[0] if ultimos else "",
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
