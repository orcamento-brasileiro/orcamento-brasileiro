"""Robô dos portais próprios de Recife (PE): Prefeitura e Câmara Municipal, o mesmo sistema da Prefeitura.

transparencia.recife.pe.gov.br/codigos/web/remuneracaoServidores/remuneracaoServidores.php (Prefeitura) e
transparenciacamara.recife.pe.gov.br/codigos/web/camara/remuneracaoServidores.php (Câmara; o site da Câmara,
transparencia.recife.pe.leg.br/rh/servidores/remuneracao, aponta para lá) são um formulário (ano, mês, órgão, nome,
CPF, matrícula, categoria, cargo) e uma tabela DataTables que lê `remuneracaoServerProcessing.php?ano=&mes=&orgao=
&nome=&cpf=&matricula=&categoria=&cargo=&iDisplayStart=&iDisplayLength=` → {"iTotalRecords", "aaData": [[...]]}. Sem
captcha nem login. O servidor da Câmara manda o certificado sem o intermediário: o cliente do equiplano o busca pelo
endereço do próprio certificado (a verificação continua).

Câmara: a categoria VEREADORES traz os vereadores (cargo VEREADOR, VEREADOR LICENCIADO...; a função diz PRESIDENTE,
1 SECRETARIO...). O robô filtra o órgão CAMARA MUNICIPAL DO RECIFE, a folha mensal: em agosto e setembro de 2026 a
mesma categoria trouxe também um segundo pagamento de R$ 18.980,00 (órgão "CMR - VEREADORES") aos vereadores da
legislatura 2021-2024, com a função antiga ou "SEM INFORMACAO", que não é o subsídio do mês. Colunas: [detalhe, CPF mascarado, matrícula, nome, categoria, cargo, função, total de vantagens,
descontos, líquido, lotação, desligamento, admissão, carga horária].

Prefeitura: a tabela não diz "prefeito". O prefeito e o vice estão na categoria EXTRA QUADRO, cargo "SERV.S/VINCULO
EMPREGATICIO", com a lotação GABINETE DO PREFEITO ou GABINETE DO VICE PREFEITO — e o nome abreviado ("JOAO HENRIQUE
DE A LIMA CAMPOS"). O robô busca pelo nome os eleitos de 2024 (comum.eleitos_2024), aceita o nome abreviado (mesmas
palavras; uma letra só vale pela palavra que ela abrevia) e fica com as linhas desses dois gabinetes; o mandato vem
da lotação, porque em abril de 2026 o vice assumiu a prefeitura e passou ao Gabinete do Prefeito. As outras linhas
dessas pessoas (o vice era secretário de Infraestrutura e recebia por lá; conselhos de empresas) ficam de fora: no
gabinete do vice a linha dele vem com 0,00. Colunas: [detalhe, órgão, CPF mascarado, matrícula, nome, categoria,
cargo, vencimento, gratificação, total de vantagens, descontos, líquido, lotação, desligamento, admissão, carga].
O CPF (mascarado) nunca é lido.
"""

from __future__ import annotations

import html as H
import json
import re
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, so_letras
from .equiplano import Cliente

EMPRESAS = ("recife",)
PREFEITURA = "https://transparencia.recife.pe.gov.br/codigos/web/remuneracaoServidores/"
CAMARA = "https://transparenciacamara.recife.pe.gov.br/codigos/web/camara/"
POR_PAGINA = 100
ORGAO_CAMARA = "CAMARA MUNICIPAL DO RECIFE"   # a folha mensal (há também "CMR - VEREADORES", pagamentos à parte)
GABINETES = {"GABINETE DO PREFEITO": "prefeito", "GABINETE DO VICE PREFEITO": "vice-prefeito",
             "GABINETE DO VICE-PREFEITO": "vice-prefeito"}


