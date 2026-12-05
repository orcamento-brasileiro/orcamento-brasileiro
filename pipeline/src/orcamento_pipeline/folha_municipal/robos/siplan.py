"""Robô da Siplan (portal "publicacao.siplanweb.com.br"): prefeituras e Câmaras de Minas Gerais, cada uma no
seu endereço (pm-<cidade>.publicacao.siplanweb.com.br para a prefeitura, cm-<cidade>... para a Câmara).

Como a página faz, sem login e sem captcha na consulta:
1. `GET /pessoal/servidores` abre a sessão (cookie) e traz o token CSRF (`<meta name="csrf-token">`) e a lista dos
   exercícios (anos). A página roda um reCAPTCHA invisível ao abrir, mas a consulta não depende dele.
2. `POST /pessoal/servidores/combo-funcao` {ano} lista as funções (cargos) do ano; `combo-tipo-calc` lista os tipos de
   folha ("Folha Pagamento", "13º Salário", "Rescisão"...).
3. `POST /pessoal/servidores/grid-pessoal` {exercicio, mes: "" (o ano todo), funcao, tipoCalc, start, length} traz as
   linhas, paginadas (DataTables): nome, função, mês, total de vencimentos (bruto), valor a receber (líquido).
4. O grid às vezes erra o desconto num mês fora do padrão (ex.: Aracitaba, prefeito, 06/2026: o grid dá
   líquido 26.615,19 e o detalhamento, 20.402,07). Por isso, quando o bruto de alguém foge do valor mais comum
   dele, o robô abre `GET /pessoal/servidores/detalhamentos/{contrato}?exercicio=&mes=` e usa os totais de lá.

Só as funções de mandato (prefeito, vice, vereador) são pedidas, uma de cada vez, e só a folha mensal
("Folha Pagamento"), para não misturar 13º e rescisão no mesmo mês.
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("siplan",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
HOST = re.compile(r"([a-z0-9-]+\.publicacao\.siplanweb\.com\.br)", re.I)
PAGINA = "/pessoal/servidores"
DETALHE = "https://{host}/pessoal/servidores/detalhamentos/{seq}?exercicio={ano}&mes={mes}"
POR_PAGINA = 100
ANOS_NO_MAXIMO = 3   # 12 meses cabem em 2 exercícios; o 3º cobre um ano que ainda não publicou nada
DETALHES_NO_MAXIMO = 40   # meses fora do padrão conferidos no detalhamento, por órgão

# Na Câmara, a Mesa Diretora é de vereadores: "VICE-PRESIDENTE DA CÂMARA" e "PRESIDENTE SUBSTITUTO" não começam
# pelo nome do mandato e o comum.mandato não os reconhece (sugestão: levar a regra para o comum, valendo para todos).
_VICE_PRESIDENTE = re.compile(r"^\s*VICE[\s\-_.]*PRESIDENTE\s+(DA\s+)?CAMARA\b")
# Na Câmara, "AGENTE POLITICO" como função também é vereador (São Sebastião do Rio Verde).
_AGENTE_POLITICO = re.compile(r"^\s*AGENTE\s+POLITICO\s*$")
_MESA = re.compile(r"^\s*(VICE[\s\-_.]*)?PRESIDENTE\b(?!.*(COMISS|LICITA|CONSELHO|PREGO|ASSOCIA|SINDIC|FUNDA|INSTITU))")
_FOLHA_MENSAL = re.compile(r"^\s*FOLHA\s+(DE\s+)?PAGAMENTO\s*$|^\s*FOLHA\s+MENSAL\s*$|^\s*MENSAL\s*$")


def mandato_siplan(cargo: str, camara: bool = False) -> str | None:
    m = mandato(cargo)
    if m:
        return m
    c = sem_acento(cargo)
    if _VICE_PRESIDENTE.search(c) or (camara and (_MESA.search(c) or _AGENTE_POLITICO.search(c))):
        return "vereador"
    return None


class Sessao(Http):
    """O Http do comum com cookies (a Siplan guarda a instituição e o token CSRF na sessão)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abrir(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


class Siplan:
    def __init__(self, host: str, http: Http | None = None):
        self.host, self.base = host, f"https://{host}"
        self.http = http or Sessao(pausa=0.6)
        self.token, self.anos, self.atualizado = None, [], ""

    def abrir(self) -> None:
        st, corpo = self.http.chamar(self.base + PAGINA, cabecalhos={"Accept": "text/html"})
        html = corpo.decode("utf-8", "replace")
        if st == 404 or (st < 400 and "grid-pessoal" not in html):
            raise SemConsulta(f"{self.host}: sem a consulta de servidores ({PAGINA}, {st})")
        if st >= 400:
            raise ConnectionError(f"{self.host}{PAGINA}: {st}")
        m = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
        if not m:
            raise ConnectionError(f"{self.host}: página sem token CSRF")
        self.token = m.group(1)
        sel = re.search(r'id="exercicio".*?</select>', html, re.S)
        self.anos = sorted({int(a) for a in re.findall(r'value="(\d{4})"', sel.group(0))}, reverse=True) if sel else []
        a = re.search(r"Atualizadas em:\s*<strong[^>]*>\s*([\d/]+)", html)
        self.atualizado = a.group(1) if a else ""

    def post(self, caminho: str, corpo: dict):
        h = {"X-CSRF-TOKEN": self.token or "", "X-Requested-With": "XMLHttpRequest", "Referer": self.base + PAGINA}
        st, dados = self.http.chamar(self.base + caminho, corpo, h)
        if st >= 400:
            raise ConnectionError(f"{self.host}{caminho}: {st} {dados[:150]!r}")
        r = json.loads(dados or b"null")
        if isinstance(r, dict) and r.get("success") is False:
            raise ConnectionError(f"{self.host}{caminho}: {str(r.get('message') or r.get('error'))[:150]}")
        return r

    def combo(self, nome: str, ano: int) -> dict[str, str]:
        r = self.post(f"{PAGINA}/combo-{nome}", {"ano": str(ano), "mes": ""})
        reg = (r or {}).get("registros") or {}
        return {str(k): str(v) for k, v in reg.items()} if isinstance(reg, dict) else {}

    def detalhe(self, seq: str, ano: int, mes: int, tipo_calc: str) -> tuple[float | None, float | None] | None:
        """(bruto, líquido) do detalhamento de um mês; None se a página não tiver os totais."""
        url = f"{self.base}{PAGINA}/detalhamentos/{seq}?exercicio={ano}&mes={mes}" + (
            f"&tipoCalc={tipo_calc}" if tipo_calc else "")
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        if st >= 400:
            return None
        return ler_detalhe(corpo.decode("utf-8", "replace"))

    def linhas(self, ano: int, funcao: str, tipo_calc: str, tipo_contrato: str = "") -> list[dict]:
        out, inicio = [], 0
        while True:
            r = self.post(f"{PAGINA}/grid-pessoal", {
                "start": inicio, "length": POR_PAGINA, "exercicio": str(ano), "mes": "", "funcao": funcao,
                "tipoCalc": tipo_calc, "tipoContrato": tipo_contrato, "remuneracaoInicio": "", "remuneracaoFim": "",
                "order": [{"column": 0, "dir": "asc"}], "columns": [{"data": "mes"}]}) or {}
            rows = r.get("rows") or []
            out += rows
            inicio += len(rows)
            if not rows or inicio >= int(r.get("recordsFiltered") or r.get("recordsTotal") or 0):
                return out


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


def ler_detalhe(html: str) -> tuple[float | None, float | None] | None:
    t = re.search(r"Totais:\s*</td>\s*<td[^>]*>\s*(?:<strong>)?\s*([\d.,]+)", html)
    liq = re.search(r"L[ií]quido:\s*</td>\s*<td[^>]*>\s*(?:<strong>)?\s*([\d.,]+)", html)
    if not t or not liq:
        return None
    return _num(t.group(1)), _num(liq.group(1))


def ler_link(link: str) -> str:
    m = HOST.search(link or "")
    if not m:
        raise SemConsulta(f"link sem endereço da Siplan: {link}")
    return m.group(1).lower()


def _folha_mensal(tipos: dict[str, str]) -> str:
    """O código da folha mensal; "" (sem filtro) se o portal não tiver uma com esse nome."""
    for cod, nome in tipos.items():
        if _FOLHA_MENSAL.search(sem_acento(nome)):
            return cod
    return ""


def coletar(orgao: dict, meses: int, s: Siplan | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Siplan(ler_link(orgao["link"]))  # um cliente por órgão: cada um com sua sessão e sua pausa
    s.abrir()
    hoje, camara = date.today(), orgao.get("orgao") == "camara"
    anos = [a for a in s.anos if a <= hoje.year][:ANOS_NO_MAXIMO] or [hoje.year]
    brutas: dict[tuple, dict] = {}   # (ano, mês, contrato, função) -> linha do portal
    cargos, algum_funcao, tipos = set(), False, {}
    for ano in anos:
        funcoes = s.combo("funcao", ano)
        algum_funcao |= bool(funcoes)
        eleitos = [f for f in funcoes if mandato_siplan(f, camara)]
        if eleitos:
            tipo = tipos[ano] = _folha_mensal(s.combo("tipo-calc", ano))
            # O portal apaga o espaço do fim do filtro ("Vereador " vira "Vereador") e aí não acha ninguém.
            # Essas funções vêm pelo vínculo "Agente Político" (só os de mandato ficam); sem ele, pela folha toda.
            com_espaco = {f for f in eleitos if f != f.strip()}
            pedidos = [(f, f, "") for f in eleitos if f not in com_espaco]
            if com_espaco:
                agente = next((c for c, n in s.combo("tipo-contrato", ano).items()
                               if re.search(r"AGENTE\s+POLITICO", sem_acento(n))), "")
                pedidos.append((None, "", agente))
            for pedida, filtro, contrato in pedidos:
                for r in s.linhas(ano, filtro, tipo, contrato):
                    f = pedida if pedida is not None else r.get("nom_funcao")
                    if f not in eleitos:
                        continue
                    mes = int(r.get("mes") or 0)
                    if not 1 <= mes <= 12:
                        continue
                    outra_folha = re.search(r"13|RESCIS|ADIANT|FERIAS|COMPLEMENT", sem_acento(r.get("tipo_calc") or ""))
                    if not tipo and outra_folha:
                        continue
                    cargos.add(f.strip())
                    brutas[(ano, mes, r.get("codi_contr_sequ") or r.get("codi_contr"), f)] = r
        if len({(a, m) for a, m, *_ in brutas}) >= meses:
            break
    if not algum_funcao:
        raise SemConsulta(f"{s.host}: a consulta de servidores não tem ninguém em {', '.join(map(str, anos))}")
    todos_meses = sorted({(a, m) for a, m, *_ in brutas}, reverse=True)[:meses]
    resumo = {"consulta": f"{s.host}{PAGINA}", "meses_publicados": len(todos_meses),
              "ultimo_mes": f"{todos_meses[0][0]}-{todos_meses[0][1]:02d}" if todos_meses else "",
              "cargos": "; ".join(sorted(cargos))}
    validos = set(todos_meses)
    # O valor mais comum de cada pessoa; os meses fora dele são conferidos no detalhamento (ver o item 4 no topo).
    habitual: dict[tuple, Counter] = {}
    for (ano, mes, seq, funcao), r in brutas.items():
        if (ano, mes) in validos:
            habitual.setdefault((seq, funcao), Counter())[str(r.get("tot_venc"))] += 1
    def fora_do_padrao(k, r) -> bool:   # empate (ex.: só 2 meses, cada um com um valor) não conta
        c = habitual[(k[2], k[3])]
        return c[str(r.get("tot_venc"))] < c.most_common(1)[0][1]

    conferir = sorted(((k, r) for k, r in brutas.items() if k[:2] in validos and k[2] and fora_do_padrao(k, r)),
                      key=lambda x: (x[0][0], x[0][1]), reverse=True)[:DETALHES_NO_MAXIMO]
    for (ano, mes, seq, _), r in conferir:
        d = s.detalhe(seq, ano, mes, tipos.get(ano, ""))
        if d and d[0] is not None:
            r["tot_venc"], r["val_a_receber"] = d[0], d[1]
    out = []
    for (ano, mes, seq, funcao), r in sorted(brutas.items(), key=lambda x: (x[0][0], x[0][1], str(x[0][2]))):
        if (ano, mes) not in validos:
            continue
        cargo = str(r.get("nom_funcao") or funcao).strip()
        situacao = str(r.get("tipo_vinculo") or "").strip()
        if r.get("data_demis_contr"):
            situacao = (situacao + "; " if situacao else "") + f"desligado em {r['data_demis_contr']}"
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
            municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="siplan",
            mandato=mandato_siplan(cargo, camara) or mandato_siplan(funcao, camara),
            nome=str(r.get("nom_pes") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
            bruto=_num(r.get("tot_venc")), liquido=_num(r.get("val_a_receber")), situacao=situacao,
            fonte=DETALHE.format(host=s.host, seq=seq, ano=ano, mes=mes), coletado_em=hoje.isoformat()))
    return out, resumo
