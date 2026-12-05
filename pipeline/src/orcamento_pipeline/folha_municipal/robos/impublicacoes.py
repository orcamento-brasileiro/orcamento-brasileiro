"""Robô do Transparência 131 (impublicacoes.org, "IM - Instituto Municipal - Publicações Oficiais"): sete órgãos na Bahia.

Todos os órgãos ficam no mesmo servidor, separados pelo `id` (ex.: `ba_pm_carinhanha`, `pm_itiuba`,
`ba_cm_serra_preta`). O link do PNTP às vezes aponta para outra tela do mesmo órgão (`chart.php`, `folhapag.php`);
a folha por servidor fica sempre em `folhapag_rh.php?id=...`.

Como a página faz, sem captcha nem login:
- `POST folhapag_rh.php?id=...` com `nm_servidor`, `regime` (-1 = todos), `mes` (1-12) e `ano` devolve a folha do mês
  inteira numa página só (sem paginação): Matrícula, Nome, Dt. Admis., C.Hora, Cargo, Regime, Lotação, Valor Base,
  Provento, Descontos, IRRF/INSS, Líquido. Não há CPF. Mês sem folha volta com a tabela vazia.
- A lista de anos do formulário para em 2024, mas o servidor aceita 2025 e 2026 e responde com a folha.
- Não há filtro por cargo; o de regime muda de órgão para órgão (o prefeito de um está em "Agente Político", o de
  outro pode não estar), então o robô pede o mês inteiro (até ~3 MB) e separa os cargos de mandato aqui.

Só são lidos nome, cargo, regime, provento (bruto) e líquido; matrícula, admissão e lotação são descartadas.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:impublicacoes.org",)
RAIZ = "https://impublicacoes.org/transparencia131"
MESES_VAZIOS = 24  # meses seguidos sem folha antes de desistir (Itiúba parou em junho de 2021)


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com POST de formulário e resposta em texto."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 180):
        super().__init__(pausa, tentativas, tempo)

    def postar(self, url: str, form: dict) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*",
             "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        dados = urllib.parse.urlencode(form).encode()
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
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


def ler_link(link: str) -> str:
    """O endereço da folha por servidor do órgão, a partir do link do PNTP (folhapag_rh.php, folhapag.php, chart.php)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if "impublicacoes.org" not in u.netloc:
        raise SemConsulta(f"link fora do impublicacoes.org: {link}")
    oid = urllib.parse.parse_qs(u.query).get("id", [""])[0].strip()
    if not re.fullmatch(r"[\w-]+", oid):
        raise SemConsulta(f"link sem o id do órgão: {link}")
    return f"{RAIZ}/folhapag_rh.php?id={oid}"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


# As colunas que interessam, pelo nome do cabeçalho (sem acento, maiúsculo). Matrícula, admissão, carga horária,
# lotação e descontos não são lidos.
COLUNAS = {"NOME": "nome", "CARGO": "cargo", "REGIME": "regime", "PROVENTO": "bruto", "LIQUIDO": "liquido"}


def ler_folha(pagina: str) -> list[dict]:
    """As linhas da tabela da folha: {nome, cargo, regime, bruto, liquido} (texto, como na tela)."""
    if 'id="frm_receita"' not in pagina:
        raise SemConsulta("a tela folhapag_rh.php não tem o formulário da folha")
    i = re.search(r"<table[^>]*id=['\"]mt['\"]", pagina)
    corpo = pagina[i.start():] if i else pagina
    pos = None
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S):
        ths = [sem_acento(_texto(c)).rstrip(".:") for c in re.findall(r"<th[^>]*>(.*?)</th>", tr, re.S)]
        if pos is None and "NOME" in ths and "CARGO" in ths:
            pos = {COLUNAS[t]: k for k, t in enumerate(ths) if t in COLUNAS}
            continue
        if pos is None:
            continue
        tds = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) <= max(pos.values()):
            continue   # o quadro de "Detalhes" (rótulo: valor) e linhas vazias
        out.append({k: tds[j] for k, j in pos.items()})
    if pos is None:
        raise SemConsulta("a tela folhapag_rh.php não tem a tabela da folha")
    if set(COLUNAS.values()) - set(pos):
        raise SemConsulta(f"a tabela da folha não tem as colunas {sorted(set(COLUNAS.values()) - set(pos))}")
    return out


def _mandato(ln: dict, orgao: str) -> str | None:
    """Pelo cargo; na Câmara, o agente político com cargo só da Mesa ("PRESIDENTE", "1º SECRETÁRIO") é vereador."""
    m = mandato(ln["cargo"])
    if m:
        return m
    if orgao == "camara" and re.search(r"AGENTE\s+POLITICO", sem_acento(ln["regime"])):
        return "vereador"
    return None


def mensal(folha: list[dict], orgao: str) -> list[tuple[str, dict, list[str]]]:
    """[(mandato, linha, brutos das outras linhas)] dos eleitos do mês, uma linha por pessoa e cargo.

    A folha do mês não separa o 13º: em junho/julho e dezembro a mesma pessoa vem duas vezes (ex.: 19.416,54 com
    líquido 14.269,37 e 9.708,27 com líquido 9.708,27, a 1ª parcela; ou 22.500,00 com líquido 16.531,31 e 22.500,00
    com líquido 10.561,49, a 2ª parcela já sem o adiantamento). Fica a de maior líquido, que é o salário do mês; o
    bruto das outras vai anotado. Linhas repetidas iguais contam uma vez."""
    grupos: dict[tuple, list[dict]] = {}
    mandatos = {}
    for ln in folha:
        m = _mandato(ln, orgao)
        if not m:
            continue
        k = (ln["nome"], ln["cargo"])
        mandatos[k] = m
        g = grupos.setdefault(k, [])
        if ln not in g:
            g.append(ln)
    out = []
    for k, g in grupos.items():
        g = sorted(g, key=lambda x: (_num(x["liquido"]) or 0, _num(x["bruto"]) or 0), reverse=True)
        out.append((mandatos[k], g[0], [x["bruto"] for x in g[1:]]))
    return out


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, sessao: Sessao | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = ler_link(orgao["link"])
    s = sessao or Sessao()
    hoje = hoje or date.today()
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS:
            break
        st, pag = s.postar(url, {"nm_servidor": "", "regime": "-1", "mes": str(mes), "ano": str(ano)})
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        folha = ler_folha(pag)
        if not folha:
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        for m, ln, outras in mensal(folha, orgao.get("orgao", "")):
            cargos.add(ln["cargo"])
            situacao = ln["regime"]
            if outras:
                situacao += " (fora: outro pagamento no mês, provável 13º, bruto " + " e ".join(outras) + ")"
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="impublicacoes",
                mandato=m, nome=ln["nome"], cargo=ln["cargo"], competencia=f"{ano}-{mes:02d}",
                bruto=_num(ln["bruto"]), liquido=_num(ln["liquido"]), situacao=situacao, fonte=url,
                coletado_em=date.today().isoformat()))
    if not publicados:
        raise SemConsulta(f"nenhuma folha publicada nos últimos {MESES_VAZIOS} meses ({url})")
    resumo = {"consulta": url, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
