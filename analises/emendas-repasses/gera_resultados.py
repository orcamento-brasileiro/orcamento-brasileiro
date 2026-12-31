"""Junta num arquivo só (resultados.json) os números que a página /analises/emendas-repasses mostra.

    python gera_resultados.py <pasta do estudo>     # docs/estudo-emendas-repasses, depois de `bash rodar.sh`

Rascunho: as contas ainda moram na pasta do estudo, fora do git. Antes de publicar, elas viram o comando
`uv run analise-emendas-repasses`, e este arquivo sai.
"""
import json, sys
from pathlib import Path
import duckdb

E = Path(sys.argv[1]).resolve(); D = E / 'dados'
r, t, b = (json.loads((D / f'{n}.json').read_text()) for n in ('resultados', 'testes', 'robustez'))
con = duckdb.connect()
SEM = "ibge not in ('5300108', '2605459')"          # Brasília e Fernando de Noronha não têm prefeitura comum


def soma(esfera, onde='true'):
    q = f"select dinheiro, sum(valor) / 1e9 from '{D}/valores.parquet' where esfera = '{esfera}' and {SEM} and {onde} group by all"
    return dict(con.execute(q).fetchall())


def linha(chave):
    x = r[chave]
    return {'total_bi': x['total_bi'], 'fatia': x['fatia'], 'por_morador': x['por_morador']}


def peso(partes):
    todo = sum(partes.values())
    return {'total_bi': round(todo, 1), 'de_cada_100': {k: round(100 * v / todo, 1) for k, v in partes.items()}}


ano = soma('Municipal', 'ano = 2025')
fpm = con.execute(f"select sum(fpm2025) / 1e9 from '{D}/cidades.parquet' where {SEM}").fetchall()[0][0]
dentro, estado, tamanho = t['metades: estado × tamanho'], t['igualado: estado'], t['igualado: estado × tamanho']
grupos = con.execute(f"""
  with o as (select *, sum(pop) over (order by renda, ibge rows unbounded preceding) - pop / 2 as meio, sum(pop) over () as todos
             from '{D}/cidades.parquet' where {SEM})
  select least(floor(5 * meio / todos), 4)::int as g, count(*), sum(pop), sum(renda * pop) / sum(pop) from o group by g order by g""").fetchall()

fundeb = con.execute(f"""
  with o as (select *, sum(pop) over (order by renda, ibge rows unbounded preceding) - pop / 2 as meio, sum(pop) over () as todos
             from '{D}/cidades.parquet' where {SEM}),
  g as (select ibge, least(floor(5 * meio / todos), 4)::int as g from o)
  select g, sum(valor) / 1e9 from '{D}/valores.parquet' join g using (ibge) where esfera = 'Municipal' and dinheiro = 'regra' and tipo = '00SB' group by g order by g""").fetchall()
total_fundeb = sum(v for _, v in fundeb)
# a parte do quinto mais pobre se o teto de hospitais do SUS contasse, inteiro, como escolha do governo
es, mac = r['escolha'], r['teto MAC']
com_mac = (es['fatia'][0] * es['total_bi'] + mac['fatia'][0] * mac['total_bi']) / (es['total_bi'] + mac['total_bi'])
# a parte do quinto mais pobre ano a ano, sem o arredondamento do estudo (33,5 viraria 34 sem ser)
por_ano = dict(((a, d), v) for a, d, v in con.execute(f"""
  with o as (select *, sum(pop) over (order by renda, ibge rows unbounded preceding) - pop / 2 as meio, sum(pop) over () as todos
             from '{D}/cidades.parquet' where {SEM}),
  g as (select ibge, least(floor(5 * meio / todos), 4)::int as g from o)
  select ano, case when dinheiro = 'emenda' then 'emendas' else 'escolha' end as d, 100 * sum(valor) filter (g = 0) / sum(valor)
  from '{D}/valores.parquet' join g using (ibge) where esfera = 'Municipal' and dinheiro in ('emenda', 'convenio', 'obra') group by all""").fetchall())

saida = {
    'atualizado_em': '2026-12-31', 'periodo': {'de': '2022-01', 'ate': '2026-11'},
    'grupos': [{'cidades': n, 'moradores': int(p), 'renda': round(v)} for _, n, p, v in grupos],
    'emendas': linha('emendas'), 'escolha': linha('escolha'), 'regra_sem_fpm': linha('regra (sem FPM)'), 'mac': {**linha('teto MAC'), 'escolha_se_contar': round(com_mac, 2)},
    'fpm_2025': linha('FPM 2025'), 'fundeb': {'total_bi': round(total_fundeb, 2), 'fatia': [round(100 * v / total_fundeb, 2) for _, v in fundeb]},
    'tipos': {k.strip(): linha(k) for k in (' individual (sem Pix)', ' Pix', ' bancada', ' comissão', ' relator', ' convênios', ' obras e equipamentos')},
    'faixa95': {'emendas': r['faixa95']['emendas'], 'escolha': r['faixa95']['escolha'], 'diferenca': r['faixa95']['emendas - escolha']},
    'parecidas': {k: {'valor': dentro[k][0], 'faixa95': dentro[k][1:]} for k in ('emendas', 'escolha')},
    'degraus': {k: [r[k]['fatia'][0], estado[k][0], tamanho[k][0]] for k in ('emendas', 'escolha')},
    'anos': [{'ano': int(a), 'emendas': round(por_ano[int(a), 'emendas'], 2), 'emendas_bi': x['emendas'][2], 'escolha': round(por_ano[int(a), 'escolha'], 2), 'escolha_bi': x['escolha'][2]} for a, x in r['anos'].items()],
    'peso_2025': peso({'fpm': fpm, 'regra': ano['regra'], 'mac': ano['mac'], 'emendas': ano['emenda'],
                       'escolha': ano['convenio'] + ano['obra'], 'outros': sum(v for k, v in ano.items() if k not in ('regra', 'mac', 'emenda', 'convenio', 'obra'))}),
    'testes': {k: {'emendas': v['emendas_Q1'], 'escolha': v['escolha_Q1'], 'emendas_parecidas': v['emendas_dentro'], 'escolha_parecidas': v['escolha_dentro']} for k, v in b.items() if isinstance(v, dict) and 'emendas_Q1' in v},
}
Path(__file__).with_name('resultados.json').write_text(json.dumps(saida, ensure_ascii=False, indent=1) + '\n')
print(json.dumps({k: saida[k] for k in ('grupos', 'faixa95', 'parecidas', 'degraus', 'peso_2025', 'fpm_2025', 'testes')}, ensure_ascii=False, indent=0))
