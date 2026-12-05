"""Robô do portaldatransparencia.inf.br (Net Use Sistemas, Recife): prefeituras e Câmaras de PE e AL.

Todos os órgãos ficam no mesmo servidor, cada um na sua pasta (`/inhapi/transparencia/`, `/manaricm/transparencia/`).
O portal é PHP com formulários simples (POST, sem captcha, sem login, sem cookie). Há duas telas de folha:

- **Nova** (`index.php?link=39` → POST `link=40`, campos `cargosfp`, `mesfp`, `anosfp`, `tipofolhafp`): um cartão por
  pessoa com nome, vínculo, lotação, cargo, "Vantagem" (bruto), "Descontos" e "Liquido". O GET de `link=40` diz o
  último mês publicado ("Última Atualização Mês: 10 Ano: 2026").
- **Antiga** (`index.php?link=36` → POST `link=35`, campos `cargossr`, `anosr`, `messr`): só a lista de servidores
  (nome, vínculo, lotação, cargo, matrícula); o valor está no botão "detalhes" de cada linha, um POST a `link=44`
  com os campos escondidos da linha. Em Inhapi (AL) a tela nova responde com erro de SQL e só a antiga funciona.

O cargo se escolhe por código numa lista; o robô pede só os códigos cujo nome é de mandato (comum.mandato), um a um.
Em Altinho os nomes de cargo vêm com um número da secretaria na frente ("01 PREFEITO").

CPF: as duas telas mascaram o CPF na tela, mas o campo escondido `cpf` dos formulários traz o CPF inteiro. Na tela
nova o robô não lê esse campo. Na antiga o botão "detalhes" só funciona com ele: o robô devolve ao portal os campos
escondidos da linha, como o próprio botão faz, sem guardar, imprimir ou gravar o CPF.

Alguns órgãos têm o mesmo portal da Net Use num domínio próprio, na raiz do site (`DOMINIOS_PROPRIOS`): a Câmara do
Cabo de Santo Agostinho (transparencia.cabodesantoagostinho.pe.leg.br).
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:portaldatransparencia.inf.br",)
RAIZ = "https://portaldatransparencia.inf.br"
MESES_VAZIOS = 24   # meses seguidos sem eleitos antes de desistir (Inhapi parou em fev/2026)


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) para formulários e páginas HTML."""

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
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
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")   # só o endereço: o corpo do POST pode ter o CPF


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _num(s: str) -> float | None:
    """'20.800,00' (tela nova) ou '24000.00' (detalhe da antiga)."""
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})*(,\d+)?|-?\d+,\d+", s):
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return float(s)
    return None


def _cargo_limpo(cargo: str) -> str:
    """'01 PREFEITO' → 'PREFEITO' (Altinho põe o número da secretaria na frente)."""
    return re.sub(r"^\s*\d{1,3}\s+", "", cargo or "").strip()


def _mandato(cargo: str) -> str | None:
    return mandato(_cargo_limpo(cargo))


# O mesmo sistema da Net Use num domínio do próprio órgão, na raiz do site (achados à mão em 12/2026).
DOMINIOS_PROPRIOS = {"transparencia.cabodesantoagostinho.pe.leg.br"}   # Câmara do Cabo de Santo Agostinho (PE)


def ler_link(link: str) -> str:
    """A pasta do órgão (`/inhapi/transparencia/`) a partir do link do PNTP."""
    u = urllib.parse.urlsplit((link or "").strip())
    if u.netloc in DOMINIOS_PROPRIOS:
        return f"https://{u.netloc}/"
    if not u.netloc.endswith("portaldatransparencia.inf.br"):
        raise SemConsulta(f"link fora do portaldatransparencia.inf.br: {link}")
    m = re.match(r"(/[^/]+/transparencia/)", u.path)
    if not m:
        raise SemConsulta(f"link sem a pasta do órgão: {link}")
    return RAIZ + m.group(1)


