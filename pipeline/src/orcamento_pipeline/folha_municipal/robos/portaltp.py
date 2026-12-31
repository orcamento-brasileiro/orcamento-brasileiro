"""Robô da PortalTP (EL Produções de Software, <cidade>-<uf>.portaltp.com.br): forte no ES e em MG.

Como o portal publica, sem captcha nem login:
- Cada órgão tem o seu endereço (`alegre-es.portaltp.com.br`, a Câmara com "cm" na frente: `cmiuna-es...`).
- A página "Dados Abertos" (`/api/pessoal/api-servidores.aspx`) documenta a API pública
  `/api/transparencia.asmx/json_servidores?ano=AAAA&mes=M&pagina=N&tamanho=T`: a folha de um mês, uma linha por
  servidor, com nome, cargo, situação e as verbas (`nome_rem01..40` / `valor_rem01..40`, entre elas "Salario Bruto" e
  "Salario Liquido"). O JSON vem dentro de um `<string>` de XML (é um web service ASMX).
- Não há lista dos meses nem filtro por cargo: o robô pede mês a mês, do mais recente para trás, e fica só com os
  cargos de mandato. Mês sem folha publicada volta `[]`.
- O campo `documento` traz o CPF mascarado ("***.800.457-**"); o robô não o lê nem o guarda.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import date

from ..comum import Http, Linha, SemConsulta, anotar_colunas, mandato, ver_colunas

EMPRESAS = ("portaltp",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
API = "https://{host}/api/transparencia.asmx/json_servidores?ano={ano}&mes={mes}&pagina={pagina}&tamanho={tamanho}"
FONTE = "https://{host}/consultas/pessoal/servidores.aspx"
TAMANHO = 1000            # registros por página (a API diz: avance até receber menos que isso)
OLHAR_PARA_TRAS = 24      # quantos meses, a partir do atual, procurar folha publicada
HOST = re.compile(r"([a-z0-9-]+\.portaltp\.com\.br)", re.I)
# Na prefeitura só valem prefeito e vice; na Câmara, só vereador (cada órgão tem a sua linha no orgaos.csv).
MANDATOS = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# O nome da verba do bruto muda de portal para portal: "Salario Bruto" (quase todos), "Total de Vencimentos"
# (Belo Campo-BA). Em Itapé-BA há as duas, e lá "Total de vencimentos" são só as verbas além do salário: "bruto"
# vence quando existe. Os descontos nunca casam ("Total de Descontos").
BRUTO = (r"brut[oa]", r"total\s+(de\s+|dos\s+|das\s+)?(vencimentos|proventos|remunera)")
# Sem nenhum total (Câmaras de Apiacá-ES e Itarana-ES), o bruto é a soma das verbas que não são desconto, total
# nem líquido ("Remuneracao Mensal" + "Auxilio Alimentacao" + ...): em Itarana dá exatamente líquido + descontos.
# Sumidouro-RJ: o cargo vem como "Subsídios (Prefeito)"; vale o que está entre parênteses.
SUBSIDIO = re.compile(r"subs[ií]dios?\s*\((.+?)\)", re.I)
TOTAL_DESCONTOS = r"total\s+d[eo]s?\s+desconto"
DESCONTO = re.compile(r"desc|previd|inss|irrf|irff|imposto|abate|l[ií]quid|total|pens[aã]o\s+aliment", re.I)


def host_do_link(link: str) -> str:
    m = HOST.search(link or "")
    if not m:
        raise SemConsulta(f"link fora do portaltp.com.br: {link}")
    return m.group(1).lower()


def ler_resposta(corpo: bytes) -> list[dict]:
    """O ASMX devolve `<string xmlns=...>[{...}]</string>`; dentro, o JSON."""
    if b"carregando-portal" in corpo or b"Aviso de instabilidade" in corpo:
        raise ConnectionError("portal fora do ar (página de instabilidade da PortalTP)")
    try:
        texto = ET.fromstring(corpo).text or "[]"
    except ET.ParseError as e:
        raise ConnectionError(f"resposta não é o XML da API: {corpo[:120]!r}") from e
    dados = json.loads(texto)
    if not isinstance(dados, list):
        raise ConnectionError(f"resposta inesperada: {texto[:120]!r}")
    return dados


class PortalTP:
    def __init__(self, host: str, http: Http | None = None):
        self.host, self.http = host, http or Http()

    def pagina(self, ano: int, mes: int, pagina: int) -> list[dict]:
        url = API.format(host=self.host, ano=ano, mes=mes, pagina=pagina, tamanho=TAMANHO)
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/xml, application/json, */*"})
        if st in (404, 410) or (st == 500 and b"json_servidores" in corpo):
            raise SemConsulta(f"{self.host}: sem a API json_servidores ({st})")
        if st == 403:
            raise ConnectionError(f"{self.host}: acesso recusado (403)")
        if st >= 400:
            raise ConnectionError(f"{self.host} {ano}-{mes:02d}: {st} {corpo[:150]!r}")
        return ler_resposta(corpo)

    def mes(self, ano: int, mes: int) -> list[dict]:
        """Todos os registros da folha de um mês (vazio se não publicada).

        Alguns portais ignoram `pagina` e `tamanho` e mandam a folha inteira em toda página (Itabuna-BA): quando vem
        mais que o tamanho pedido, ou a página seguinte repete a anterior, a folha já está completa.
        """
        out, p, anterior = [], 1, None
        while p <= 200:
            regs = self.pagina(ano, mes, p)
            if len(regs) > TAMANHO:
                return regs
            if regs and regs == anterior:
                return out
            out += regs
            if len(regs) < TAMANHO:
                return out
            anterior, p = regs, p + 1
        raise ConnectionError(f"{self.host} {ano}-{mes:02d}: mais de 200 páginas")


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)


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


def verba(r: dict, rx: str | tuple[str, ...]) -> float | None:
    """O valor da verba cujo nome casa com `rx` ("Salario Bruto", "Salario Liquido"); numa tupla, o primeiro padrão
    que achar alguma verba vence."""
    for padrao in (rx,) if isinstance(rx, str) else rx:
        for i in range(1, 41):
            nome = r.get(f"nome_rem{i:02d}")
            if nome and re.search(padrao, str(nome), re.I):
                return _num(r.get(f"valor_rem{i:02d}"))
    return None


def bruto(r: dict) -> float | None:
    v = verba(r, BRUTO)
    if not v:  # sem verba de bruto, ou com ela zerada e o salário preenchido (Câmaras de Nova Friburgo-RJ, Águia Branca-ES)
        ganhos = [_num(r.get(f"valor_rem{i:02d}")) for i in range(1, 41)
                  if r.get(f"nome_rem{i:02d}") and not DESCONTO.search(str(r[f"nome_rem{i:02d}"]))]
        soma = round(sum(g or 0 for g in ganhos), 2) if ganhos else None
        v = soma if soma or v is None else v
    # Câmara de Itabirinha-MG: os nomes das verbas estão deslocados dos valores ("Salario Bruto" traz o IRRF). Bruto
    # menor que o líquido não existe; aí o bruto é o líquido mais o total de descontos.
    liq, desc = verba(r, r"l[ií]quid"), verba(r, TOTAL_DESCONTOS)
    if v is not None and liq is not None and desc is not None and liq > v:
        return round(liq + desc, 2)
    return v


def coletar(orgao: dict, meses: int, p: PortalTP | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    host = host_do_link(orgao["link"])
    p = p or PortalTP(host)
    hoje = hoje or date.today()
    aceitos = MANDATOS.get(orgao.get("orgao", ""), {"prefeito", "vice-prefeito", "vereador"})
    fonte = FONTE.format(host=host)
    publicados: list[tuple[int, int]] = []
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(hoje, OLHAR_PARA_TRAS):
        regs = p.mes(ano, mes)
        if not regs:
            continue
        publicados.append((ano, mes))
        for r in regs:
            ver_colunas(r, completo=True)
            # as verbas vêm uma a uma (nome_rem01..40): o 13º e as férias aparecem à parte
            anotar_colunas(verbas_separadas=any(k.startswith("nome_rem") and v for k, v in r.items()))
            cargo = str(r.get("cargo") or r.get("profissao") or "").strip()
            m = mandato(cargo) or mandato(" ".join(SUBSIDIO.findall(cargo)))
            if m not in aceitos:
                continue
            cargos.add(cargo)
            nome = str(r.get("nome_social") or r.get("nome") or "").strip()
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="portaltp", mandato=m,
                nome=nome, cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto(r), liquido=verba(r, r"l[ií]quid"),
                situacao=str(r.get("situacao") or "").strip(), fonte=fonte, coletado_em=hoje.isoformat()))
        if len(publicados) >= meses:
            break
    if not publicados:
        raise SemConsulta(f"{host}: a API json_servidores não tem folha nos últimos {OLHAR_PARA_TRAS} meses")
    resumo = {"consulta": "json_servidores", "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
