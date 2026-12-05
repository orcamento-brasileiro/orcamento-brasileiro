"""Robô da SMARapd (PAI - Portal de Acesso à Informação, transparencia-<cliente>.smarapd.com.br): 42 órgãos, quase
todos em SP.

Como a página faz, sem captcha nem login:
1. O portal é um app React que chama `https://<host>/paiportalserver/...`. Sem o cabeçalho Referer do próprio portal
   a API responde só "Não foi possível obter a origem da requisição."
2. `GET MenuPortal` dá a árvore do menu; cada consulta é `/dinamico/<módulo>/<visão>`. Os nomes do módulo e da visão
   mudam de um cliente para outro (a folha de Ourinhos está em `pagamentos/pagamentoaservidores`, a de Itatiba em
   `folha_pagamento_detalhes/pagamentoaservidores`, a de Ituiutaba em `Adiantamentos_Viagens/cargosesalarios`), então
   o robô procura pelo título ("Pagamentos a Servidores", "Folha de Pagamento"...) e pelas colunas.
3. `GET modulovisao/<módulo>/<visão>/configuracao` lista as colunas (`FonteDados` e `NomeColuna`); daí saem as de nome,
   cargo, bruto, líquido e tipo de folha. Os nomes também mudam: `Cargo`, `CargoFuncao`, `descrcargo`,
   `DescrCargoCompleto`; `ValorBruto`, `TotalVencimentos`, `TotaldeRendimentosBrutos`...
4. `GET modulo/<módulo>/configuracoes` dá os anos publicados (`Exercicios`, com o último mês de cada um) e se há
   periodicidade mensal.
5. `POST modulovisao/filter` com {ChaveModulo, NomeVisao, Periodicidade: "MENSAL", Periodo: "OUTUBRO", Exercicio,
   Filtros: [{Campo: <coluna do cargo>, Valor: "VEREAD", TipoValor: 8}], Pagina, QuantidadeRegistros} traz as linhas.
   O filtro é "contém", sem diferença de maiúsculas. Dois filtros no mesmo campo dão erro 500: é uma busca por palavra.

Só os cargos com as palavras de mandato (comum.BUSCA_CARGOS) são pedidos. Algumas Câmaras têm uma consulta só dos
vereadores, sem coluna de cargo ("Subsídios dos Vereadores", em Ourinhos): aí todas as linhas são de vereador.
Fica a folha do mês: 13º, férias, rescisão e folhas complementares ficam de fora quando o portal mostra o tipo da folha.
Órgãos que só publicam PDF (`/fixo/...`) ficam sem consulta.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlparse

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("smarapd",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
POR_PAGINA = 100
TEXTO = 8   # TipoValor das colunas de texto

# Títulos de menu que podem ser a folha; os que são de outra coisa (estagiários, inativos, COVID...) saem.
TITULO_BOM = re.compile(r"pagamento.*servidor|servidores?.*pagamento|folha|remunera|sal[aá]rio|subs[ií]dio|"
                        r"vencimento", re.I)
TITULO_FORA = re.compile(r"estagi|inativ|aposent|pension|covid|rescis|autonom|cedid|despesa|empenho|fornecedor|"
                         r"receita|conv[eê]nio|contrat|ordem cronol|detalhe", re.I)
# As palavras de comum.BUSCA_CARGOS, com "PREF" no lugar de "PREFEIT": Ituiutaba abrevia ("PPP-001 PREF.MUNIC.").
PALAVRAS = tuple(dict.fromkeys("PREF" if p == "PREFEIT" else p for p in BUSCA_CARGOS))
# Folhas que não são a do mês.
FOLHA_FORA = re.compile(r"13|DECIMO|FERIAS|RESCIS|COMPLEMENT|ADIANT")


class Smarapd:
    """Um cliente por órgão: o endereço do portal e a pausa entre chamadas."""

    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http()

    def api(self, caminho: str, corpo=None):
        st, dados = self.http.chamar(f"{self.base}/paiportalserver/{caminho}", corpo,
                                     {"Referer": self.base + "/", "Origin": self.base})
        if st >= 400:
            raise ConnectionError(f"SMARapd {caminho}: {st} {dados[:150]!r}")
        return json.loads(dados or b"null")

    def menu(self) -> list[tuple[str, str]]:
        """[(título, uri)] de todos os itens do menu."""
        out = []

        def anda(n):
            if isinstance(n, list):
                for x in n:
                    anda(x)
            elif isinstance(n, dict):
                if n.get("URI"):
                    out.append((_limpa(n.get("Titulo") or ""), n["URI"]))
                anda(n.get("SubItens") or [])

        anda(self.api("MenuPortal"))
        return out

    def colunas(self, modulo: str, visao: str) -> list[dict]:
        try:
            c = self.api(f"modulovisao/{modulo}/{visao}/configuracao")
        except ConnectionError:
            return []
        return (c or {}).get("VisaoColunas") or [] if isinstance(c, dict) else []

    def config_modulo(self, modulo: str) -> dict:
        c = self.api(f"modulo/{modulo}/configuracoes")
        return c if isinstance(c, dict) else {}

    def pagina(self, modulo: str, visao: str, ano: int, mes: int, filtros: list, pagina: int = 1,
               quantos: int = POR_PAGINA) -> dict:
        corpo = {"ChaveModulo": modulo, "NomeVisao": visao, "Filtros": filtros, "Periodicidade": "MENSAL",
                 "Periodo": MESES[mes - 1], "Exercicio": ano, "Pagina": pagina, "QuantidadeRegistros": quantos,
                 "Ordenacao": [], "FiltroRedirecionaVisao": {"Campo": None, "Valor": None, "TipoValor": None}}
        r = self.api("modulovisao/filter", corpo)
        return r if isinstance(r, dict) else {}

    def linhas(self, modulo: str, visao: str, ano: int, mes: int, filtros: list) -> list[dict]:
        out, p = [], 1
        while True:
            r = self.pagina(modulo, visao, ano, mes, filtros, p)
            out += r.get("Valores") or []
            if p >= (r.get("QuantidadePaginas") or 0):
                return out
            p += 1

    def tem_dados(self, modulo: str, visao: str, ano: int, mes: int) -> bool:
        return bool(self.pagina(modulo, visao, ano, mes, [], 1, 1).get("QuantidadeRegistros"))


def _limpa(t: str) -> str:
    # o portal enfeita títulos com caracteres invisíveis (U+3164, U+FFA0)
    return re.sub(r"[ㅤﾠ​]", "", t).strip()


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


def _bruto(r: dict, c: dict) -> float | None:
    if not c["bruto"]:
        return None
    v = _num(r.get(c["bruto"]))
    if re.fullmatch(r"salariobase", c["bruto"], re.I) and c.get("extras") and v is not None:
        v = round(v + sum(_num(r.get(x)) or 0.0 for x in c["extras"]), 2)
    return v


def campos(colunas: list[dict]) -> dict:
    """Os nomes (FonteDados) das colunas de nome, cargos, bruto, líquido e tipo de folha."""
    cols = [(c.get("FonteDados") or "", sem_acento(c.get("NomeColuna") or "")) for c in colunas
            if c.get("FonteDados")]

    def acha(*regras):
        for rx_fonte, rx_nome in regras:
            for f, n in cols:
                if (rx_fonte and re.fullmatch(rx_fonte, f, re.I)) or (rx_nome and re.search(rx_nome, n)):
                    return f
        return None

    cargos = [f for f, n in cols if re.fullmatch(r"cargo|cargofuncao|descrcargo|descrcargocompleto|cargo_?funcao", f, re.I)]
    return {
        "nome": acha((r"nome|nomeservidor|nomefuncionario|nome_?servidor", None), (None, r"^NOME")),
        "cargos": cargos,
        "bruto": acha((r"valorbruto|totalderendimentosbrutos|salariobrutomensal|vencimentosbruto|totalbruto", None),
                      (None, r"BRUTO"),
                      (r"totalvencimentos?", None), (None, r"^TOTAL D?E? ?VENCIMENTOS?$"),
                      (r"salariobase", None)),
        "liquido": acha((r"(valor|salario|total|vencimentos|rendimento)_?liq(uido)?", None),
                        (None, r"LIQUIDO(?!.*FERIAS)")),
        "folha": acha((r"tip_?o?folha|desctipofolha", None), (None, r"TIPO D[AE] FOLHA")),
        # Sem coluna de bruto (Câmara de Sertãozinho: "Salário Base" e "Remunerações Eventuais"), o bruto é a soma.
        "extras": [f for f, n in cols if re.search(r"REMUNERAC(AO|OES) EVENTUA", n)],
    }


def candidatos(cliente: Smarapd, link: str, orgao: str) -> list[tuple[str, str, str]]:
    """[(título, módulo, visão)] das consultas que podem ser a folha, a do link primeiro."""
    do_link = re.search(r"#/dinamico/([^/?]+)/([^/?]+)", link or "")
    vistos, out = set(), []
    itens = cliente.menu()
    titulos = {}
    for t, uri in itens:
        m = re.match(r"/dinamico/([^/?]+)/([^/?]+)", uri)
        if m:
            titulos.setdefault((m.group(1), m.group(2)), t)
    if do_link:
        k = (do_link.group(1), do_link.group(2))
        vistos.add(k)
        out.append((0, titulos.get(k, ""), *k))
    for (mod, vis), t in titulos.items():
        if (mod, vis) in vistos or not TITULO_BOM.search(t) or TITULO_FORA.search(t):
            continue
        vistos.add((mod, vis))
        # "Pagamentos a Servidores"/"Folha de Pagamento" antes de "Cargos e Salários"; nas Câmaras, a consulta dos
        # vereadores ("Subsídios dos Vereadores") também entra, logo depois.
        nota = 1 if re.search(r"pagamento|folha", t, re.I) else 3
        if orgao == "camara" and re.search(r"vereador|subs[ií]dio", t, re.I):
            nota = 2
        out.append((nota, t, mod, vis))
    return [(t, m, v) for _, t, m, v in sorted(out, key=lambda x: x[0])]


def meses_do_modulo(conf: dict) -> list[tuple[int, int]]:
    """[(ano, mês)] do mais novo para o mais velho, até o último mês de cada ano."""
    per = conf.get("Periodicidades")
    if per is not None and not any(p.get("Id") == "MENSAL" for p in per):
        return []   # só anual: não dá o mês
    out = []
    for e in sorted(conf.get("Exercicios") or [], key=lambda e: -int(e.get("Exercicio") or 0)):
        ano, ultimo = int(e.get("Exercicio") or 0), int(e.get("UltimoMes") or 12)
        out += [(ano, m) for m in range(min(ultimo, 12), 0, -1)]
    hoje = date.today()
    if not out:   # o módulo não diz os anos (Ituiutaba): os últimos 36 meses, a busca diz quais têm dados
        a, m = hoje.year, hoje.month
        for _ in range(36):
            out.append((a, m))
            a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return [(a, m) for a, m in out if (a, m) <= (hoje.year, hoje.month)]


def mandato_do_cargo(cargo: str) -> str | None:
    """comum.mandato depois de tirar o código que alguns portais põem antes do cargo ("** PREFEITO",
    "VPP-001 VICE-PREFEIT", "215 ASSESSOR DO PREFEITO") e de completar o prefeito abreviado ("PREF.MUNIC.",
    "VICE-PREFEIT")."""
    c = sem_acento(cargo).strip()
    c = re.sub(r"^(?:[*\s\d.\-/]+|[A-Z]{1,5}(?:/[A-Z])?-\d+[A-Z]?\s+)+", "", c)
    c = re.sub(r"^(VICE[\s\-_.]*)?PREF(?:EIT)?(?:\b\.?|$)", r"\1PREFEITO ", c)
    return mandato(c)


def ler_mes(cliente: Smarapd, mod: str, vis: str, c: dict, ano: int, mes: int,
            so_vereadores: bool) -> list[tuple[str, str, dict]]:
    """[(mandato, cargo, linha)] do mês. Cada palavra de cargo é uma busca; a mesma linha achada por duas palavras
    entra uma vez (o campo `Id` muda a cada resposta, então a comparação é pelo resto)."""
    if so_vereadores:
        return [("vereador", "VEREADOR", r) for r in cliente.linhas(mod, vis, ano, mes, [])]
    vistos, out = set(), []
    for campo in c["cargos"]:
        for palavra in PALAVRAS:
            achadas = cliente.linhas(mod, vis, ano, mes, [{"Campo": campo, "Valor": palavra, "TipoValor": TEXTO}])
            chaves = [json.dumps({k: v for k, v in r.items() if k != "Id"}, sort_keys=True) for r in achadas]
            for k, r in zip(chaves, achadas):
                if k in vistos:
                    continue
                cargo = next((str(r.get(x) or "").strip() for x in c["cargos"] if mandato_do_cargo(str(r.get(x) or ""))),
                             "")
                if cargo:
                    out.append((mandato_do_cargo(cargo), cargo, r))
            vistos.update(chaves)
    return out


def coletar(orgao: dict, meses: int, cliente: Smarapd | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    u = urlparse(orgao.get("link") or "")
    # O PAI também roda no domínio da prefeitura (transparencia.osasco.sp.gov.br/#/dinamico/...): aí vale o
    # endereço com a rota do PAI (#/dinamico/ ou #/fixo/).
    pai = bool(u.netloc) and re.match(r"/(dinamico|fixo)/", u.fragment or "")
    if not (u.netloc.endswith("smarapd.com.br") or pai):
        raise SemConsulta(f"link fora do portal SMARapd: {orgao.get('link')}")
    cliente = cliente or Smarapd(f"https://{u.netloc}")
    link = orgao.get("link") or ""
    fixos = re.search(r"#/fixo/", link)

    escolhida = None   # (título, módulo, visão, campos, meses do módulo, só vereadores)
    for titulo, mod, vis in candidatos(cliente, link, orgao.get("orgao", "")):
        c = campos(cliente.colunas(mod, vis))
        so_vereadores = (not c["cargos"] and orgao.get("orgao") == "camara"
                         and bool(re.search(r"vereador", titulo, re.I)))
        if not c["nome"] or not (c["bruto"] or c["liquido"]) or not (c["cargos"] or so_vereadores):
            continue
        lista = meses_do_modulo(cliente.config_modulo(mod))
        if not lista:
            continue
        # vale a primeira consulta que tenha algum mandato em um dos três últimos meses publicados
        achou, publicados = False, 0
        for ano, mes in lista[:24]:
            if ler_mes(cliente, mod, vis, c, ano, mes, so_vereadores):
                achou = True
                break
            publicados += cliente.tem_dados(mod, vis, ano, mes)
            if publicados >= 3:
                break
        if escolhida is None or achou:
            escolhida = (titulo, mod, vis, c, lista, so_vereadores)
        if achou:
            break
    if escolhida is None:
        motivo = "só arquivos PDF" if fixos else "nenhuma consulta de folha com nome, cargo e valor"
        raise SemConsulta(f"{u.netloc}: {motivo}")

    titulo, mod, vis, c, lista, so_vereadores = escolhida
    fonte = f"https://{u.netloc}/#/dinamico/{mod}/{vis}"
    hoje = date.today().isoformat()
    out, cargos, fora, publicados, vazios = [], set(), 0, [], 0
    # Os meses mais novos sem nenhum eleito ficam à parte: o mês corrente costuma ter só o adiantamento do 13º ou
    # de férias de alguns servidores. Se aparecer um mês com eleitos depois, eles não contam como publicados.
    iniciais = []
    for ano, mes in lista:
        if len(publicados) >= meses or len(iniciais) >= max(meses, 3) or vazios >= 12:
            break
        achadas = ler_mes(cliente, mod, vis, c, ano, mes, so_vereadores)
        if not achadas and not cliente.tem_dados(mod, vis, ano, mes):
            vazios += 1   # mês ainda não publicado (ou o portal parou nesse ano)
            continue
        vazios = 0
        if not achadas and not out:
            iniciais.append((ano, mes))
            continue
        do_mes = []
        for m, cargo, r in achadas:
            folha = str(r.get(c["folha"]) or "").strip() if c["folha"] else ""
            if folha and FOLHA_FORA.search(sem_acento(folha)):
                fora += 1
                continue
            do_mes.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="smarapd", mandato=m,
                nome=re.sub(r"\s+", " ", str(r.get(c["nome"]) or "")).strip(), cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=_bruto(r, c),
                liquido=_num(r.get(c["liquido"])) if c["liquido"] else None, situacao=folha,
                fonte=fonte, coletado_em=hoje))
        if achadas and not do_mes:
            continue   # só 13º ou férias dos eleitos neste mês: a folha do mês ainda não saiu
        publicados.append((ano, mes))
        out += do_mes
        cargos.update(x.cargo for x in do_mes)
    if not out:
        publicados = iniciais[:meses]   # a folha está lá, mas sem prefeito, vice nem vereador
    consulta = f"{titulo or vis} ({mod}/{vis})"
    if so_vereadores:
        consulta += "; consulta só de vereadores, sem coluna de cargo"
    if fora:
        consulta += f"; {fora} linhas de 13º, férias ou folha complementar fora"
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
