"""Robô dos sites da Workstation (workstation.app.br) em MG: <site>/transparencia/gestao-de-pessoal/folha-salarial-servidores/.

Sites WordPress de prefeituras e Câmaras da Zona da Mata. Sem captcha nem login. A "Folha Salarial dos Servidores":
1. `POST …/folha-salarial-servidores/action/` com `post_exercicio_fiscal=<ano>` guarda o ano na sessão (cookie) e
   manda para `…/selecionar/`, a lista dos meses do ano (`relatorio/?get_mes_folha_salarial=MM`);
2. `GET …/relatorio/?get_mes_folha_salarial=MM` traz a folha do mês inteira numa tabela HTML: Servidor, Cargo,
   Matrícula, Admissão, Tipo, Carga Horária, Remuneração Bruta, Descontos e Remuneração Líquida. Sem CPF.
O portal avisa que a remuneração bruta pode incluir férias e 13º (não há folha separada).
Na prefeitura ficam prefeito e vice; na Câmara, os vereadores (comum.mandato pelo cargo; se nenhum cargo é de
mandato, os eleitos de 2024 pelo nome, TSE).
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

from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, so_letras

EMPRESAS = ("workstation",)
CAMINHO = "/transparencia/gestao-de-pessoal/folha-salarial-servidores/"


class Sessao:
    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 90):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None, referer: str = "") -> str:
        h = {"User-Agent": UA} | ({"Referer": referer} if referer else {})
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    return f"https://{u.netloc}"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s) -> float | None:
    s = str(s or "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def anos(pagina: str) -> list[str]:
    m = re.search(r"<select[^>]*name=\"post_exercicio_fiscal\".*?</select>", pagina, re.S)
    return re.findall(r"value=\"(\d{4})\"", m.group(0)) if m else []


def meses_do_ano(pagina: str) -> list[str]:
    return sorted(set(re.findall(r"get_mes_folha_salarial=(\d{2})", pagina)), reverse=True)


def linhas_da_folha(pagina: str) -> list[dict]:
    """As linhas da tabela do mês: [{nome, cargo, tipo, bruto, descontos, liquido}]."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        tds = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) < 9:
            continue
        bruto, desc, liq = _num(tds[-3]), _num(tds[-2]), _num(tds[-1])
        if bruto is None and liq is None:
            continue
        out.append({"nome": tds[0], "cargo": tds[1], "tipo": tds[4], "bruto": bruto, "descontos": desc,
                    "liquido": liq})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    s = s or Sessao()
    base = base_do_link(orgao["link"])
    folha = base + CAMINHO
    pagina = s.pedir(folha)
    lista_anos = anos(pagina)
    if not lista_anos:
        raise SemConsulta("o site não tem a Folha Salarial dos Servidores da Workstation")
    camara = orgao["orgao"] == "camara"
    do_orgao = {"vereador"} if camara else {"prefeito", "vice-prefeito"}
    eleitos = {so_letras(n): mandato(c) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
               if mandato(c) in do_orgao}
    hoje = date.today().isoformat()
    out, comps, viu_folha = [], [], False
    for ano in lista_anos[:3]:
        sel = s.pedir(folha + "action/", {"post_exercicio_fiscal": ano}, referer=folha)
        for mes in meses_do_ano(sel):
            if len(comps) >= meses:
                break
            linhas = linhas_da_folha(s.pedir(f"{folha}relatorio/?get_mes_folha_salarial={mes}", referer=folha))
            viu_folha = viu_folha or bool(linhas)
            pelo_cargo = [(mandato(r["cargo"]), r["cargo"], r) for r in linhas if mandato(r["cargo"]) in do_orgao]
            if not pelo_cargo and eleitos:
                pelo_cargo = [(eleitos[so_letras(r["nome"])], f"{r['cargo']} ({eleitos[so_letras(r['nome'])].upper()}"
                               " pelo nome, TSE 2024)", r) for r in linhas if so_letras(r["nome"]) in eleitos]
            comp = f"{ano}-{mes}"
            vistos = set()
            for m, cargo, r in pelo_cargo:
                if (so_letras(r["nome"]), cargo) in vistos:
                    continue
                vistos.add((so_letras(r["nome"]), cargo))
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="workstation", mandato=m,
                    nome=r["nome"], cargo=cargo, competencia=comp, bruto=r["bruto"], liquido=r["liquido"],
                    situacao=r["tipo"], fonte=folha, coletado_em=hoje))
            if pelo_cargo:
                comps.append(comp)
        if len(comps) >= meses:
            break
    if not out:
        raise SemConsulta("a Folha Salarial não tem prefeito, vice nem vereador" if viu_folha else
                          "a Folha Salarial dos Servidores não tem nenhum mês publicado")
    return out, {"consulta": folha, "ultimo_mes": max(comps), "meses_publicados": len(comps),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
