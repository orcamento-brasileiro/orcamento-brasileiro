/**
 * O Fundo Constitucional do DF: a União paga direto parte da saúde e da educação do Distrito Federal, além das polícias e
 * dos bombeiros. O dinheiro sai no orçamento federal (unidade 73901, na função "encargos especiais") e, quase sempre, não
 * entra na conta que o governo do DF entrega ao Tesouro (DCA). Sem dizer isso, as duas áreas parecem menores do que são.
 *
 * As exceções são 2015 e 2016: nesses dois anos a receita do DF traz o fundo em "Outras transferências da União" (R$ 6,1 e
 * R$ 5,3 bilhões, o mesmo valor da ação 0312), e o gasto em saúde e educação dá um salto. Conferido ano a ano, de 2014 a 2025,
 * nos Anexos I-C e I-E da DCA.
 *
 * O site mostra o valor do fundo ao lado, sem somar: parte dele paga aposentados, que na conta do DF ficam na previdência.
 * Este arquivo vai para o navegador (lib/ficha-html.ts e lib/comparar.ts): nada de ler dados aqui.
 */
import type { DocAno } from "./dados";
import { moedaExtenso } from "./formato";

const UNIDADE = "73901";
const AREA = /Serviços Públicos de (Saúde e Educação|Saúde|Educação) do Distrito Federal/;

export interface FundoDf {
  /** Empenhado no ano em cada área; zero nos anos em que o orçamento federal não separou as duas (2015 e 2016). */
  saude: number;
  educacao: number;
  /** As duas áreas juntas. */
  total: number;
  /** O DF lançou esse dinheiro na própria conta (2015 e 2016). */
  dentro: boolean;
}

/**
 * O que o fundo pagou de saúde e de educação no ano. `uniao` é tudo o que o DF declarou ter recebido da União: quando é
 * menos do que o fundo, o fundo não pode estar lá dentro.
 */
export function fundoDf(doc: DocAno | undefined, uniao: number | undefined): FundoDf | null {
  if (!doc || uniao === undefined) return null;
  const i = Object.fromEntries(doc.colunas.map((c, k) => [c, k]));
  const f: FundoDf = { saude: 0, educacao: 0, total: 0, dentro: false };
  for (const l of doc.linhas) {
    if (String(l[i.uo]) !== UNIDADE) continue;
    const area = AREA.exec(doc.dims.acao[String(l[i.acao])] ?? "")?.[1];
    if (!area) continue;
    const v = Number(l[i.empenhado]) || 0;
    f.total += v;
    if (area === "Saúde") f.saude += v;
    if (area === "Educação") f.educacao += v;
  }
  return f.total > 0 ? { ...f, dentro: uniao >= f.total } : null;
}

const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const porMorador = (v: number, pop: number) => `R$ ${nf0.format(Math.round(v / pop))} por morador`;

/** O aviso dos cartões de gasto do DF, em HTML. */
export function avisoFundoHtml(f: FundoDf, ano: number, pop: number): string {
  if (f.dentro) {
    return `Em ${ano}, o governo do DF pôs nestas contas os <strong>${moedaExtenso(f.total)}</strong> que a União pagou de saúde e educação pelo
      Fundo Constitucional do DF. Na maioria dos anos, esse dinheiro fica de fora. Por isso o gasto de ${ano} parece maior.`;
  }
  return `A União também paga direto parte da saúde e da educação do Distrito Federal, pelo Fundo Constitucional do DF. Esse dinheiro não está
    nestas contas, por isso as duas áreas parecem menores do que são. Em ${ano}, foram mais <strong>${moedaExtenso(f.saude)}</strong> para a saúde
    (${porMorador(f.saude, pop)}) e <strong>${moedaExtenso(f.educacao)}</strong> para a educação (${porMorador(f.educacao, pop)}).`;
}

/**
 * De onde vem o valor do fundo, e por que ele não é somado. As partes de aposentadorias e pensões são de 2025 (elementos 01 e
 * 03 da execução da despesa, Portal da Transparência: R$ 2,0 de R$ 8,0 bilhões na saúde e R$ 3,2 de R$ 5,4 na educação).
 */
export const METODO_FUNDO = `O valor do Fundo Constitucional do DF é o empenhado no orçamento federal (Portal da Transparência). Ele aparece ao lado, sem somar,
  porque uma parte paga aposentados e pensionistas: em 2025, R$ 25 de cada R$ 100 do dinheiro da saúde e R$ 60 de cada R$ 100 do da educação.
  O fundo também paga as polícias e os bombeiros.`;
