// As contas de scripts/areas.mjs que não precisam do site: node --test
import assert from "node:assert/strict";
import test from "node:test";
import { avisosDasContas, noPresidio } from "../scripts/areas.mjs";

test("o posto que só atende presos não se confunde com o do bairro", () => {
  for (const t of ["Unidade Prisional", "UNIDADE DE SAUDE DO SISTEMA PRISIONAL", "Penitenciária Feminina", "Cadeia Pública de Lugar Nenhum", "Casa de Detenção", "Presídio Regional"]) assert.ok(noPresidio(t), t);
  for (const t of ["UBS Presidente Vargas", "Posto Maria Custódia", "UBS Vila do Presídio", "ESF Priscila de Tal", "Posto de Vacinação"]) assert.ok(!noPresidio(t), t);
});
test("o ano com a conta suspeita e o ano sem a conta são avisos diferentes", () => {
  const avisos = () => [{ tipo: "dado", anos: [{ ano: 2021, motivos: [{ tipo: "escala" }] }, { ano: 2023, motivos: [{ tipo: "falta" }] }, { ano: 2024, motivos: [{ tipo: "falta" }] }] }];
  const de = (ano) => avisosDasContas(avisos, { ibge: 1, ano });
  assert.deepEqual([...de(2022).suspeitos], [2021]);
  assert.equal(de(2022).texto, "A prefeitura não entregou ao Tesouro as contas de 2023 e 2024.");
  assert.equal(de(2021).texto, "Os números de 2021 podem estar errados nas contas que a prefeitura entregou. A prefeitura não entregou ao Tesouro as contas de 2023 e 2024.");
  assert.equal(avisosDasContas(avisos, { ibge: 1, ano: 2022 }, 2024).texto, "A prefeitura não entregou ao Tesouro as contas de 2023. As contas de 2024 que a prefeitura entregou ao Tesouro não fecham.");
  assert.deepEqual(avisosDasContas(() => [], { ibge: 1, ano: 2025 }), { suspeitos: new Set(), semEntregar: "", texto: "" });
});
