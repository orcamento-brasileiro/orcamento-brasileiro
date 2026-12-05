"""Robô do Transparência Ativa (transparenciaativa.com.br): prefeituras e Câmaras da Paraíba (e Equador, RN).

O portal tem duas caras que leem a mesma base:
- a antiga, ASP.NET WebForms (`www.transparenciaativa.com.br/ServidoresComSalario.aspx?Entidade=N&Ano=AAAA`), com
  o número da entidade próprio do portal e filtros por postback;
- a nova, `sigp.transparenciaativa.com.br`, ASP.NET MVC, em que o órgão é o código IBGE da cidade e a entidade
  (0 prefeitura, 1 Câmara, 2 fundo de saúde, 8 previdência...). É a que este robô usa, qualquer que seja o link do PNTP.

Como a página nova faz, sem captcha nem login:
1. `POST /Home/ListaEntidades` (codigo=<IBGE>) lista as entidades da cidade: diz se o órgão está no portal.
2. `GET /Servidores/Servidores/<IBGE>/<entidade>?ano=AAAA` é a tabela de servidores do ano inteiro (todas as
   competências, coluna "Comp" em MMAAAA). É um MVC Grid (NonFactors): filtra e pagina pela própria URL,
   `Cargo-contains=PREFEIT`, `Regime-equals=ELE`, `rows=100` (o máximo que o portal aceita) e `page=N`.
   Cada linha traz nome, CPF mascarado, matrícula, lotação, regime, cargo, competência, total de vantagens
   (o bruto) e total de descontos. O CPF é descartado aqui mesmo: só se leem as colunas de nome em diante.
3. Os anos até 2024 ficam só na página antiga (a nova responde `legacyUrl`); a lista do ano vem vazia na nova.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:transparenciaativa.com.br",)
RAIZ = "https://sigp.transparenciaativa.com.br"
ENTIDADE = {"prefeitura": "0", "camara": "1"}
POR_PAGINA = 100       # o portal não devolve mais que isso por página
ANOS_ATRAS = 2         # além do ano corrente, quantos anos procurar para juntar os meses pedidos


class Sigp(Http):
    """O `comum.Http` (pausa e novas tentativas) com GET de HTML e POST de formulário."""

    def pedir(self, url: str, form: dict | None = None) -> str:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                req = urllib.request.Request(url, data=dados, headers=h)
                with urllib.request.urlopen(req, timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: HTTP {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def entidades(self, ibge: str) -> list[tuple[str, str]]:
        """[(código da entidade, nome)] da cidade no portal."""
        r = self.pedir(RAIZ + "/Home/ListaEntidades", {"codigo": ibge})
        try:
            return [(str(e["value"]), e["text"]) for e in json.loads(r)]
        except (ValueError, KeyError, TypeError) as e:
            raise ConnectionError(f"ListaEntidades: resposta inesperada {r[:120]!r}") from e

    def tabela(self, ibge: str, entidade: str, ano: int, filtro: dict | None = None, pagina: int = 1) -> str:
        return self.pedir(url_tabela(ibge, entidade, ano, filtro, pagina))


def url_tabela(ibge: str, entidade: str, ano: int, filtro: dict | None = None, pagina: int = 1,
               rows: int = POR_PAGINA) -> str:
    q = {"ano": str(ano)} | (filtro or {}) | {"rows": str(rows)}
    if pagina > 1:
        q["page"] = str(pagina)
    return f"{RAIZ}/Servidores/Servidores/{ibge}/{entidade}?" + urllib.parse.urlencode(q)


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def total(pagina: str) -> int | None:
    """O total de registros do filtro; None quando a página não tem a tabela (órgão que não está no portal)."""
    m = re.search(r'data-total-rows="(\d+)"', pagina)
    return int(m.group(1)) if m else None


def ler_linhas(pagina: str) -> list[dict]:
    """As linhas da tabela, sem o CPF: as células vêm na ordem ações, nome, CPF, matrícula, lotação, regime,
    cargo, competência, vantagens, descontos. Lê-se a de índice 2 (CPF) só para pulá-la."""
    corpo = pagina[pagina.find("<tbody"):pagina.find("</tbody>")] if "<tbody" in pagina else ""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 10:
            continue
        out.append({"nome": _texto(tds[1]), "matricula": _texto(tds[3]), "lotacao": _texto(tds[4]),
                    "regime": _texto(tds[5]), "cargo": _texto(tds[6]), "comp": _texto(tds[7]),
                    "vantagens": _num(_texto(tds[8])), "descontos": _num(_texto(tds[9]))})
    return out


def competencia(comp: str, ano: int) -> tuple[int, int] | None:
    """(ano, mês) da coluna "Comp" (MMAAAA); None para o que não é mês de folha (13º, etc.)."""
    m = re.fullmatch(r"(\d{2})(\d{4})", comp.strip())
    if not m:
        return None
    mes, a = int(m.group(1)), int(m.group(2))
    if not 1 <= mes <= 12 or a != ano:
        return None
    return a, mes


def _mandato_da_linha(ln: dict, orgao: str) -> str | None:
    """Pelo cargo; na Câmara, quem tem regime "ELE" (eletivo) é vereador mesmo com o cargo só "PRESIDENTE".
    Na prefeitura não vale: lá o conselheiro tutelar também é eletivo."""
    m = mandato(ln["cargo"])
    if m:
        return m
    if orgao == "camara" and ln["regime"].upper().startswith("ELE"):
        return "vereador"
    return None


def buscar(s: Sigp, ibge: str, entidade: str, ano: int, filtro: dict) -> list[dict]:
    """Todas as páginas de um filtro."""
    out, pagina = [], 1
    while True:
        r = s.tabela(ibge, entidade, ano, filtro, pagina)
        n = total(r)
        linhas = ler_linhas(r)
        out += linhas
        if not linhas or n is None or len(out) >= n or pagina >= 50:
            return out
        pagina += 1


def coletar(orgao: dict, meses: int, s: Sigp | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Sigp()
    hoje = hoje or date.today()
    ibge = str(orgao.get("ibge") or "").strip()
    if not re.fullmatch(r"\d{7}", ibge):
        raise SemConsulta(f"órgão sem código IBGE: {orgao.get('municipio')}")
    tipo = orgao.get("orgao", "")
    entidade = ENTIDADE.get(tipo)
    if entidade is None:
        raise SemConsulta(f"tipo de órgão desconhecido: {tipo}")
    ents = s.entidades(ibge)
    if entidade not in {c for c, _ in ents}:
        raise SemConsulta(f"o portal não tem a {'Câmara' if tipo == 'camara' else 'prefeitura'} de "
                          f"{orgao.get('municipio')} (entidades: {'; '.join(n for _, n in ents) or 'nenhuma'})")

    filtros = [{"Cargo-contains": t} for t in BUSCA_CARGOS] + [{"Regime-equals": "ELE"}]
    achados: dict[tuple, dict] = {}   # (matrícula, nome, competência, vantagens) → linha
    publicados: set[tuple[int, int]] = set()
    anos_com_folha = []
    for ano in range(hoje.year, hoje.year - ANOS_ATRAS - 1, -1):
        if len(publicados) >= meses:
            break
        n = total(s.tabela(ibge, entidade, ano, pagina=1))
        if not n:
            continue
        anos_com_folha.append(ano)
        for f in filtros:
            for ln in buscar(s, ibge, entidade, ano, f):
                quando = competencia(ln["comp"], ano)
                if not quando:
                    continue
                publicados.add(quando)
                m = _mandato_da_linha(ln, tipo)
                if m:
                    achados.setdefault((ln["matricula"], ln["nome"], quando, ln["vantagens"]), ln | {"mandato": m})
    if not anos_com_folha:
        raise SemConsulta(f"a lista de servidores está vazia de {hoje.year - ANOS_ATRAS} a {hoje.year} "
                          "(anos anteriores só no portal antigo)")

    escolhidos = sorted(publicados, reverse=True)[:meses]
    fica = set(escolhidos)
    out: list[Linha] = []
    cargos: set[str] = set()
    for (_, _, quando, _), ln in sorted(achados.items(), key=lambda kv: (kv[0][2], kv[1]["nome"])):
        if quando not in fica:
            continue
        cargos.add(ln["cargo"])
        bruto, desc = ln["vantagens"], ln["descontos"]
        out.append(Linha(
            ibge=int(ibge), uf=orgao["uf"], municipio=orgao["municipio"], orgao=tipo, empresa="transparenciaativa",
            mandato=ln["mandato"], nome=ln["nome"], cargo=ln["cargo"], competencia=f"{quando[0]}-{quando[1]:02d}",
            bruto=bruto, liquido=round(bruto - desc, 2) if bruto is not None and desc is not None else None,
            situacao=ln["regime"], fonte=url_tabela(ibge, entidade, quando[0], rows=POR_PAGINA),
            coletado_em=date.today().isoformat()))
    resumo = {"consulta": url_tabela(ibge, entidade, escolhidos[0][0]) if escolhidos else "",
              "meses_publicados": len(escolhidos),
              "ultimo_mes": f"{escolhidos[0][0]}-{escolhidos[0][1]:02d}" if escolhidos else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