def _opcoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*name="' + nome + r'"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    return [(v, _texto(t)) for v, t in re.findall(r'<option\s+value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)]


def _codigos_de_mandato(pagina: str, nome: str) -> list[str]:
    return [v for v, t in _opcoes(pagina, nome) if v and _mandato(t)]


def _anos(pagina: str, nome: str) -> set[int]:
    return {int(v) for v, _ in _opcoes(pagina, nome) if v.isdigit()}


def _ultima_atualizacao(pagina: str) -> tuple[int, int] | None:
    m = re.search(r"Última Atualização\s*Mês:\s*(\d{1,2})\s*Ano:\s*(\d{4})", _texto(pagina))
    return (int(m.group(2)), int(m.group(1))) if m else None


def _cartoes(pagina: str) -> list[dict]:
    """Os cartões da tela nova: {nome, matricula, vinculo, lotacao, cargo, tipo, bruto, descontos, liquido}.
    Só os rótulos da tela; o formulário escondido de cada cartão (com o CPF) é descartado antes de ler."""
    out = []
    for bloco in re.split(r'<div class="panel panel-default"', pagina)[1:]:
        bloco = re.sub(r"<form.*?</form>", "", bloco, flags=re.S)
        campos = {}
        for rotulo, valor in re.findall(r"<strong>([^<]*)</strong>(.*?)</div>", bloco, re.S):
            chave = re.sub(r"[^a-z]", "", _texto(rotulo).lower())
            if chave != "cpf":
                campos[chave] = _texto(valor)
        nome = campos.get("nome", "")
        if not nome:   # a resposta sem ninguém traz um cartão vazio
            continue
        out.append({"nome": nome, "matricula": campos.get("matricula", ""), "vinculo": campos.get("vinculo", ""),
                    "lotacao": campos.get("lotao", ""), "cargo": campos.get("cargo", ""),
                    "tipo": campos.get("tipofolha", ""), "bruto": _num(campos.get("vantagem", "")),
                    "descontos": _num(campos.get("descontos", "")), "liquido": _num(campos.get("liquido", ""))})
    return out


def _linhas_antiga(pagina: str) -> list[dict]:
    """As linhas da lista da tela antiga, com os campos escondidos do botão "detalhes" (`_form`, só em memória)."""
    out = []
    for corpo in re.findall(r"<tr>(.*?)</tr>", pagina, re.S):
        form = re.search(r"<form[^>]*link=44[^>]*>(.*?)</form>", corpo, re.S)
        if not form:
            continue
        tds = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", re.sub(r"<form.*?</form>", "", corpo, flags=re.S),
                                             re.S)]
        if len(tds) < 8:
            continue
        campos = dict(re.findall(r'<input[^>]*name="(\w+)"[^>]*type="hidden"[^>]*value="([^"]*)"', form.group(1)))
        campos |= dict(re.findall(r'<input[^>]*type="hidden"[^>]*name="(\w+)"[^>]*value="([^"]*)"', form.group(1)))
        out.append({"unidade": tds[0], "nome": tds[1], "vinculo": tds[3], "lotacao": tds[4], "cargo": tds[5],
                    "matricula": tds[7], "_form": campos})
    return out


