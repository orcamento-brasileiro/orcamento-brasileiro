"""Robô do portal próprio da Prefeitura de Belém (PA): sistemas.belem.pa.gov.br/folhas/.

A página do PNTP (portaltransparencia.belem.pa.gov.br/servidores/remuneracao-de-servidores/, WordPress) só embute num
iframe a consulta "Informações de Pessoal" (`sistemas.belem.pa.gov.br/folhas/`), sem captcha nem login. O formulário
tem exercício, mês, órgão (GABP, GABVICE, SEMEC...), cargo, lotação e nome, e o jQuery da página chama:
- `POST ?router=Site/DadosComboCargo/` (e ...ComboAno, ...ComboOrgao, ...ComboLotacao) com os filtros: devolve as
  <option> do select (os cargos do exercício: "PREFEITO MUNICIPAL", "VICE-PREFEITO", "SUBPREFEITO"...);
- `POST ?router=Site/DadosTableFolha/` com exercicio, mes, orgao, cargo, lotacao, nome, aba e pagina: devolve a tabela
  em HTML (exercício, mês, órgão, nome, cargo, lotação, tipo de folha, remuneração, retroativos, férias/outros,
  descontos constitucionais, imposto/previdência, outros descontos, valor líquido, admissão, exoneração, carga
  horária) e os links de página `dados(N)`. Mês vazio = o ano todo. Não há CPF na tabela.
O robô pede, por exercício (do atual para trás), só os cargos de mandato do select de cargos, e guarda as linhas da
folha mensal (tipo "FOPAG"; o mês 13 é o 13º salário e fica fora). bruto = remuneração + retroativos + férias/outros;
líquido = "Vlr. Liq" (a conta fecha: bruto − descontos). A Câmara tem site próprio (cmb.pa.gov.br) e não está aqui.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("belem",)
BASE = "https://sistemas.belem.pa.gov.br/folhas/"
MANDATOS = ("prefeito", "vice-prefeito")
FOLHA_MENSAL = "FOPAG"
ANOS_ATRAS = 3      # exercícios seguidos sem prefeito nem vice antes de desistir
PAGINAS_MAX = 20


class Sessao:
    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 120):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0

    def post(self, rota: str, form: dict) -> str:
        url = f"{BASE}?router={rota}"
        h = {"User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "Referer": BASE,
             "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        dados = urllib.parse.urlencode(form).encode()
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def opcoes(trecho: str) -> list[str]:
    return [html.unescape(v).strip() for v in re.findall(r"<option value=[\"']([^\"']+)[\"']", trecho)]


def tabela(pagina: str) -> tuple[list[dict], int]:
    """As linhas da tabela ({título da coluna: texto}) e o número da última página."""
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S)
    cab, out = [], []
    for ln in linhas:
        cels = [_texto(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", ln, re.S)]
        if "<th" in ln:
            cab = cels
        elif cab and len(cels) >= len(cab) and any(cels):
            out.append(dict(zip(cab, cels)))
    paginas = [int(n) for n in re.findall(r"dados\((\d+)\)", pagina)]
    return out, max(paginas, default=1)


def filtro(exercicio: int, cargo: str = "", pagina: int | None = None) -> dict:
    f = {"exercicio": str(exercicio), "mes": "", "orgao": "", "cargo": cargo, "lotacao": "", "nome": ""}
    if pagina is not None:
        f |= {"aba": "", "pagina": str(pagina)}
    return f


def linha(x: dict, orgao: dict, hoje: str) -> Linha | None:
    cargo = x.get("Cargo", "")
    m = mandato(cargo)
    mes = x.get("Mês", "")
    if m not in MANDATOS or x.get("Tipo Folha", "").upper() != FOLHA_MENSAL or not mes.isdigit() or int(mes) > 12:
        return None
    bruto = _num(x.get("Remuneração")) + _num(x.get("Retroativos")) + _num(x.get("Férias/ Outros"))
    return Linha(
        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
        orgao=orgao["orgao"], empresa="belem", mandato=m, nome=x.get("Nome", ""), cargo=cargo,
        competencia=f"{x.get('Exerc.')}-{int(mes):02d}", bruto=round(bruto, 2), liquido=_num(x.get("Vlr. Liq")),
        situacao=" / ".join(v for v in (x.get("Orgão", ""), x.get("Lotação", "")) if v), fonte=BASE, coletado_em=hoje)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta de pessoal de sistemas.belem.pa.gov.br é a folha da Prefeitura")
    s = s or Sessao()
    hoje = hoje or date.today()
    por_mes: dict[str, list[Linha]] = {}
    vazios = 0
    ano = hoje.year
    while vazios < ANOS_ATRAS and len(por_mes) < meses:
        cargos = [c for c in opcoes(s.post("Site/DadosComboCargo/", filtro(ano))) if mandato(c) in MANDATOS]
        achou = False
        for cargo in cargos:
            pagina, ultima = 1, 1
            while pagina <= min(ultima, PAGINAS_MAX):
                regs, ultima = tabela(s.post("Site/DadosTableFolha/", filtro(ano, cargo, pagina)))
                for x in regs:
                    ln = linha(x, orgao, hoje.isoformat())
                    if not ln:
                        continue
                    achou = True
                    doms = por_mes.setdefault(ln.competencia, [])
                    igual = next((o for o in doms if o.nome == ln.nome and o.mandato == ln.mandato), None)
                    if igual:   # duas linhas FOPAG da mesma pessoa no mês: uma linha só, com a soma
                        igual.bruto = round((igual.bruto or 0) + (ln.bruto or 0), 2)
                        igual.liquido = round((igual.liquido or 0) + (ln.liquido or 0), 2)
                    else:
                        doms.append(ln)
                pagina += 1
        vazios = 0 if achou else vazios + 1
        ano -= 1
    publicados = sorted(por_mes, reverse=True)[:meses]
    if not publicados:
        raise SemConsulta("nenhum mês com prefeito ou vice-prefeito na folha mensal")
    out = [ln for c in publicados for ln in por_mes[c]]
    return out, {"consulta": BASE, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