def _num(s) -> float | None:
    s = str(s if s is not None else "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _txt(c) -> str:
    return " ".join(H.unescape(re.sub(r"<[^>]+>", " ", str(c if c is not None else ""))).split())


def consultar(c: Cliente, base: str, ano: int, mes: int, nome: str = "", categoria: str = "", orgao: str = ""
              ) -> list[list]:
    """Todas as linhas da tabela para os filtros (página a página)."""
    linhas, inicio = [], 0
    while True:
        q = urllib.parse.urlencode({"ano": ano, "mes": f"{mes:02d}", "orgao": orgao, "nome": nome, "cpf": "",
                                    "matricula": "", "categoria": categoria, "cargo": "", "sEcho": 1,
                                    "iDisplayStart": inicio, "iDisplayLength": POR_PAGINA})
        st, corpo = c.chamar(f"{base}remuneracaoServerProcessing.php?{q}",
                             cabecalhos={"X-Requested-With": "XMLHttpRequest",
                                         "Referer": base + "remuneracaoServidores.php"})
        if st >= 400:
            raise ConnectionError(f"{base}: {st}")
        r = json.loads(corpo.decode("utf-8", "replace") or "{}")
        dados = r.get("aaData") or []
        linhas += dados
        inicio += POR_PAGINA
        if not dados or inicio >= int(r.get("iTotalDisplayRecords") or 0):
            return linhas


def nome_compativel(da_folha: str, do_tse: str) -> bool:
    """O mesmo nome, admitindo palavras abreviadas pela inicial ("JOAO HENRIQUE DE A LIMA CAMPOS")."""
    a, b = so_letras(da_folha).split(), so_letras(do_tse).split()
    return len(a) == len(b) and all(x == y or (len(x) == 1 and y.startswith(x)) for x, y in zip(a, b))


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def _linha(orgao, m, nome, cargo, comp, bruto, liq, sit, fonte) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="recife", mandato=m, nome=nome, cargo=cargo, competencia=comp,
                 bruto=bruto, liquido=liq, situacao=sit, fonte=fonte, coletado_em=date.today().isoformat())


def coletar_prefeitura(orgao: dict, meses: int, c: Cliente, hoje: date | None = None) -> tuple[list[Linha], dict]:
    eleitos = [n for cargo, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if cargo in ("PREFEITO", "VICE-PREFEITO")]
    if not eleitos:
        raise SemConsulta("a tabela não mostra o cargo de prefeito (e não há a lista de eleitos do TSE)")
    buscas = sorted({" ".join(so_letras(n).split()[:2]) for n in eleitos})
    fonte = PREFEITURA + "remuneracaoServidores.php"
    out, publicados = [], []
    for ano, mes in _meses_para_tras(hoje or date.today(), meses + 4):
        if len(publicados) >= meses:
            break
        comp, vistos = f"{ano}-{mes:02d}", set()
        for busca in buscas:
            for r in consultar(c, PREFEITURA, ano, mes, nome=busca):
                if len(r) < 13:
                    continue
                nome, cargo, lotacao = _txt(r[4]), _txt(r[6]), _txt(r[12]).upper()
                m = GABINETES.get(lotacao)
                if not m or not any(nome_compativel(nome, e) for e in eleitos):
                    continue
                chave = (nome, lotacao, _txt(r[9]))
                if chave in vistos:
                    continue
                vistos.add(chave)
                out.append(_linha(orgao, m, nome, f"{cargo} ({lotacao})", comp, _num(_txt(r[9])), _num(_txt(r[11])),
                                  _txt(r[5]), fonte))
        if vistos:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("o prefeito e o vice eleitos não aparecem nos gabinetes da folha dos últimos meses")
    return out, {"consulta": PREFEITURA + "remuneracaoServerProcessing.php", "ultimo_mes": publicados[0],
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}


def coletar_camara(orgao: dict, meses: int, c: Cliente, hoje: date | None = None) -> tuple[list[Linha], dict]:
    fonte = CAMARA + "remuneracaoServidores.php"
    out, publicados = [], []
    for ano, mes in _meses_para_tras(hoje or date.today(), meses + 4):
        if len(publicados) >= meses:
            break
        comp, achou = f"{ano}-{mes:02d}", False
        for r in consultar(c, CAMARA, ano, mes, categoria="VEREADORES", orgao=ORGAO_CAMARA):
            if len(r) < 10:
                continue
            cargo, funcao = _txt(r[5]), _txt(r[6])
            if mandato(cargo) != "vereador":
                continue
            achou = True
            if funcao and funcao != cargo:
                cargo = f"{cargo} / {funcao}"
            out.append(_linha(orgao, "vereador", _txt(r[3]), cargo, comp, _num(_txt(r[7])), _num(_txt(r[9])),
                              _txt(r[4]), fonte))
        if achou:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta(f"a categoria VEREADORES do órgão {ORGAO_CAMARA} está vazia nos últimos meses")
    return out, {"consulta": CAMARA + "remuneracaoServerProcessing.php", "ultimo_mes": publicados[0],
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}


def coletar(orgao: dict, meses: int, c: Cliente | None = None) -> tuple[list[Linha], dict]:
    c = c or Cliente(pausa=0.5, tempo=120)
    if orgao.get("orgao") == "prefeitura":
        return coletar_prefeitura(orgao, meses, c)
    return coletar_camara(orgao, meses, c)
