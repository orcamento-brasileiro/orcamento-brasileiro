"""Robô dos sites da Digitaliza Tecnologia em MG (o "servicosaocidadao" do levantamento): <site>/transparencia/folhas-de-pagamento.

Sites Laravel de prefeituras e Câmaras do Vale do Jequitinhonha e do Mucuri, atrás do Cloudflare (que só serve a
página: o Python comum recebe 200, sem desafio). A folha segue o leiaute FLPGO do SICOM (TCE-MG):
- `/transparencia/folhas-de-pagamento/filtradas?sglCargo=APO` lista as folhas dos agentes políticos, uma linha por mês
  (Competência = ano, Mês = nome do mês) com o link `detalhes?sglCargo=APO&IDE_FLPGO_id=N&ano=AAAA`; sem `sglCargo`
  são todas as pessoas;
- a página `detalhes` monta uma DataTables cuja fonte (`"ajax": "…/detalhes/get-detalhes?_params…"`) devolve
  `{"recordsTotal", "data": [...]}` com nome, dscCargo, indTipoPagamento ("Mensal.", "Décimo Terceiro."),
  vlrRemuneracaoBruta e vlrRemuneracaoLiquida.
Sem captcha nem login. ATENÇÃO: o JSON traz o CPF inteiro de cada pessoa; o robô lê só nome, matrícula, cargo, tipo
e valores. Alguns sites mostram "Nome não encontrado" no lugar do nome (Caraí, Poté): a linha fica com a matrícula
("(sem nome no portal, matrícula 123)") e as pessoas se separam pela matrícula. Em Caraí o filtro APO não filtra:
o robô confere o sglCargo de cada linha.

O robô fica com a folha "Mensal." (o 13º sai como outra linha no mesmo mês). Na prefeitura, prefeito e vice; na
Câmara, os vereadores: lá todo agente político é vereador, então "VICE PRESIDENTE DA CAMARA" também conta. O que
falta na lista APO vem da lista sem filtro: na Câmara, se não veio vereador nenhum; na prefeitura, o prefeito ou o
vice que não veio (o vice de Novo Oriente de Minas está cadastrado como efetivo).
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

from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, so_letras

EMPRESAS = ("digitaliza",)
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
CAMINHO = "/transparencia/folhas-de-pagamento/filtradas"


class Sessao:
    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0

    def pedir(self, url: str, ajax: bool = False) -> str:
        h = {"User-Agent": UA}
        if ajax:
            h |= {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=self.tempo) as r:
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


def folhas(pagina: str) -> list[tuple[str, str]]:
    """[(AAAA-MM, link do detalhe)] da lista de folhas, na ordem da página (a mais nova primeiro)."""
    out = []
    for ano, mes, link in re.findall(r"<td>\s*(\d{4})\s*</td>\s*<td>\s*([^<]+?)\s*</td>\s*<td[^>]*>\s*<a[^>]*"
                                     r"href=\"([^\"]*detalhes\?[^\"]*)\"", pagina):
        m = MESES.get(so_letras(mes))
        if m:
            out.append((f"{ano}-{m:02d}", html.unescape(link)))
    return out


def fonte_dos_dados(pagina: str) -> str | None:
    m = re.search(r"\"ajax\"\s*:\s*\"([^\"]+)\"", pagina)
    return html.unescape(m.group(1)) if m else None


def registros(s: Sessao, detalhe: str) -> list[dict]:
    aj = fonte_dos_dados(s.pedir(detalhe))
    if not aj:
        return []
    j = json.loads(s.pedir(aj, ajax=True))
    dados = j.get("data") or []
    total = int(j.get("recordsFiltered") or j.get("recordsTotal") or len(dados))
    while len(dados) < total:   # a fonte costuma mandar tudo de uma vez; se paginar, pede o resto
        sep = "&" if "?" in aj else "?"
        mais = json.loads(s.pedir(f"{aj}{sep}start={len(dados)}&length=500", ajax=True)).get("data") or []
        if not mais:
            break
        dados += mais
    # Só o que o robô usa: o CPF que vem no JSON fica para trás aqui.
    out = []
    for r in dados:
        nome = str(r.get("nome") or "").strip()
        mat = str(r.get("codMatriculaPessoa") or r.get("codVinculoPessoa") or "").strip()
        if not nome or nome.upper().startswith("NOME NAO") or so_letras(nome).startswith("NOME NAO"):
            nome = f"(sem nome no portal, matrícula {mat})" if mat else "(sem nome no portal)"
        out.append({"nome": nome, "chave": mat or so_letras(nome), "sgl": str(r.get("sglCargo") or "").strip(),
                    "cargo": str(r.get("dscCargo") or "").strip(), "tipo": str(r.get("indTipoPagamento") or "").strip(),
                    "bruto": r.get("vlrRemuneracaoBruta"), "liquido": r.get("vlrRemuneracaoLiquida")})
    return out


def _mandato(orgao: str, cargo: str, nome: str, apo: bool, vereadores: set[str]) -> str | None:
    m = mandato(cargo)
    if orgao == "camara":
        if m == "vereador":
            return m
        if apo and re.search(r"PRESIDENTE|SECRETARI[OA] DA MESA", so_letras(cargo)) or so_letras(nome) in vereadores:
            return "vereador"
        return None
    return m if m in ("prefeito", "vice-prefeito") else None


def _num(v) -> float | None:
    try:
        return round(float(v), 2) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _passar(s: Sessao, orgao: dict, base: str, filtro: str, meses: int, vereadores: set[str],
            so: set[str] | None = None) -> tuple[list[Linha], bool]:
    """Uma passada pela lista de folhas (com ou sem o filtro APO). `so`: só esses mandatos. Devolve (linhas, achou)."""
    lista = folhas(s.pedir(base + CAMINHO + filtro))
    if not lista:
        return [], False
    apo, hoje = bool(filtro), date.today().isoformat()
    comps: list[str] = []
    out = []
    for comp, detalhe in lista:
        if comp not in comps and len(comps) >= meses:
            break   # (mais de uma folha no mesmo mês: junta as linhas mensais)
        melhores: dict[str, tuple[str, str, dict]] = {}
        for r in registros(s, detalhe):
            if not r["tipo"].upper().startswith("MENSAL"):
                continue
            m = _mandato(orgao["orgao"], r["cargo"], r["nome"], apo and r["sgl"] in ("", "APO"), vereadores)
            if not m or (so and m not in so):
                continue
            k = r["chave"]
            if k not in melhores or (_num(r["bruto"]) or 0) > (_num(melhores[k][2]["bruto"]) or 0):
                melhores[k] = (m, r["cargo"], r)
        if melhores and comp not in comps:
            comps.append(comp)
        for m, cargo, r in melhores.values():
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="digitaliza", mandato=m,
                nome=r["nome"], cargo=cargo, competencia=comp, bruto=_num(r["bruto"]),
                liquido=_num(r["liquido"]), situacao=r["tipo"].rstrip("."), fonte=base + CAMINHO + filtro,
                coletado_em=hoje))
        if not melhores and not comps and len([c for c, _ in lista if c >= comp]) >= 3:
            break   # as três folhas mais novas não têm ninguém do mandato
    return out, True


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    s = s or Sessao()
    base = base_do_link(orgao["link"])
    camara = orgao["orgao"] == "camara"
    vereadores = ({so_letras(n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) == "vereador"}
                  if camara else set())
    out, achou = _passar(s, orgao, base, "?sglCargo=APO", meses, vereadores)
    consulta = base + CAMINHO + "?sglCargo=APO"
    # O que faltou na lista dos agentes políticos vem da lista completa: na Câmara, se não veio vereador nenhum; na
    # prefeitura, o prefeito ou o vice que não veio (o vice de Novo Oriente de Minas está como efetivo, CEF).
    faltam = (set() if out else {"vereador"}) if camara else {"prefeito", "vice-prefeito"} - {x.mandato for x in out}
    if faltam:
        mais, achou2 = _passar(s, orgao, base, "", meses, vereadores, so=faltam)
        if mais and not out:
            consulta = base + CAMINHO
        out += mais
        achou = achou or achou2
    if out:
        comps = sorted({x.competencia for x in out}, reverse=True)[:meses]
        out = [x for x in out if x.competencia in comps]
        return out, {"consulta": consulta, "ultimo_mes": comps[0], "meses_publicados": len(comps),
                     "cargos": "; ".join(sorted({x.cargo for x in out}))}
    if not achou:
        raise SemConsulta("o site não tem a lista de folhas de pagamento da Digitaliza (folhas-de-pagamento/filtradas)")
    raise SemConsulta("as folhas publicadas não têm prefeito, vice nem vereador")
