/** Os indicadores que dá para comparar e ordenar. `contas`: vem da prestação de contas do ano (DCA), então os rankings
 *  só usam o ano de referência e deixam de fora quem tem número com cara de erro. */
const DCA = "SICONFI/Tesouro Nacional, contas anuais (DCA)", RGF = "Tesouro Nacional, Relatório de Gestão Fiscal", IDEB = "INEP, Ideb";
const SAUDE = "Ministério da Saúde, DATASUS", CENSO = "IBGE, Censo 2022", CGU = "CGU, Portal da Transparência", RFB = "Receita Federal";
const ALUNO = "SICONFI/Tesouro Nacional (gasto) dividido pelos alunos do Censo Escolar do INEP";

const lista = [
  ["gasto_por_morador", "Gasto total por morador", "R$", true, DCA],
  ["saude_por_morador", "Gasto em saúde por morador", "R$", true, DCA],
  ["educacao_por_morador", "Gasto em educação por morador", "R$", true, DCA],
  ["seguranca_por_morador", "Gasto em segurança por morador", "R$", true, DCA],
  ["assistencia_por_morador", "Gasto em assistência social por morador", "R$", true, DCA],
  ["urbanismo_por_morador", "Gasto em urbanismo (ruas, limpeza, iluminação) por morador", "R$", true, DCA],
  ["cultura_por_morador", "Gasto em cultura por morador", "R$", true, DCA],
  ["camara_por_morador", "Gasto com o Legislativo (câmara ou assembleia) por morador", "R$", true, DCA],
  ["saude_pct_do_gasto", "Parte do gasto que vai para a saúde", "%", true, DCA],
  ["educacao_pct_do_gasto", "Parte do gasto que vai para a educação", "%", true, DCA],
  ["receita_por_morador", "Receita por morador", "R$", true, DCA],
  ["receita_propria_pct", "Parte da receita que é arrecadada pelo próprio governo", "%", true, DCA],
  ["saldo_pct_da_receita", "Receita menos gasto, como parte da receita", "%", true, DCA],
  ["investimento_por_morador", "Investimento (obras e equipamentos) por morador", "R$", true, DCA],
  ["divida_pct_da_receita", "Dívida líquida como parte da receita corrente líquida", "%", false, RGF],
  ["pessoal_pct_da_receita", "Gasto com pessoal do Executivo como parte da receita corrente líquida", "%", false, RGF],
  ["gasto_por_aluno", "Gasto em educação dividido pelos alunos da rede própria", "R$", true, ALUNO],
  ["ideb_anos_iniciais", "Ideb da rede municipal, anos iniciais", "nota de 0 a 10", false, IDEB],
  ["ideb_anos_finais", "Ideb da rede municipal, anos finais", "nota de 0 a 10", false, IDEB],
  ["mortalidade_infantil", "Mortes antes de 1 ano por mil nascidos vivos", "por mil", false, SAUDE],
  ["homicidios_por_100_mil", "Homicídios por 100 mil moradores (só cidades com 100 mil ou mais)", "por 100 mil", false, SAUDE],
  ["agua_pct", "Moradores com água da rede", "%", false, CENSO],
  ["esgoto_pct", "Moradores com esgoto na rede", "%", false, CENSO],
  ["emendas_por_morador", "Emendas parlamentares pagas por morador", "R$", false, CGU],
  ["imposto_de_renda_por_morador", "Imposto de renda devido por morador", "R$", false, RFB],
] as const;

export type IdIndicador = (typeof lista)[number][0];
export interface Indicador { id: IdIndicador; nome: string; unidade: string; contas: boolean; fonte: string }
export const INDICADORES: Indicador[] = lista.map(([id, nome, unidade, contas, fonte]) => ({ id, nome, unidade, contas, fonte }));
export const IDS = lista.map((i) => i[0]) as [IdIndicador, ...IdIndicador[]];
export const indicador = (id: IdIndicador) => INDICADORES.find((i) => i.id === id)!;
