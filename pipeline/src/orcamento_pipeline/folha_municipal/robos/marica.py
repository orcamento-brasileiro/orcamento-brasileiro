"""Robô do portal próprio da Prefeitura de Maricá (Laravel sobre o e-cidade).

A folha de pagamentos (`https://transparencia.marica.rj.gov.br/e-cidade/folha-de-pagamentos`) é uma tela Laravel que
consulta o e-cidade por baixo. A página monta o formulário por AJAX, sem captcha nem login:

1. `GET` da tela: devolve o token CSRF (`meta[name=csrf-token]`) e a lista de instituições (o `select institution`).
   A Prefeitura é a opção "PREFEITURA MUNICIPAL DE MARICA" (as companhias, fundos e o instituto de previdência
   também aparecem).
2. `POST configurar-pesquisa` com `whatHasChanged=institution&institutionId=<id>` devolve os anos e os filtros; com
   `whatHasChanged=year&institutionId=<id>&year=<ano>` a sessão passa a valer para aquele exercício (sem isso o
   `pesquisar` responde 422 "Exercício inválido").
3. `PUT pesquisar` com `institution`, `year`, `month`, `office`, `bond`, `per_page`... devolve o fragmento HTML da
   tabela: Matrícula, Nome, Cargo, Lotação, Admissão, Exoneração/Inativação, Competência, CH Mensal, **Vencimento** e
   **Descontos**. O filtro "Vínculo" = "EXERCENTE DE MANDATO ELETIVO" traz prefeito e vice numa consulta só.
4. O líquido não vem numa coluna: é o Vencimento menos os Descontos. Não há CPF na tabela.

Até 07/12/2026 o Vencimento e os Descontos vinham "N/A" (e os "Dados Financeiros" diziam "Não existe registros
financeiros"); desde 14/12/2026 o portal voltou a trazer os valores, e o robô coleta prefeito e vice.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("marica",)
BASE = "https://transparencia.marica.rj.gov.br/e-cidade/folha-de-pagamentos"
VINCULO_ELEITO = "MANDATO ELETIVO"
MESES_VAZIOS = 6        # meses seguidos sem folha antes de parar (24 se ainda não achou nenhum)
MAX_ANO_VAZIO = 24


class Sessao:
    """GET/POST/PUT com cookie e token CSRF, com pausa entre chamadas e novas tentativas."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 90):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self.csrf = ""
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, dados: dict | None = None, metodo: str | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*",
             "X-Requested-With": "XMLHttpRequest"}
        corpo = None
        if dados is not None:
            corpo = urllib.parse.urlencode(dados).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        if self.csrf:
            h["X-CSRF-TOKEN"] = self.csrf
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=corpo, headers=h, method=metodo),
                                   timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _meta_csrf(pagina: str) -> str:
    m = re.search(r'name="csrf-token" content="([^"]+)"', pagina)
    return m.group(1) if m else ""


def selecoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    """(valor, texto) das opções do select `name=<nome>`."""
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(nome), pagina, re.S)
    if not m:
        return []
    return [(html.unescape(v), _texto(t)) for v, t in
            re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)]


def instituicao(pagina: str, orgao: str) -> str:
    """O id da instituição do órgão (a Prefeitura, não as companhias nem o instituto de previdência)."""
    alvo = "CAMARA" if orgao == "camara" else "PREFEITURA"
    for valor, texto in selecoes(pagina, "institution"):
        if valor and sem_acento(texto).startswith(alvo):
            return valor
    return ""


def _num(s: str | None) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _competencia(s: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", (s or "").strip())
    return (int(m.group(2)), int(m.group(1))) if m else None


def linhas_da_tabela(pagina: str) -> list[dict]:
    """As linhas da tabela de resultado como {nome, cargo, competencia, bruto, descontos}."""
    titulos = [_texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S)]
    if not titulos:
        return []
    col = {sem_acento(t): i for i, t in enumerate(titulos)}

    def indice(*nomes):
        return next((col[n] for n in nomes if n in col), None)

    i_nome, i_cargo = indice("NOME"), indice("CARGO")
    i_comp, i_bruto = indice("COMPETENCIA"), indice("VENCIMENTO")
    i_desc = indice("DESCONTOS")
    if None in (i_nome, i_cargo, i_comp, i_bruto):
        return []
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        tds = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) <= max(i_nome, i_cargo, i_comp, i_bruto):
            continue
        if not tds[i_nome] or not tds[i_cargo]:
            continue
        out.append({"nome": tds[i_nome], "cargo": tds[i_cargo], "competencia": tds[i_comp],
                    "bruto": tds[i_bruto], "descontos": tds[i_desc] if i_desc is not None else ""})
    return out