def _detalhe_antiga(pagina: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) do detalhe da tela antiga: soma dos proventos, e proventos menos descontos."""
    i = pagina.find("VENCIMENTOS / PROVENTOS")
    j = pagina.find("DESCONTOS", i)
    if i < 0 or j < 0:
        return None, None

    def soma(trecho: str) -> float:
        total = 0.0
        for corpo in re.findall(r"<tr>(.*?)</tr>", trecho, re.S):
            tds = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
            if len(tds) >= 3 and _num(tds[2]) is not None:
                total += _num(tds[2])
        return round(total, 2)

    proventos = soma(pagina[i:j])
    if not proventos:
        return None, None
    return proventos, round(proventos - soma(pagina[j:]), 2)


# --- as duas telas ---

class TelaNova:
    def __init__(self, base: str, s: Sessao, pagina: str):
        self.base, self.s = base, s
        self.consulta = base + "index.php?link=39"
        self.codigos = _codigos_de_mandato(pagina, "cargosfp")
        self.anos = _anos(pagina, "anosfp")
        st, ult = s.pedir(base + "index.php?link=40")
        self.ultimo = _ultima_atualizacao(ult) if st == 200 else None

    def mes(self, ano: int, mes: int) -> list[dict]:
        out, vistos = [], set()
        for cod in self.codigos:
            st, r = self.s.pedir(self.base + "index.php?link=40", {"cargosfp": cod, "mesfp": str(mes),
                                 "anosfp": str(ano), "tipofolhafp": "0", "nomefp": "", "busca": "Pesquisar"})
            if st != 200 or "Nova consulta" not in r:
                raise ConnectionError(f"{self.base}index.php?link=40: {st} {_texto(r)[-150:]!r}")
            for c in _cartoes(r):
                k = (c["nome"], c["matricula"], c["cargo"])
                if k not in vistos and _mandato(c["cargo"]):
                    vistos.add(k)
                    out.append(c)
        return out


class TelaAntiga:
    def __init__(self, base: str, s: Sessao, pagina: str):
        self.base, self.s = base, s
        self.consulta = base + "index.php?link=36"
        self.codigos = _codigos_de_mandato(pagina, "cargossr")
        self.anos = _anos(pagina, "anosr")
        self.ultimo = None

    def mes(self, ano: int, mes: int) -> list[dict]:
        out, vistos = [], set()
        for cod in self.codigos:
            st, r = self.s.pedir(self.base + "index.php?link=35", {"ung_codigo": "", "cargossr": cod, "anosr": str(ano),
                                 "messr": str(mes), "nomesr": "", "busca": "Pesquisar"})
            if st != 200 or "Nova consulta" not in r:
                raise ConnectionError(f"{self.base}index.php?link=35: {st}")
            for ln in _linhas_antiga(r):
                form = ln.pop("_form")
                k = (ln["nome"], ln["matricula"], ln["cargo"])
                if k in vistos or not _mandato(ln["cargo"]):
                    continue
                vistos.add(k)
                st, d = self.s.pedir(self.base + "index.php?link=44", form | {"button": "detalhes"})
                del form
                if st != 200:
                    raise ConnectionError(f"{self.base}index.php?link=44: {st}")
                ln["bruto"], ln["liquido"] = _detalhe_antiga(d)
                ln["tipo"] = ""
                out.append(ln)
        return out


def abrir(link: str, s: Sessao | None = None):
    """A tela de folha do órgão: a do link do PNTP se for uma das duas; senão a nova (link=39) ou a antiga (link=36)."""
    base = ler_link(link)
    s = s or Sessao()
    caminhos = [link] + [base + f"index.php?link={n}" for n in (39, 36)]
    for url in caminhos:
        st, pag = s.pedir(url)
        if st != 200:
            continue
        if 'name="cargosfp"' in pag and _codigos_de_mandato(pag, "cargosfp"):
            return TelaNova(base, s, pag)
        if 'name="cargossr"' in pag and _codigos_de_mandato(pag, "cargossr"):
            return TelaAntiga(base, s, pag)
    raise SemConsulta("o portal não tem a consulta de remuneração com cargo de prefeito, vice ou vereador")


def _meses_para_tras(ano: int, mes: int):
    while True:
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, tela=None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses com folha. Devolve as linhas e um resumo para o estado."""
    t = tela or abrir(orgao["link"])
    hoje = hoje or date.today()
    inicio = t.ultimo or (hoje.year, hoje.month)
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(*inicio):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS or (t.anos and ano < min(t.anos)):
            break
        if t.anos and ano not in t.anos:
            vazios += 1
            continue
        achados = t.mes(ano, mes)
        if not achados:
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        for ln in achados:
            cargos.add(ln["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="portaltranspinf",
                mandato=_mandato(ln["cargo"]), nome=ln["nome"], cargo=ln["cargo"],
                competencia=f"{ano}-{mes:02d}", bruto=ln["bruto"], liquido=ln["liquido"],
                situacao=ln["vinculo"], fonte=t.consulta, coletado_em=date.today().isoformat()))
    resumo = {"consulta": t.consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
