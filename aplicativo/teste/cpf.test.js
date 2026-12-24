// CPF nunca vai para o aplicativo: node --test. Os números daqui são inventados.
import assert from "node:assert/strict";
import test from "node:test";
import { semCpf, temCpf } from "../scripts/cpf.mjs";

test("sai o CPF colado no nome, com ou sem pontos", () => {
  assert.equal(semCpf("Fulana de Tal 12345678909"), "Fulana de Tal");
  assert.equal(semCpf("Fulana de Tal - Cpf. 123.456.789-09"), "Fulana de Tal");
  assert.equal(semCpf("paciente (Fulana de Tal 123.456.789-09) autorizado"), "paciente (Fulana de Tal) autorizado");
});
test("sai também o digitado errado, se está no formato de CPF", () => {
  assert.equal(semCpf("Fulana de Tal 123.456.789-00"), "Fulana de Tal");
});
test("ficam os outros números: processo, instalação, CNPJ, dinheiro", () => {
  for (const t of ["Processo 12345678900", "unidade 7.019.454.018-98", "CNPJ 26.746.227/0001-74", "R$ 123.456.789,09", "R$\u00a01.819"]) { assert.equal(semCpf(t), t); assert.equal(temCpf(t), false, t); }
});
test("a conferência olha o dado inteiro, menos os endereços", () => {
  assert.equal(temCpf({ l: [["1", { a: "Fulana 12345678909" }]] }), true);
  assert.equal(temCpf({ x: '<a href="https://x.br/12345678909">portal</a>' }), false);
});
