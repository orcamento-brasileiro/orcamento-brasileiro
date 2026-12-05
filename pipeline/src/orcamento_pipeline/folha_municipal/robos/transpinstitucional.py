"""Robô do portal Transparência Institucional (<câmara>.transparenciainstitucional.com.br, 9 Câmaras do Piauí).

O portal é uma casca: cada página abre um iframe de gestaotransparente.com com o número do órgão. A página
`servidores.php` abre `https://gestaotransparente.com/servidor_cm.php?id=<n>`, que traz a folha do ano inteiro de uma
vez, num `const dataSet = [[...], ...]` (JSON) para o DataTables. As colunas: Folha ("10/2026"; "13/2025" é o 13º),
Nome, Cpf (mascarado), Matrícula, Status, datas, Cargo, lotação, regime, natureza, Tipo de Vínculo, Remuneração
Total, Descontos, Remuneração Líquida e outras. O ano vem de um formulário (`POST ano=2025`); sem ele, o ano corrente.
O robô lê só folha, nome, cargo, status e os valores; o resto (CPF, matrícula, datas) é descartado na leitura.

Não há tipo de folha. A mesma pessoa pode ter mais de uma linha no mês:
  - a mesma linha repetida (quem foi exonerado volta com Status EXONERADO e os mesmos valores): conta uma vez;
  - pagamentos diferentes (a 1ª parcela do 13º sem desconto, um acerto, uma folha refeita): fica o pagamento de
    sempre da pessoa (o bruto que mais se repete nos meses lidos, depois o líquido; empate: o maior bruto, depois o
    primeiro da página). Os outros ficam de fora e são contados no resumo (`consulta`).
A folha "13/AAAA" (13º salário) fica de fora.

gestaotransparente.com responde 503 de vez em quando (o site inteiro, por alguns segundos ou minutos): o robô tenta
de novo com esperas maiores.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("outra:transparenciainstitucional.com.br",)
GESTAO = "https://gestaotransparente.com/servidor_cm.php?id={id}"
ESPERAS = (10, 30, 60, 120)   # segundos entre as tentativas: o servidor fica minutos respondendo 503


class Http:
    """GET/POST de formulário com pausa entre chamadas e várias tentativas (o servidor dá 503 por alguns minutos)."""

    def __init__(self, pausa: float = 1.0, esperas: tuple = ESPERAS, tempo: int = 60):
        self.pausa, self.esperas, self.tempo = pausa, esperas, tempo
        self._ultima = 0.0

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro: object = None
        for i in range(len(self.esperas) + 1):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
                                            timeout=self.tempo) as r:
                    return r.status, _texto(r.read())
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    return e.code, _texto(e.read())
                erro = f"HTTP {e.code}"
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            if i < len(self.esperas):
                time.sleep(self.esperas[i])
        raise ConnectionError(f"{url}: {erro} depois de {len(self.esperas) + 1} tentativas")


def _texto(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def base_do_portal(link: str) -> str:
    m = re.match(r"(https?://[^/]+\.transparenciainstitucional\.com\.br)", (link or "").strip(), re.I)
    if not m:
        raise SemConsulta(f"link fora do portal transparenciainstitucional.com.br: {link}")
    return m.group(1)


def id_do_orgao(pagina: str) -> str | None:
    """O número do órgão no gestaotransparente.com, tirado do iframe da página de servidores."""
    m = re.search(r'gestaotransparente\.com/servidor_cm\.php\?id=(\d+)', pagina)
    return m.group(1) if m else None


def anos_da_pagina(pagina: str) -> list[int]:
    sel = re.search(r'<select name="ano">(.*?)</select>', pagina, re.S)
    return sorted({int(a) for a in re.findall(r'value="(\d{4})"', sel.group(1))}, reverse=True) if sel else []


def ano_escolhido(pagina: str) -> int | None:
    m = re.search(r'<option value="(\d{4})"\s*selected', pagina)
    return int(m.group(1)) if m else None


def linhas_da_pagina(pagina: str) -> list[dict]:
    """As linhas do dataSet, só com o que o robô usa (folha, nome, cargo, status, bruto, líquido).

    CPF, matrícula, datas e o resto são descartados aqui, antes de qualquer outra coisa.
    """
    m = re.search(r"const\s+dataSet\s*=\s*(\[.*?\])\s*;\s*\n", pagina, re.S)
    if not m:
        return []
    cab = [html.unescape(re.sub(r"<[^>]+>", "", t)).strip() for t in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S)]
    pos = {"folha": 0, "nome": 1, "status": 4, "cargo": 7, "bruto": 13, "liquido": 15}
    nomes = {"folha": "Folha", "nome": "Nome", "status": "Status", "cargo": "Cargo",
             "bruto": "Remuneração Total", "liquido": "Remuneração Líquida"}
    for k, n in nomes.items():
        if n in cab:
            pos[k] = cab.index(n)
    out = []
    for r in json.loads(m.group(1)):
        if not isinstance(r, list) or len(r) <= max(pos.values()):
            continue
        out.append({k: str(r[i] if r[i] is not None else "").strip() for k, i in pos.items()})
    return out


def _valor(s: str) -> float | None:
    s = (s or "").strip()
    if not s or s in ("-",):
        return None
    if "," in s:  # "1.234,56"
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _competencia(folha: str) -> str | None:
    """"10/2026" -> "2026-10"; "13/2025" (13º) e o que não for mês -> None."""
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", folha.strip())
    if not m or not 1 <= int(m.group(1)) <= 12:
        return None
    return f"{m.group(2)}-{int(m.group(1)):02d}"


def escolher(brutas: list[dict]) -> tuple[list[dict], int]:
    """Um pagamento por pessoa e mês (ver o cabeçalho). Devolve as linhas escolhidas e quantos pagamentos ficaram fora.

    brutas: linhas dos eleitos, já com "competencia", "bruto" e "liquido" (números), na ordem da página.
    """
    unicas, vistas = [], set()
    for r in brutas:
        k = (r["nome"], r["competencia"], r["cargo"], r["bruto"], r["liquido"])
        if k not in vistas:
            vistas.add(k)
            unicas.append(r)
    freq_b = Counter((r["nome"], r["bruto"]) for r in unicas)
    freq_l = Counter((r["nome"], r["liquido"]) for r in unicas)
    grupos: dict[tuple, list[tuple[int, dict]]] = {}
    for i, r in enumerate(unicas):
        grupos.setdefault((r["nome"], r["competencia"]), []).append((i, r))
    escolhidas, fora = [], 0
    for v in grupos.values():
        i, r = max(v, key=lambda x: (freq_b[(x[1]["nome"], x[1]["bruto"])], freq_l[(x[1]["nome"], x[1]["liquido"])],
                                     x[1]["bruto"] or 0, -x[0]))
        escolhidas.append((i, r))
        fora += len(v) - 1
    return [r for _, r in sorted(escolhidas, key=lambda x: x[0])], fora


def pagina_inteira(pagina: str, ano: int) -> bool:
    """A resposta ao formulário veio completa, com o ano pedido marcado e a tabela inteira?

    Com o site instável chega 200 com a página cortada. A página aberta sem formulário não marca o ano, por isso
    todo ano é pedido pelo formulário.
    """
    return (ano_escolhido(pagina) == ano
            and re.search(r"const\s+dataSet\s*=\s*\[.*?\]\s*;", pagina, re.S) is not None)


def folha_do_ano(http: Http, fonte: str, ano: int, vazia_suspeita: bool = False) -> str:
    """A página da folha de um ano (POST ano=...), pedida de novo enquanto vier cortada.

    vazia_suspeita: o ano corrente sem nenhuma linha é pedido mais uma vez (já veio assim com o site instável).
    """
    for i in range(len(http.esperas) + 1):
        st, pag = http.pedir(fonte, {"ano": str(ano)})
        if st != 200:
            raise ConnectionError(f"{fonte} ano={ano} respondeu {st}")
        if pagina_inteira(pag, ano) and (not vazia_suspeita or i >= 1 or linhas_da_pagina(pag)):
            return pag
        if i < len(http.esperas):
            time.sleep(http.esperas[i])
    raise ConnectionError(f"{fonte} ano={ano}: a página veio cortada (sem o ano marcado ou sem a tabela)")


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    http = http or Http()
    base = base_do_portal(orgao["link"])
    st, pag = http.pedir(base + "/servidores.php")
    if st != 200:
        raise ConnectionError(f"{base}/servidores.php respondeu {st}")
    ident = id_do_orgao(pag)
    if not ident:
        raise SemConsulta(f"{base}/servidores.php não abre a folha do gestaotransparente.com (iframe sem servidor_cm)")
    fonte = GESTAO.format(id=ident)

    # A página sem formulário só serve para a lista dos anos.
    anos = []
    for i in range(len(http.esperas) + 1):
        st, pag = http.pedir(fonte)
        if st != 200:
            raise ConnectionError(f"{fonte} respondeu {st}")
        anos = anos_da_pagina(pag)
        if anos:
            break
        if i < len(http.esperas):
            time.sleep(http.esperas[i])
    if not anos:
        raise ConnectionError(f"{fonte}: a página veio sem a lista dos anos")
    anos = [a for a in anos if a <= date.today().year] or anos

    todas: list[dict] = []
    publicados: set[str] = set()
    lidos = []

    def ler(ano: int, pagina: str) -> None:
        lidos.append(ano)
        for r in linhas_da_pagina(pagina):
            c = _competencia(r["folha"])
            if not c:
                continue
            publicados.add(c)
            if mandato(r["cargo"]):
                todas.append(r | {"competencia": c, "bruto": _valor(r["bruto"]), "liquido": _valor(r["liquido"])})

    # 12 meses cabem em dois anos; um terceiro só se o ano corrente vier vazio.
    for k, ano in enumerate(anos[:3]):
        if len(publicados) >= meses:
            break
        ler(ano, folha_do_ano(http, fonte, ano, vazia_suspeita=(k == 0)))

    if not publicados:
        raise SemConsulta(f"{fonte}: nenhum mês de folha publicado em {', '.join(map(str, lidos))}")
    escolhidos_meses = set(sorted(publicados, reverse=True)[:meses])
    eleitos = [r for r in todas if r["competencia"] in escolhidos_meses]
    eleitos, fora = escolher(eleitos)

    hoje = date.today().isoformat()
    linhas = [Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao["empresa"],
                    mandato=mandato(r["cargo"]), nome=r["nome"], cargo=r["cargo"], competencia=r["competencia"],
                    bruto=r["bruto"], liquido=r["liquido"], situacao=r["status"], fonte=fonte, coletado_em=hoje)
              for r in eleitos]
    consulta = f"servidor_cm.php?id={ident} ano={','.join(map(str, lidos))}"
    if fora:
        consulta += f"; {fora} pagamento(s) a mais no mesmo mês deixado(s) de fora"
    resumo = {"consulta": consulta, "ultimo_mes": max(publicados), "meses_publicados": len(escolhidos_meses),
              "cargos": "; ".join(sorted({r["cargo"] for r in eleitos}))}
    return linhas, resumo
