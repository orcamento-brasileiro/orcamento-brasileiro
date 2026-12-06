"""Robô do "Portal pt.<cidade>" de Minas (e de duas cidades do RJ): pt.<cidade>.mg.gov.br/Folha, ptn.…, transparencia.….

Portal PHP que se repete em ~100 prefeituras e Câmaras de MG (Campo das Vertentes e arredores). Fica atrás do
Cloudflare, mas o Cloudflare só serve a página: o Python comum recebe 200, sem desafio. A página /Folha ("Folha
Salarial") tem um formulário `cns` e a consulta é um POST em `/Relatorios/Folha.php`, sem captcha nem login:
- `INT_EXR` (o ano; a lista de anos está no `<select>` da página) e `Mes` (1..12, 13 = 13º, `%` = o ano todo);
- `ID5_CGO` (o código do cargo), da lista de `POST /Webservices/atualizarCargos.php` (INT_EXR=ano):
  `<option value='01050'>PREFEITO MUNICIPAL</option>`; os outros filtros vão vazios;
- `INT_PAG` (a página) e `LG_ALT_PAG` (S na primeira); a resposta chama `preencherPaginador(N)` com o total de páginas.
A resposta é HTML: um bloco por pessoa, folha e mês ("Folha Salarial - Outubro / 2026"), com Nome, CPF mascarado
(nunca lido), Situação, Cargo, Função, Competência (MM/AAAA), os proventos e descontos e, no fim, "Remuneração Bruta",
"Total de Descontos" e "Total da Remuneração Após Deduções" (o líquido).

O mesmo mês pode ter vários blocos da mesma pessoa: a folha mensal (a que traz "Salário base"), o adiantamento do
salário (provento "ADIANTAMENTO", que a folha mensal desconta como "DESCONTO ADIANT. SALARIO"), o adiantamento do 13º e
férias. O robô fica com a folha mensal: o bruto é o dela; o líquido é o dela mais o adiantamento de salário que ela
descontou (senão o líquido mostraria só a metade que sobrou). 13º e férias ficam de fora. Alguns portais escondem
os eventos (Descoberto); aí o bloco extra sem "Salário base" entra no líquido só se a soma não passa do bruto.
Outros não mostram a linha do líquido (Caranaíba): o líquido é o bruto menos o total de descontos; e outros não
mostram total nenhum (Câmara de Catas Altas da Noruega): bruto e descontos são a soma dos eventos. A Câmara de
Caranaíba esconde o nome: a linha fica "(sem nome no portal, matrícula N)".

Eleito que a lista de cargos não traz (Descoberto paga o prefeito como "AGENTE ADMINISTRAÇÃO 2", lotação "GABINETE
DO PREFEITO - PREFEITO") é procurado pelo nome do TSE 2024 e só entra se a folha também o liga ao mandato
(forma de admissão eletiva ou política, ou o mandato no cargo, na função ou na lotação).

O robô pede só os cargos de mandato (comum.mandato) do órgão, um ano por vez (Mes=%). Na Câmara sem cargo de
vereador na lista, procura "Agente Político" e "Eletivo" na forma de admissão (STR_TFA_FUNC 7 e 3) e reconhece os
eleitos pelo nome (TSE 2024). Em geral o site serve um órgão só; em Coronel Xavier Chaves o portal da
Prefeitura traz também os vereadores, e a Câmara usa o mesmo link.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ...fontes import CONTEXTO_TLS
from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, so_letras

EMPRESAS = ("ptmg",)
_SEM_VERIFICAR = ssl.create_default_context()
_SEM_VERIFICAR.check_hostname = False    # alguns servidores mandam a cadeia de certificados incompleta;
_SEM_VERIFICAR.verify_mode = ssl.CERT_NONE   # os dados são públicos e só vão os filtros
FORMAS_POLITICAS = ("7", "3")   # Agente Político, Eletivo


class Sessao:
    def __init__(self, base: str, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        self.base, self.pausa, self.tentativas, self.tempo, self._ultima = base, pausa, tentativas, tempo, 0.0
        self._jar = http.cookiejar.CookieJar()
        self._op = self._abridor(CONTEXTO_TLS)

    def _abridor(self, ctx):
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar),
                                           urllib.request.HTTPSHandler(context=ctx))

    def pedir(self, caminho: str, form: dict | None = None) -> str:
        h = {"User-Agent": UA, "Referer": self.base + "/Folha"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(self.base + caminho, data=dados, headers=h),
                                   timeout=self.tempo) as r:
                    return r.read().decode("latin-1")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{self.base}{caminho}: {e.code}") from e
                erro = e
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLCertVerificationError):
                    self._op = self._abridor(_SEM_VERIFICAR)
                    continue
                erro = e
            except (TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{self.base}{caminho}: {erro}")


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    return f"{u.scheme or 'https'}://{u.netloc}"


def _num(s) -> float | None:
    s = str(s or "").replace("R$", "").replace("&nbsp;", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def anos(pagina: str) -> list[str]:
    m = re.search(r"<SELECT[^>]*id=['\"]?INT_EXR.*?</SELECT>", pagina, re.S | re.I)
    return re.findall(r"value=['\"]?(\d{4})", m.group(0)) if m else []


def cargos(resposta: str) -> list[tuple[str, str]]:
    return [(c, _texto(n)) for c, n in re.findall(r"<option[^>]*value=['\"]?([^'\">]*)['\"]?[^>]*>([^<]*)", resposta,
                                                   flags=re.I) if c]


def _campo(bloco: str, rotulo: str) -> str:
    m = re.search(rf"{rotulo}\s*:\s*([^<]*)<", bloco)
    return _texto(m.group(1)) if m else ""


def _total(bloco: str, rotulo: str) -> str | None:
    m = re.search(rf"{rotulo}:\s*(?:<[^>]+>\s*)*R\$\s*([\d.,-]+)", bloco)
    return m.group(1) if m else None


def blocos(resposta: str) -> list[dict]:
    """Os blocos "Folha Salarial - <mês> / <ano>" da resposta, sem o CPF."""
    out = []
    partes = re.split(r"Folha Salarial\s*-\s*", resposta)[1:]
    for b in partes:
        comp = re.search(r"Compet[êe]ncia:\s*(\d{1,2})/(\d{4})", b)
        if not comp:
            continue
        eventos = []
        for cod, desc, _ref, prov, descn in re.findall(
                r"<TR>\s*<TD>([^<]*)</TD>\s*<TD>([^<]*)</TD>\s*<TD[^>]*>([^<]*)</TD>\s*<TD[^>]*>([^<]*)</TD>\s*"
                r"<TD[^>]*>([^<]*)</TD>\s*</TR>", b, re.I):
            eventos.append((_texto(desc), _num(prov), _num(descn)))
        bruto = _num(_total(b, r"Remunera[çc][ãa]o Bruta"))
        desc = _num(_total(b, r"Total de Descontos"))
        liq = _num(_total(b, r"Ap[óo]s Dedu[çc][õo]es"))
        if bruto is None and eventos:   # alguns portais não mostram os totais: soma os eventos
            bruto = round(sum(p or 0 for _, p, _ in eventos), 2)
            desc = round(sum(d or 0 for _, _, d in eventos), 2)
        if liq is None and bruto is not None and desc is not None:   # e outros não mostram a linha do líquido
            liq = round(bruto - desc, 2)
        mat = re.search(r"Matr[íi]cula:\s*([\w./-]+)", b)
        nome = _campo(b, "Nome")
        if not nome:   # Câmara de Caranaíba: o bloco não traz o nome, só vínculo e matrícula
            nome = f"(sem nome no portal, matrícula {mat.group(1)})" if mat else "(sem nome no portal)"
        out.append({
            "nome": nome, "cargo": _campo(b, "Cargo"), "funcao": _campo(b, "Função"),
            "forma": _campo(b, "Forma de Admissão"), "lotacao": _campo(b, "Lotação"),
            "situacao": _campo(b, "Situação"), "mes": int(comp.group(1)), "ano": int(comp.group(2)),
            "base": "Salário base" in b or "Salario base" in b, "eventos": eventos, "bruto": bruto, "liquido": liq,
        })
    return out


def _pessoa(nome: str) -> str:
    """A chave da pessoa: o nome sem acento, com os números (a matrícula de quem não tem nome no portal)."""
    return so_letras(nome) + "|" + "".join(re.findall(r"\d+", nome))


def _tipo(b: dict) -> str:
    """mensal | adiantamento | 13 | ferias, pelos proventos do bloco."""
    prov = [d.upper() for d, p, _ in b["eventos"] if p]
    if b["base"] or not prov:
        return "mensal"
    if all(re.search(r"13|TERC|NATAL|GRATIFICA[CÇ][AÃ]O NATALINA", d) for d in prov):
        return "13"
    if all("FERIAS" in so_letras(d) for d in prov):
        return "ferias"
    if all(re.search(r"ADIANT", d) for d in prov):
        return "adiantamento"
    return "mensal"


def juntar(bls: list[dict]) -> list[dict]:
    """Um registro por pessoa e mês: a folha mensal, com o adiantamento de salário somado ao líquido."""
    por: dict[tuple, list[dict]] = {}
    for b in bls:
        if not 1 <= b["mes"] <= 12:
            continue
        por.setdefault((b["ano"], b["mes"], _pessoa(b["nome"]), b["cargo"]), []).append(b)
    out = []
    for chave, grupo in por.items():
        mensais = [b for b in grupo if _tipo(b) == "mensal"]
        if not mensais:
            continue
        com_base = [b for b in mensais if b["base"]] or mensais
        m = max(com_base, key=lambda b: b["bruto"] or 0)
        liquido = m["liquido"]
        descontou = any("ADIANT" in d.upper() and not re.search(r"13|TERC|FERIAS", so_letras(d)) and v
                        for d, _, v in m["eventos"])
        if descontou and liquido is not None:
            liquido += sum(b["liquido"] or 0 for b in grupo if _tipo(b) == "adiantamento")
        elif not m["eventos"] and liquido is not None and m["bruto"]:
            # Portal que esconde os eventos: o bloco sem "Salário base" do mesmo mês só é o adiantamento que a folha
            # descontou se a soma dos líquidos não passa do bruto (um adiantamento de 13º passaria).
            extra = sum(b["liquido"] or 0 for b in grupo if b is not m and not b["base"])
            if extra and liquido + extra <= m["bruto"] + 0.01:
                liquido += extra
        out.append(m | {"liquido": round(liquido, 2) if liquido is not None else None})
    return out


def _form(ano: str, cargo: str = "", forma: str = "", nome: str = "", pag: int = 1) -> dict:
    return {"INT_PAG": str(pag), "LG_PENS_FUNC": "", "STR_LOT": "", "NM_SEC": "", "ID5_FCAO": "", "INT_SGLA_CGO": "",
            "ID5_CGO": cargo, "NM_TST_FUNC": "", "STR_TFA_FUNC": forma, "NM_FUNC": nome, "INT_PSSOA": "",
            "ID7_FUNC": "", "INT_EXR": ano, "Mes": "%", "LG_ALT_PAG": "S" if pag == 1 else "N"}


def _consultar(s: Sessao, form: dict) -> list[dict]:
    r = s.pedir(f"/Relatorios/Folha.php?DataHora={int(time.time() * 1000)}", form)
    out = blocos(r)
    m = re.search(r"preencherPaginador\((\d+)\)", r)
    for pag in range(2, int(m.group(1)) + 1 if m else 1):
        f = dict(form, INT_PAG=str(pag), LG_ALT_PAG="N")
        out += blocos(s.pedir(f"/Relatorios/Folha.php?DataHora={int(time.time() * 1000)}", f))
    return out


def _politico(b: dict, m: str) -> bool:
    """Quem foi achado pelo nome só entra se a folha também o liga ao mandato: forma de admissão "Eletivo" ou
    "Agente Político", ou o mandato no cargo, na função ou na lotação ("GABINETE DO PREFEITO - PREFEITO")."""
    if re.search(r"ELETIV|POLITIC", so_letras(b["forma"])):
        return True
    palavra = "VEREAD" if m == "vereador" else ("VICE" if m == "vice-prefeito" else "PREFEIT")
    alvo = so_letras(" ".join((b["cargo"], b["funcao"], b["lotacao"])))
    if m == "prefeito":
        return bool(re.search(r"\bPREFEITO\s*$|-\s*PREFEITO\b", alvo)) and "VICE" not in alvo
    return palavra in alvo


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    base = base_do_link(orgao["link"])
    s = s or Sessao(base)
    pagina = s.pedir("/Folha")
    if "Relatorios/Folha.php" not in pagina and "INT_EXR" not in pagina:
        if "Just a moment" in pagina or "challenge-platform" in pagina:
            raise SemConsulta("o Cloudflare responde com desafio anti-robô")
        raise SemConsulta("o site não tem a consulta da Folha Salarial do Portal pt.<cidade>")
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    eleitos = {so_letras(n): mandato(c) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
               if mandato(c) in do_orgao}
    hoje = date.today().isoformat()
    registros: list[tuple[str, str, dict]] = []   # (cargo, mandato, bloco)
    for ano in anos(pagina)[:3]:
        cods = [c for c, n in cargos(s.pedir("/Webservices/atualizarCargos.php", {"INT_EXR": ano}))
                if mandato(n) in do_orgao]
        do_ano = []
        for cod in cods:
            for b in juntar(_consultar(s, _form(ano, cargo=cod))):
                cargo = b["cargo"] if mandato(b["cargo"]) else b["funcao"]
                if mandato(cargo) in do_orgao:
                    do_ano.append((cargo, mandato(cargo), b))
        # Eleito que não apareceu pelo cargo: na prefeitura, procura cada um pelo nome; na Câmara, só se nenhum
        # vereador apareceu, pela forma de admissão (Agente Político, Eletivo).
        achados = {so_letras(b["nome"]) for _, _, b in do_ano}
        if orgao["orgao"] == "camara":
            pedidos = [_form(ano, forma=f) for f in FORMAS_POLITICAS] if eleitos and not do_ano else []
        else:
            pedidos = [_form(ano, nome=n) for n in eleitos if n not in achados]
        for f in pedidos:
            for b in juntar(_consultar(s, f)):
                m = eleitos.get(so_letras(b["nome"]))
                if m and so_letras(b["nome"]) not in achados and _politico(b, m):
                    do_ano.append((f"{b['cargo']} ({m.upper()} pelo nome, TSE 2024)", m, b))
        registros += do_ano
        if len({(b["ano"], b["mes"]) for _, _, b in registros}) >= meses:
            break
    if not registros:
        raise SemConsulta("a Folha Salarial não tem prefeito, vice nem vereador nos últimos anos")
    comps = sorted({(b["ano"], b["mes"]) for _, _, b in registros}, reverse=True)[:meses]
    out, vistos = [], set()
    for cargo, m, b in registros:
        comp = f"{b['ano']}-{b['mes']:02d}"
        chave = (comp, _pessoa(b["nome"]), cargo)
        if (b["ano"], b["mes"]) not in comps or chave in vistos:
            continue
        vistos.add(chave)
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="ptmg", mandato=m, nome=b["nome"], cargo=cargo, competencia=comp,
            bruto=b["bruto"], liquido=b["liquido"], situacao=b["situacao"], fonte=base + "/Folha", coletado_em=hoje))
    return out, {"consulta": base + "/Folha", "ultimo_mes": f"{comps[0][0]}-{comps[0][1]:02d}",
                 "meses_publicados": len(comps), "cargos": "; ".join(sorted({x.cargo for x in out}))}
