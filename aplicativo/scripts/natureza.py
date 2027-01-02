"""O que cada governo gastou com salários e com compras, para o Início do aplicativo (juntos.mjs):

    uv run --project ../pipeline python scripts/natureza.py [ano]

Vem da Declaração de Contas Anuais (DCA), Anexo I-D, a despesa por elemento, que o site não usa: o cache dele (dca-id) só tem os totais de cima. A API do Tesouro
aceita uma consulta por segundo, então a primeira vez leva uma hora e meia; o que já veio fica em data/raw/siconfi/dca-id-elementos/<ano>.json.gz, e rodar de novo
só busca o que falta e quem ainda não tinha entregado. As maiores cidades vêm primeiro, depois dos estados e da União (código 1).

No fim, busca a receita (Anexo I-C, o mesmo arquivo do site) das cidades que entregaram a conta depois da última vez que ele foi atualizado: sem ela, não dá para tirar
os repasses do gasto.
"""

import json
import re
import sys
import time

from orcamento_pipeline import cidades as c, receitas

ANO = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
ELEMENTO = re.compile(r"(3\.1\.90|3\.3\.90|4\.4\.90)\.(\d\d)\.00 |3\.3\.50\.00\.00 ")


def so_elementos(itens: list[dict]) -> list[dict]:
    """Só o empenhado de cada elemento pago direto pelo governo, e o total repassado a entidades."""
    return [{"coluna": i["coluna"], "conta": i["conta"][:12].strip(), "valor": i["valor"]} for i in itens if i["coluna"] == c.COL_EMPENHADO and ELEMENTO.match(i["conta"] or "")]


def buscar(cache: c.CacheAno, todos: list[int], anexo: str, de_novo: bool = False) -> None:
    """`de_novo`: perguntar outra vez por quem ainda não tinha entregado."""
    falhou, t0 = [], time.time()
    faltam = [i for i in todos if cache.obter(i) is None or (de_novo and not cache.obter(i))]
    print(f"{anexo}: {len(todos)} governos, {len(faltam)} a buscar", flush=True)
    try:
        for n, ibge in enumerate(faltam, 1):
            if c.baixar_dca(cache, ANO, ibge, anexo=anexo) is None:
                falhou.append(ibge)
            if n % 250 == 0:
                print(f"{n} de {len(faltam)}, {(time.time() - t0) / 60:.0f} min, {len(falhou)} sem resposta", flush=True)
    finally:
        cache.salvar()
    com = sum(1 for i in todos if cache.obter(i))
    print(f"{com} com o anexo, {len(todos) - com - len(falhou)} não entregaram, {len(falhou)} sem resposta: rode de novo para estes", flush=True)


def main() -> None:
    entes = json.loads((c.PASTA_BRUTO / "entes.json").read_text(encoding="utf-8"))
    estados = sorted(e["cod_ibge"] for e in entes if e["esfera"] in ("E", "D"))
    cidades = [e["cod_ibge"] for e in sorted(entes, key=lambda e: -(e["populacao"] or 0)) if e["esfera"] == "M" and e["cod_ibge"] != c.IBGE_BRASILIA]
    todos = list(dict.fromkeys([1, *estados, c.IBGE_DF, *cidades]))
    buscar(c.CacheAno(ANO, anexo="dca-id-elementos", filtro=so_elementos), todos, "DCA-Anexo I-D", de_novo=True)
    buscar(c.CacheAno(ANO, anexo="dca-ic", filtro=receitas.filtro), todos[1:], "DCA-Anexo I-C", de_novo=True)   # a União não entrega a receita aqui


if __name__ == "__main__":
    main()
