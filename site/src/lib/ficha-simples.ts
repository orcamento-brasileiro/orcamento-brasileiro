/** O que cada parte leva de R$ 100, em reais inteiros que somam 100 (o maior resto ganha o que falta). */
export function cemReais(partes: number[]): number[] {
  const total = partes.reduce((s, x) => s + x, 0) || 1;
  const bruto = partes.map((x) => (x / total) * 100), n = bruto.map(Math.floor);
  const faltam = 100 - n.reduce((s, x) => s + x, 0);
  bruto.map((x, i) => [x - Math.floor(x), i] as const).sort((a, b) => b[0] - a[0]).slice(0, faltam).forEach(([, i]) => n[i]++);
  return n;
}
