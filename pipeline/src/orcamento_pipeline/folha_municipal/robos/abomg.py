"""Robô do portal da ABO-MG (o "ConectBR" do levantamento): transparencia.<cidade>.mg.gov.br/FolhaPagamento.

Portal ASP.NET MVC ("Desenvolvido por ABO-MG") de prefeituras e Câmaras de MG. Só responde em http (o https não
completa a conexão). Sem captcha nem login. A página /FolhaPagamento ("Folha Detalhada") tem o formulário `formDados`
e a lista vem por `POST /FolhaPagamento/IndexLista` com:
- NUM_EXERCICIO (ano), MES_REFERENCIA ("01".."12"; vazio = o ano todo), RESULTADO_PAGINA (até 2000), PAGINA_ATUAL;
- IND_TIPO_PAGAMENTO (o código de "Mensal") e COD_IND_SGL_CARGO (o código de "Agente político"), lidos dos
  `<select>` da página (os códigos mudam de um site para outro).
A lista traz Favorecido (nome), Matrícula, Mês/Ano, Tipo do Pagamento, Tipo de Cargo, Cargo, Situação e o Valor
Líquido, e cada nome é um link para `/FolhaPagamento/ContraCheque/<código>`, cuja página traz TOTAL DE VENCIMENTOS
(o bruto), TOTAL DE DESCONTOS e LÍQUIDO A RECEBER. O código do contracheque embute o CPF: o robô abre o link e não o
guarda; do contracheque só lê os três totais.

Na prefeitura ficam prefeito e vice (comum.mandato); na Câmara, os agentes políticos são os vereadores (o cargo
pode ser "PRESIDENTE").
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, so_letras

EMPRESAS = ("abomg",)


class Sessao:
    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0

    def pedir(self, url: str, form: dict | None = None) -> str:
        h = {"User-Agent": UA}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h |= {"Content-Type": "application/x-www-form-urlencoded", "X-Requested-With": "XMLHttpRequest"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
                                            timeout=self.tempo) as r:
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
    return "http://" + urllib.parse.urlsplit(link.strip()).netloc


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s) -> float | None:
    s = str(s or "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    i = pagina.find("formDados")
    m = re.search(rf"<select[^>]*name=\"{campo}\"[^>]*>(.*?)</select>", pagina[i:] if i >= 0 else pagina, re.S)
    return [(v, _texto(t)) for v, t in re.findall(r"value=\"([^\"]*)\"[^>]*>([^<]*)", m.group(1))] if m else []


def _codigo(pagina: str, campo: str, nome: str) -> str | None:
    return next((v for v, t in opcoes(pagina, campo) if so_letras(t).startswith(nome) and v), None)


def linhas_da_lista(resposta: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", resposta, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        link = re.search(r"href=\"(/FolhaPagamento/ContraCheque/[^\"]+)\"", tr)
        if len(tds) < 9 or not link:
            continue
        comp = re.search(r"(\d{1,2})\s*/\s*(\d{4})", _texto(tds[2]))
        if not comp:
            continue
        out.append({"nome": _texto(tds[0]), "competencia": f"{comp.group(2)}-{int(comp.group(1)):02d}",
                    "tipo": _texto(tds[3]), "cargo": _texto(tds[5]), "situacao": _texto(tds[6]),
                    "liquido": _num(_texto(tds[-1])), "contracheque": link.group(1)})
    return out


def totais(contracheque: str) -> tuple[float | None, float | None, float | None]:
    """(bruto, descontos, líquido) do contracheque: os três valores que vêm depois dos rótulos."""
    t = re.sub(r"\s*\|[\s|]*", "|", "|" + re.sub(r"<[^>]+>", "|", html.unescape(contracheque)))
    m = re.search(r"TOTAL DE VENCIMENTOS\|TOTAL DE DESCONTOS\|L[ÍI]QUIDO A RECEBER\|R\$\s*([\d.,-]+)\|R\$\s*([\d.,-]+)\|"
                  r"R\$\s*([\d.,-]+)", t)
    return (_num(m.group(1)), _num(m.group(2)), _num(m.group(3))) if m else (None, None, None)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    s = s or Sessao()
    base = base_do_link(orgao["link"])
    pagina = s.pedir(base + "/FolhaPagamento")
    if "FolhaPagamento/IndexLista" not in pagina:
        raise SemConsulta("o site não tem a Folha Detalhada da ABO-MG (/FolhaPagamento/IndexLista)")
    mensal = _codigo(pagina, "IND_TIPO_PAGAMENTO", "MENSAL")
    politico = _codigo(pagina, "COD_IND_SGL_CARGO", "AGENTE POL")
    anos = [v for v, _ in opcoes(pagina, "NUM_EXERCICIO") if v.isdigit()][:3]
    camara = orgao["orgao"] == "camara"
    hoje = date.today().isoformat()
    achados: list[dict] = []
    for ano in anos:
        form = {"PAGINA_ATUAL": "1", "PALAVRA_CHAVE": "", "DSC_CARGO": "", "MES_REFERENCIA": "", "NUM_EXERCICIO": ano,
                "IND_CESSAO": "", "IND_TIPO_PAGAMENTO": mensal or "", "COD_IND_SGL_CARGO": politico or "",
                "IND_SITUACAO_SERVIDOR": "", "RESULTADO_PAGINA": "2000"}
        resposta = s.pedir(base + "/FolhaPagamento/IndexLista", form)
        if "Favorecido" not in resposta:   # numa coleta o servidor devolveu uma vez a lista vazia: pede de novo
            time.sleep(3)
            resposta = s.pedir(base + "/FolhaPagamento/IndexLista", form)
        for r in linhas_da_lista(resposta):
            if mensal is None and not so_letras(r["tipo"]).startswith("MENSAL"):
                continue
            m = mandato(r["cargo"])
            if camara:
                presidente = politico and re.search(r"PRESIDENTE|SECRETARI[OA] DA MESA", so_letras(r["cargo"]))
                m = "vereador" if m == "vereador" or presidente else None
            elif m not in ("prefeito", "vice-prefeito"):
                m = None
            if m:
                achados.append(r | {"mandato": m})
        if len({r["competencia"] for r in achados}) >= meses:
            break
    if not achados:
        raise SemConsulta("a Folha Detalhada não tem prefeito, vice nem vereador nos agentes políticos")
    comps = sorted({r["competencia"] for r in achados}, reverse=True)[:meses]
    out, vistos = [], set()
    for r in achados:
        chave = (r["competencia"], so_letras(r["nome"]), r["cargo"])
        if r["competencia"] not in comps or chave in vistos:
            continue
        vistos.add(chave)
        bruto, _, liquido = totais(s.pedir(base + r["contracheque"]))
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="abomg", mandato=r["mandato"], nome=r["nome"], cargo=r["cargo"],
            competencia=r["competencia"], bruto=bruto, liquido=liquido if liquido is not None else r["liquido"],
            situacao=r["situacao"], fonte=base + "/FolhaPagamento", coletado_em=hoje))
    return out, {"consulta": base + "/FolhaPagamento", "ultimo_mes": comps[0], "meses_publicados": len(comps),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
