"""Robô do NS e-Folha da Net System ("Seu Contra Cheque On-Line"), visto em 07/12/2026 na Prefeitura de Pilar (AL),
num servidor da própria prefeitura (http://179.127.2.106:8083/), que também atende Feliz Deserto (AL).

O sistema é feito em uniGUI (Delphi): a página monta componentes ExtJS e cada clique vira um `POST /HandleEvent`
(Ajax=1, IsEvent=1, Obj=<componente>, Evt=<evento>, _S_ID=<sessão>, _seq_=<contador em hexadecimal>, _uo_=O0 e, se
algum campo mudou, `_fp_` com os valores novos). A resposta é JavaScript que o navegador executa. Sem captcha nem login
na "Folha Servidor" (o login com captcha é só o do contracheque, que o robô não usa).

Os nomes dos componentes (O3BB, O593, O48C...) mudam com a versão do sistema, e o robô não guarda nenhum: a cada
coleta ele os acha na página, como uma pessoa acharia pelo rótulo:
- o item "Folha Servidor" do menu é o rótulo com esse texto que tem evento de clique;
- a aba do formulário é a do rótulo "Mês/Ano:"; nela, cada caixa de seleção é a que está na mesma altura do seu rótulo
  ("Órgãos:", "Cargo:", "Mês/Ano:"), e o botão é o "Consultar";
- a tabela de resultado é a que a resposta do "Consultar" manda carregar (`<store>.loadPage`), e as colunas são lidas
  pelo título ("Servidor", "Cargo", "Valor Bruto", "Valor Líquido", "Vínculo") que vem na mesma resposta.
Passos: GET / (sessão); clique no menu (enche a lista de órgãos); escolha do órgão (evento "collapse", que enche as
listas de mês/ano e de cargos); para cada mês e cada cargo de mandato da lista, clique em "Consultar" com o mês e o
cargo, `GET /HandleEvent?IsEvent=1&Obj=<store>&Evt=data&start=0&limit=1000` (JSON com as linhas) e o evento "load"
da tabela, que o navegador também manda (sem ele, o "Consultar" seguinte não recarrega a tabela). Quando não há
ninguém com o cargo no mês, a resposta é a mensagem "Não existem dados para a folha do servidor!!". Só a folha
"Principal" (o padrão do formulário). Um mês que está na lista de mês/ano é publicado mesmo sem prefeito nem vice (em
08/2026 a folha principal de Pilar não tem nenhum dos dois).

A tabela traz matrícula, nome, cargo, admissão, desconto, bruto, líquido, centro de custo e vínculo; o robô lê nome,
cargo, bruto, líquido e vínculo. O formulário tem um campo de CPF para filtrar, que o robô deixa vazio.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato, sem_acento, so_letras
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("outra:nsefolha",)
EMPRESA = "nsefolha"
LIMITE = 1000

_OBJ = re.compile(r'(O[0-9A-F]+)=new Ext\.([\w.]+)\(\{(.*?)\}\);\1\.nm=', re.S)
_ADD = re.compile(r'(O[0-9A-F]+)\.add\(\{id:"[^"]*",val:"((?:[^"\\]|\\.)*)"\}\)')
_COLUNA = re.compile(r'new Ext\.grid\.column\.Column\(\{[^;]*?dataIndex:"(\d+)"[^;]*?text:"((?:[^"\\]|\\.)*)"')


def _js(s: str) -> str:
    """Uma string de JavaScript entre aspas, sem os escapes."""
    try:
        return json.loads('"' + re.sub(r"\\x([0-9A-Fa-f]{2})", r"\\u00\1", s) + '"')
    except ValueError:
        return s


def componentes(pagina: str) -> dict[str, dict]:
    """{nome: {tipo, texto, x, y, store, aba, clique}} dos componentes que a página cria."""
    out = {}
    for nome, tipo, cfg in _OBJ.findall(pagina):
        d = {"tipo": tipo, "texto": None, "x": None, "y": None, "store": None, "aba": None, "clique": False}
        if m := re.search(r'(?:^|,)text:"((?:[^"\\]|\\.)*)"', cfg):
            d["texto"] = _js(m.group(1))
        for k in ("x", "y"):
            if m := re.search(rf"(?:^|,){k}:(-?\d+)", cfg):
                d[k] = int(m.group(1))
        if m := re.search(r"(?:^|,)store:(O[0-9A-F]+)", cfg):
            d["store"] = m.group(1)
        out[nome] = d
    for nome, aba in re.findall(r'(O[0-9A-F]+)\.Id2="(O[0-9A-F]+)_id"', pagina):
        if nome in out:
            out[nome]["aba"] = aba
    for nome in re.findall(r'(O[0-9A-F]+)\.on\("click"', pagina):
        if nome in out:
            out[nome]["clique"] = True
    return out


def _rotulo(c: dict, comeco: str) -> bool:
    return c["tipo"] == "form.Label" and sem_acento(c["texto"] or "").startswith(sem_acento(comeco))


def formulario(comp: dict[str, dict]) -> dict[str, str]:
    """Os componentes da "Folha Servidor": menu, orgao, cargo, referencia, consultar."""
    menu = [n for n, c in comp.items() if _rotulo(c, "Folha Servidor") and c["clique"]]
    if not menu:
        raise SemConsulta("o NS e-Folha não tem o item \"Folha Servidor\" no menu")
    abas = {c["aba"] for c in comp.values() if _rotulo(c, "Mês/Ano") and c["aba"]}
    for aba in abas:
        na_aba = {n: c for n, c in comp.items() if c["aba"] == aba}
        caixas = {n: c for n, c in na_aba.items() if c["tipo"] == "form.field.ComboBox" and c["y"] is not None}

        def caixa(rotulo: str) -> str | None:
            r = [c for c in na_aba.values() if _rotulo(c, rotulo) and c["y"] is not None]
            if not r or not caixas:
                return None
            n, c = min(caixas.items(), key=lambda nc: abs(nc[1]["y"] - r[0]["y"]))
            return n if abs(c["y"] - r[0]["y"]) <= 12 else None

        botao = [n for n, c in na_aba.items() if c["tipo"] == "button.Button" and (c["texto"] or "") == "Consultar"]
        f = {"orgao": caixa("Órgão"), "cargo": caixa("Cargo"), "referencia": caixa("Mês/Ano"),
             "consultar": botao[0] if botao else None}
        if all(f.values()):
            return f | {"menu": menu[0]}
    raise SemConsulta("o formulário da Folha Servidor mudou (não achei Órgãos, Cargo, Mês/Ano e Consultar)")


def listas(resposta: str) -> dict[str, list[str]]:
    """{store: [valores]} das listas que a resposta enche (`O3D5.add({id:"1",val:"01/2012"})`)."""
    out: dict[str, list[str]] = {}
    for store, val in _ADD.findall(resposta):
        out.setdefault(store, []).append(_js(val))
    return out


def colunas(resposta: str) -> dict[str, str]:
    """{campo: dataIndex} pelos títulos das colunas que o "Consultar" manda."""
    out = {}
    for idx, titulo in _COLUNA.findall(resposta):
        t = sem_acento(_js(titulo))
        for campo, chaves in (("nome", ("SERVIDOR", "NOME")), ("cargo", ("CARGO",)), ("bruto", ("VALOR BRUTO", "BRUTO")),
                              ("liquido", ("VALOR LIQUIDO", "LIQUIDO")), ("situacao", ("VINCULO",))):
            if campo not in out and any(t.startswith(k) for k in chaves):
                out[campo] = idx
    return out


def escolher_orgao(valores: list[str], orgao: dict) -> str:
    cidade = so_letras(orgao["municipio"])
    quero = ("CAMARA", "LEGISLATIV") if orgao["orgao"] == "camara" else ("PREFEITURA", "MUNICIPIO")
    for v in valores:
        n = so_letras(v)
        if re.search(rf"\b{re.escape(cidade)}\b", n) and any(q in n for q in quero):
            return v
    raise SemConsulta(f"a lista de órgãos do NS e-Folha não tem {orgao['orgao']} de {orgao['municipio']}: "
                      + "; ".join(v for v in valores if not v.startswith("Selecione")))


class Tela:
    """Uma sessão do uniGUI: os eventos com o contador `_seq_` e os campos mudados em `_fp_`."""

    def __init__(self, base: str, s: Sessao):
        self.base, self.s, self.seq, self.versao = base, s, 0, {}
        pagina = self._texto(base + "/")
        m = re.search(r'_S_ID:"([^"]+)"', pagina) or re.search(r'UniSessionId:"([^"]+)"', pagina)
        if not m:
            raise SemConsulta("a página do NS e-Folha não abriu uma sessão do uniGUI")
        self.sid, self.pagina = m.group(1), pagina

    def _texto(self, url: str, form: dict | None = None) -> str:
        st, _, c = self.s.pedir(url, form, cabecalhos={"UniSessionId": getattr(self, "sid", ""),
                                                       "_S_ID": getattr(self, "sid", ""),
                                                       "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return c.decode("utf-8", "replace")

    def evento(self, obj: str, evt: str, campos: dict[str, str] | None = None) -> str:
        form = {"Ajax": "1", "IsEvent": "1", "Obj": obj, "Evt": evt, "this": obj, "_S_ID": self.sid}
        if campos:
            partes = []
            for nome, valor in campos.items():
                v = self.versao.get(nome, -1) + 1
                self.versao[nome] = v
                partes.append(f"&{nome}=" + urllib.parse.quote(f"\x02{v}\x02\x02{valor}", safe="()!*'~-_."))
            form["_fp_"] = "".join(partes)
        form |= {"_seq_": format(self.seq, "x"), "_uo_": "O0"}
        self.seq += 1
        return self._texto(self.base + "/HandleEvent", form)

    def dados(self, store: str, opcoes: str) -> list[dict]:
        q = urllib.parse.urlencode({"IsEvent": 1, "Obj": store, "Evt": "data", "_dc": int(time.time() * 1000),
                                    "start": 0, "limit": LIMITE, "options": opcoes, "page": 1})
        t = self._texto(f"{self.base}/HandleEvent?{q}")
        try:
            return json.loads(t).get("rows") or []
        except ValueError:
            raise ConnectionError(f"{self.base}: a tabela {store} não veio em JSON")


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'http'}://{u.netloc}"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = base_do_link(orgao.get("link", ""))
    tela = Tela(base, s or Sessao(pausa=0.5, tempo=120))
    comp = componentes(tela.pagina)
    f = formulario(comp)
    st = {k: comp[f[k]]["store"] for k in ("orgao", "cargo", "referencia")}

    r = tela.evento(f["menu"], "click")
    escolhido = escolher_orgao(listas(r).get(st["orgao"], []), orgao)
    r = tela.evento(f["orgao"], "collapse", {f["orgao"]: escolhido})
    ls = listas(r)
    refs = {v for v in ls.get(st["referencia"], []) if re.fullmatch(r"\d{2}/\d{4}", v)}
    if not refs:
        raise SemConsulta(f"o NS e-Folha não lista nenhum mês/ano de folha para {escolhido}")
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [c for c in ls.get(st["cargo"], []) if mandato(c) in quero]
    if not cargos:
        raise SemConsulta(f"a lista de cargos de {escolhido} no NS e-Folha não tem cargo de mandato")

    col: dict[str, str] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        ref = f"{mes:02d}/{ano}"
        if ref not in refs:
            return []
        # o mês está publicado: a linha vazia (sem cargo, que o percorrer descarta) o conta mesmo sem eleito
        out = [{"nome": "", "cargo": ""}]
        for cargo in cargos:
            resp = tela.evento(f["consultar"], "click", {f["referencia"]: ref, f["cargo"]: cargo})
            col.update(colunas(resp))   # os títulos vêm na primeira consulta da sessão
            sem_dados = "NAO EXISTEM DADOS" in sem_acento(resp)
            m = re.search(r"(O[0-9A-F]+)\.loadPage\(1,\{params:\{[^}]*options:(\d+)", resp)
            if not m:
                if not sem_dados:
                    raise SemConsulta("o \"Consultar\" da Folha Servidor não mandou carregar a tabela (o sistema mudou?)")
                continue
            # como o navegador: lê a tabela e avisa que carregou (sem isso, a consulta seguinte não recarrega)
            regs = tela.dados(m.group(1), m.group(2))
            tela.evento(m.group(1), "load")
            if sem_dados:   # "Não existem dados para a folha do servidor!!"
                continue
            if not {"nome", "cargo", "bruto", "liquido"} <= set(col):
                raise SemConsulta("a tabela da Folha Servidor mudou (faltam Servidor, Cargo, Valor Bruto ou Líquido)")
            out += [{k: x.get(i) for k, i in col.items()} for x in regs]
        return out

    fonte = base + "/"
    linhas, resumo = percorrer(orgao, EMPRESA, fonte, meses, buscar, hoje=hoje)
    resumo["consulta"] = (f"NS e-Folha (uniGUI) em {fonte}, Folha Servidor de {escolhido}, folha Principal, por cargo "
                          f"({'; '.join(cargos)})" + resumo["consulta"][len(fonte):])
    return linhas, resumo