def _pesquisar(s: Sessao, inst: str, ano: int, mes: int, campo: str, valor: str) -> tuple[int, str]:
    dados = {"institution": inst, "year": str(ano), "month": str(mes), "office": "", "occupation": "",
             "bond": "", "registration": "", "name": "", "display_fired": "0", "per_page": "200",
             "table_search": "", "sort_field": "", "sort_direction": "", "page": "1"}
    dados[campo] = valor
    return s.pedir(BASE + "/pesquisar", dados, metodo="PUT")


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Sessao()
    st, pagina = s.pedir(BASE)
    if st >= 400:
        raise ConnectionError(f"{BASE}: {st}")
    s.csrf = _meta_csrf(pagina)
    if not s.csrf:
        raise SemConsulta("o portal não devolveu o token da página (CSRF)")
    inst = instituicao(pagina, orgao.get("orgao", ""))
    if not inst:
        raise SemConsulta("o portal não lista a prefeitura/Câmara nas instituições da folha")
    st, cfg = s.pedir(BASE + "/configurar-pesquisa",
                      {"whatHasChanged": "institution", "institutionId": inst}, metodo="POST")
    if st >= 400:
        raise ConnectionError(f"{BASE}/configurar-pesquisa: {st}")
    anos = sorted((int(v) for v, _ in selecoes(cfg, "year") if v.isdigit()), reverse=True)
    if not anos:
        raise SemConsulta("o portal não tem anos publicados na folha")

    querem = {"prefeito", "vice-prefeito"} if orgao.get("orgao") != "camara" else {"vereador"}
    vinculo = next((v for v, t in selecoes(cfg, "bond") if VINCULO_ELEITO in sem_acento(f"{v} {t}")), "")
    filtros: list[tuple[str, str]] = []
    if vinculo:
        filtros.append(("bond", vinculo))
    else:  # sem o filtro de vínculo, pede cargo por cargo
        filtros += [("office", v) for v, t in selecoes(cfg, "office") if v and mandato(t) in querem]
    if not filtros:
        raise SemConsulta("o portal não tem filtro de vínculo nem de cargo para os eleitos")

    hoje = hoje or date.today()
    publicados: list[tuple[int, int]] = []
    cargos_vistos: set[str] = set()
    out: list[Linha] = []
    vazios, parar = 0, False
    for ano in anos:
        if len(publicados) >= meses or parar:
            break
        st, _ = s.pedir(BASE + "/configurar-pesquisa",
                        {"whatHasChanged": "year", "institutionId": inst, "year": str(ano)}, metodo="POST")
        if st >= 400:
            continue   # exercício que o portal não aceita
        for mes in range(12, 0, -1):
            if len(publicados) >= meses:
                break
            regs: list[dict] = []
            for campo, valor in filtros:
                st, r = _pesquisar(s, inst, ano, mes, campo, valor)
                if st < 400:
                    regs += linhas_da_tabela(r)
            grupos: dict[tuple[str, str], list[dict]] = {}
            for r in regs:
                if _competencia(r["competencia"]) != (ano, mes):
                    continue
                m = mandato(r["cargo"])
                if m not in querem:
                    continue
                cargos_vistos.add(r["cargo"])
                grupos.setdefault((r["nome"].upper(), r["cargo"]), []).append(r)
            if not grupos:
                vazios += 1
                if vazios >= (MESES_VAZIOS if publicados else MAX_ANO_VAZIO):
                    parar = True
                    break
                continue
            vazios = 0
            publicados.append((ano, mes))
            for rs in grupos.values():
                r = rs[0]
                bruto = [_num(x["bruto"]) for x in rs]
                desc = [_num(x["descontos"]) for x in rs]
                b = round(sum(v for v in bruto if v is not None), 2) if any(v is not None for v in bruto) else None
                d = round(sum(v for v in desc if v is not None), 2) if any(v is not None for v in desc) else None
                liquido = round(b - d, 2) if b is not None and d is not None else None
                situacao = f"soma de {len(rs)} linhas" if len(rs) > 1 else ""
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao.get("orgao", ""), empresa=EMPRESAS[0],
                    mandato=mandato(r["cargo"]), nome=r["nome"], cargo=r["cargo"],
                    competencia=f"{ano}-{mes:02d}", bruto=b, liquido=liquido, situacao=situacao,
                    fonte=BASE, coletado_em=hoje.isoformat()))
    if not publicados:
        raise SemConsulta("o portal não publicou a folha de prefeito/vice nos últimos meses")
    ultimo = max(publicados)
    resumo = {"consulta": f"{BASE}/pesquisar", "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len(publicados), "cargos": "; ".join(sorted(cargos_vistos))}
    return out, resumo
