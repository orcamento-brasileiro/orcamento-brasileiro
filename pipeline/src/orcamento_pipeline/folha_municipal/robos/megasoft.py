"""Robô da Megasoft (portais <órgão>.megasofttransparencia.com.br), em Goiás, Tocantins, Acre, MS e PA.

Como a página faz, sem login nem captcha (a folha não pede o reCAPTCHA que a configuração traz; ele é do e-SIC):
1. `GET /api/configuracao/carregamento-inicial` dá a configuração do portal: cidade ("Aloândia" ou "ADELÂNDIA - GO"),
   UF, título ("Prefeitura de" / "Câmara de") e o `tokenPortal`, um token público que a página manda a todo visitante.
2. As outras chamadas levam `Authorization: Bearer <tokenPortal>` e `cliente-integrado: megasoft-portal-da-transparencia`.
   Sem o token, a API responde que é preciso "solicitar o acesso (token)" ao órgão. O usuário autorizou em 04/12/2026
   usar o token que a página entrega, com a identificação honesta do projeto (comum.UA).
3. `GET /api/combo/?filtro=CARGO` lista os cargos com código; `GET /api/orgaos-e-servidores/servidor/paginado` com
   {ano, mes, codigoDoCargo, pagina, tamanhoDaPagina} dá a folha. Ano e mês são obrigatórios; meses ainda sem folha
   voltam com situacaoPagamento "NÃO PAGO" e sem valor, então o último mês é o mais novo com folha "PAGO".

O endereço do portal vem do link do órgão: direto (camarafeijo.megasofttransparencia.com.br/...) ou citado na página
do site da cidade (os sites *.to.leg.br embutem o portal da Megasoft). Se não, tenta pelo nome da cidade (<cidade> e
camara<cidade>). Em todos os casos a configuração tem de confirmar cidade, UF e prefeitura ou Câmara.

O robô da Núcleo Gov usa este cliente: a Núcleo Gov puxa a folha da Megasoft e recusa visitas automáticas (403).
Só os cargos de mandato (comum.mandato, mais o "AGENTE POLITICO (PREFEITO)" da Megasoft) são pedidos. O CPF que a API
devolve (mascarado) nunca é lido.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlencode, urlsplit

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento, ver_colunas

EMPRESAS = ("megasoft",)
PAGINA = 100
DOMINIO = "megasofttransparencia.com.br"
_AGENTE = re.compile(r"^\s*AGENTE\s+POLITICO\b[^(]*\(\s*([^)]*)\)")
_MENSAL = re.compile(r"MENSAL|NORMAL", re.I)
_SUB = re.compile(r"\b([a-z0-9-]+)\." + re.escape(DOMINIO), re.I)


def eleito(cargo: str) -> str | None:
    """comum.mandato, mais o "AGENTE POLITICO (PREFEITO)" e o "AGENTE POLITICO I (VICE-PREFEITO)" da Megasoft."""
    m = mandato(cargo or "")
    if m:
        return m
    a = _AGENTE.search(sem_acento(cargo or ""))
    return mandato(a.group(1)) if a else None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    """Os n meses até (ano, mes), do mais novo ao mais velho."""
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sem_acento(texto).lower())


class Megasoft:
    """Um portal da Megasoft. `um`/`varios` têm a mesma forma que o cliente da Núcleo Gov usa para a folha."""

    def __init__(self, sub: str, http: Http | None = None, hoje: date | None = None):
        self.sub = sub
        self.base = f"https://{sub}.{DOMINIO}"
        self.http = http or Http()
        self.hoje = hoje or date.today()
        self._token = None

    def fonte(self, modulo: str = "") -> str:
        return f"{self.base}/orgaos-e-servidores/servidor"

    def config(self) -> dict | None:
        """A configuração pública do portal (None se o endereço não existe). Guarda o token que a página usa."""
        st, corpo = self.http.chamar(self.base + "/api/configuracao/carregamento-inicial")
        if st == 404:
            return None
        if st >= 400:
            raise ConnectionError(f"{self.base}: configuração {st}")
        try:  # alguns endereços redirecionam para a página inicial (HTML): o portal existe, mas sem a API
            cfg = json.loads(corpo or b"null")
        except ValueError:
            return None
        if not isinstance(cfg, dict) or not cfg.get("cidade"):
            return None
        self._token = cfg.get("tokenPortal")
        return cfg

    def get(self, caminho: str, params: dict):
        for tentativa in range(2):
            if not self._token:
                self.config()
            h = {"Authorization": f"Bearer {self._token}", "cliente-integrado": "megasoft-portal-da-transparencia"}
            st, corpo = self.http.chamar(f"{self.base}/api{caminho}?{urlencode(params)}", None, h)
            if st >= 400 and tentativa == 0 and b"token" in corpo:
                self._token = None  # o token venceu: pega outro na configuração
                continue
            if st >= 400:
                raise ConnectionError(f"{self.base}/api{caminho}: {st} {corpo[:100]!r}")
            return json.loads(corpo or b"null")

    def um(self, acao: str, **params):
        if acao == "megasoft/cargos":
            return (self.get("/combo/", {"filtro": "CARGO"}) or {}).get("cargo") or []
        if acao == "megasoft/servidores":
            return self.get("/orgaos-e-servidores/servidor/paginado", params)
        raise ValueError(acao)

    def varios(self, pedidos: dict[str, dict]) -> dict:
        return {k: self.um(**p) for k, p in pedidos.items()}  # um de cada vez, com a pausa do Http

    def ultimo_megasoft(self) -> tuple[int, int] | None:
        """A API exige ano e mês: volta do mês atual até achar um mês com folha paga.

        Até 12 meses, e olhando 50 registros: a Câmara de Águas Lindas de Goiás (06/12/2026) tinha a última folha
        "PAGO" em 07/2026, e nela os primeiros registros ainda vinham "NÃO PAGO"."""
        for ano, mes in _antes(self.hoje.year, self.hoje.month, 12):
            r = self.um("megasoft/servidores", ano=str(ano), mes=f"{mes:02d}", pagina=1, tamanhoDaPagina=50) or {}
            if any(x.get("situacaoPagamento") == "PAGO" for x in r.get("registros") or []):
                return ano, mes
        return None


ESTADOS = {"AC": "acre", "GO": "goias", "MS": "matogrossodosul", "PA": "para", "TO": "tocantins"}
# A cidade como o portal escreve, quando não bate com o nome oficial (conferido à mão em 07/12/2026 pelo site do órgão
# citado na configuração e pelos cargos do portal): o nome antigo de São Valério e o erro de grafia de Muricilândia.
CIDADE_NO_PORTAL = {
    ("TO", "saovalerio"): {"saovaleriodanatividade"},   # Câmara de São Valério: "São Valério Da Natividade"
    ("TO", "muricilandia"): {"demurilandia"},           # Prefeitura: "Prefeitura Municipal" + "de Murilândia"
}


def confere(cfg: dict, orgao: dict, sub: str = "") -> bool:
    """A configuração do portal é deste órgão? Cidade, UF e prefeitura ou Câmara.

    A cidade às vezes vem com o estado ("ADELÂNDIA - GO", "DARCINÓPOLIS/TO", "NATIVIDADE DO TOCANTINS"), e o título
    às vezes não diz se é a Câmara ("Municipal"): aí vale o endereço (camara<cidade>), se o título não disser prefeitura.
    A cidade também pode vir sem o "do Tocantins" do nome oficial ("Marianópolis" para Marianópolis do Tocantins).
    Um portal ainda com a configuração de modelo (cidade "Implantacao") é conferido pelo endereço.
    Um portal com título "Município de" e o nome do órgão na URL (`codigoDoOrgao`, o caso de Marianópolis do Tocantins,
    06/12/2026) é do município inteiro, com prefeitura e Câmara: vale para os dois (o `montar` já separa os cargos).
    """
    titulo = sem_acento(cfg.get("tituloDoTopo") or "").upper()
    cidade = _slug(re.sub(r"\s*[-/]\s*[A-Za-z]{2}\s*$", "", cfg.get("cidade") or ""))
    m, uf = _slug(orgao["municipio"]), orgao["uf"].upper()
    est = ESTADOS.get(uf, "")
    cidades = {m} | ({m + est, m + "do" + est, m + "de" + est} if est else set()) | CIDADE_NO_PORTAL.get((uf, m), set())
    curta = bool(est) and cidade and m in {cidade + "do" + est, cidade + "de" + est}
    if cidade == "implantacao":
        # Portal com a configuração ainda de modelo (cidade "Implantacao", título "Prefeitura de" até nas Câmaras), mas
        # com a folha em dia (Câmaras de Esperantina, Nazário, São Sebastião do Tocantins..., 07/12/2026): vale o
        # endereço, <cidade> ou camara<cidade>, com a UF da configuração.
        sub = (sub or "").lower()
        e_camara = sub.startswith("camara")
        return (sub.removeprefix("camara") in cidades and (cfg.get("uf") or "").upper() == uf
                and e_camara == (orgao["orgao"] == "camara"))
    if "CAMARA" in titulo or "LEGISLATIV" in titulo:
        e_camara = True
    elif "PREFEIT" in titulo:
        e_camara = False
    elif "MUNICIPIO" in titulo:
        e_camara = orgao["orgao"] == "camara" and "codigodoorgao=" in (orgao.get("link") or "").lower()
    else:
        e_camara = sub.startswith(("camara", "cm"))
    return ((cidade in cidades or curta) and (cfg.get("uf") or "").upper() == uf
            and e_camara == (orgao["orgao"] == "camara"))


def subs_do_link(link: str, http: Http) -> list[str]:
    """Os portais Megasoft que o link cita: o próprio link, ou os que aparecem na página do site da cidade."""
    host = urlsplit((link or "").strip()).netloc.lower()
    if host.endswith("." + DOMINIO):
        return [host.removesuffix("." + DOMINIO).removeprefix("www.")]
    if not host:
        return []
    try:
        st, corpo = http.chamar(link.strip(), None, {"Accept": "text/html,*/*"})
    except ConnectionError:
        return []
    if st >= 400:
        return []
    subs = []
    for s in _SUB.findall(corpo.decode("utf-8", "replace")):
        s = s.lower().removeprefix("www.")
        if s not in subs:
            subs.append(s)
    return subs


def achar(orgao: dict, http: Http | None = None, pelo_link: bool = True) -> tuple[Megasoft | None, str]:
    """O portal Megasoft do órgão e uma nota do que se viu (para o motivo, quando não acha)."""
    http = http or Http()
    s = _slug(orgao["municipio"])
    pelo_nome = ["camara" + s, "cm" + s, s] if orgao["orgao"] == "camara" else [s, "cidadede" + s, "prefeitura" + s]
    candidatos = subs_do_link(orgao.get("link", ""), http) if pelo_link else []
    vistos, outros = set(), []
    for sub in candidatos + pelo_nome:
        if sub in vistos:
            continue
        vistos.add(sub)
        m = Megasoft(sub, http)
        cfg = m.config()
        if cfg and confere(cfg, orgao, sub):
            return m, ""
        if cfg:
            outros.append(f"{sub} é de {cfg.get('tituloDoTopo') or ''} {cfg.get('cidade') or ''}".strip())
    nota = "; ".join(outros[:2])
    return None, (f"o portal citado é de outro órgão ({nota})" if nota else "nenhum portal Megasoft do órgão")


def achar_por_nome(orgao: dict, http: Http | None = None) -> Megasoft | None:
    return achar(orgao, http, pelo_link=False)[0]


def ler_folha(cliente, meses: int, cargos: list[dict]):
    """(último mês, {mês: [linhas cruas]}) dos cargos de mandato. `cliente` é Megasoft ou o da Núcleo Gov."""
    codigos = [c["value"] for c in cargos if eleito(c.get("label", ""))]
    ultimo = cliente.ultimo_megasoft()
    if not ultimo:
        raise SemConsulta("megasoft: nenhum mês com folha paga")
    por_mes = {}
    for ano, mes in _antes(*ultimo, meses) if codigos else []:
        pedidos = {f"c{c}": {"acao": "megasoft/servidores", "ano": str(ano), "mes": f"{mes:02d}",
                             "codigoDoCargo": c, "pagina": 1, "tamanhoDaPagina": PAGINA} for c in codigos}
        resp = cliente.varios(pedidos)
        regs = []
        for k, ped in pedidos.items():
            r = resp.get(k) or {}
            regs += r.get("registros") or []
            pagina = 1
            while len(r.get("registros") or []) == PAGINA and pagina * PAGINA < int(r.get("total") or 0):
                pagina += 1
                r = cliente.um("megasoft/servidores",
                               **{**{x: y for x, y in ped.items() if x != "acao"}, "pagina": pagina}) or {}
                regs += r.get("registros") or []
        for x in regs:
            ver_colunas(x, completo=True)
        por_mes[(ano, mes)] = [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("proventos"),
                                "liquido": x.get("totalLiquido"), "situacao": x.get("situacao") or "",
                                "pago": x.get("situacaoPagamento") or "", "folha": "", "id": x.get("matricula")}
                               for x in regs]
    return ultimo, por_mes


def montar(orgao: dict, empresa: str, modulo: str, ultimo, por_mes: dict, fonte: str) -> tuple[list[Linha], dict]:
    """Uma Linha por pessoa e mês (a folha mensal) e o resumo para o estado."""
    hoje = date.today().isoformat()
    # a Câmara só paga vereador e a prefeitura só prefeito e vice: alguns portais de Câmara mostram a folha da
    # prefeitura (Itaguari, Campestre de Goiás), e esses nomes não podem entrar como se fossem da Câmara
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    out = []
    for (ano, mes), regs in sorted(por_mes.items(), reverse=True):
        grupos: dict[tuple, list[dict]] = {}
        for r in regs:
            if (eleito(r["cargo"] or "") in do_orgao and _num(r["bruto"]) is not None
                    and r["pago"].upper() != "NÃO PAGO"):
                grupos.setdefault((r["id"], (r["nome"] or "").strip(), r["cargo"].strip()), []).append(r)
        for (_, nome, cargo), rs in grupos.items():
            mensal = [r for r in rs if not r["folha"] or _MENSAL.search(r["folha"])]
            if not mensal:
                continue
            liq = [_num(r["liquido"]) for r in mensal]
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=empresa, mandato=eleito(cargo),
                nome=nome, cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=round(sum(_num(r["bruto"]) for r in mensal), 2),
                liquido=round(sum(liq), 2) if all(v is not None for v in liq) else None,
                situacao=mensal[0]["situacao"], fonte=fonte, coletado_em=hoje))
    resumo = {"consulta": modulo, "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len({x.competencia for x in out}),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    m, nota = achar(orgao, http)
    if not m:
        raise SemConsulta(nota)
    ultimo, por_mes = ler_folha(m, meses, m.um("megasoft/cargos"))
    linhas, resumo = montar(orgao, "megasoft", m.sub, ultimo, por_mes, m.fonte())
    return linhas, resumo
