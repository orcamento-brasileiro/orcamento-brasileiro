// CPF nunca vai para o aplicativo: node --test. Os números daqui são inventados.
import assert from "node:assert/strict";
import test from "node:test";
import { nomeSemCpf, semCpf, temCpf } from "../scripts/cpf.mjs";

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
test("depois da palavra CPF, sai o cortado, o errado e o escrito com espaços; o CNPJ fica", () => {
  for (const n of ["123.456.789 - 00", "nº 123 456 789,00", "123456789", "1234567890", "123.456.7890 12"]) { assert.equal(temCpf(`Fulana cpf ${n}`), true, n); assert.equal(semCpf(`Fulana cpf ${n}`), "Fulana", n); }
  assert.equal(semCpf("Fulana 123 - 456 - 789 - 09"), "Fulana");   // sem a palavra, só quando a conta dos dois últimos dígitos fecha
  for (const t of ["CPF/CNPJ 12.345.678/0001-95", "CPF 12345678", "Fulana 123 - 456 - 789 - 10"]) { assert.equal(semCpf(t), t); assert.equal(temCpf(t), false, t); }
});
test("no nome de quem recebeu, sai também o CPF cortado e o telefone; a raiz do CNPJ e o CNPJ ficam", () => {
  for (const t of ["Fulana de Tal 123456789", "Fulana de Tal - 1234567890", "123.456.789 Fulana de Tal", "Fulana de Tal (123456789-0", "Fulana de Tal Pix Tel 912345678"]) assert.equal(nomeSemCpf(t), "Fulana de Tal", t);
  for (const t of ["12.345.678 Fulana de Tal", "Empresa Ltda 12.345.678/0001-95", "Escola 2 de Julho", "Posto 24"]) assert.equal(nomeSemCpf(t), t);
});
test("a conferência olha o dado inteiro, menos os endereços", () => {
  assert.equal(temCpf({ l: [["1", { a: "Fulana 12345678909" }]] }), true);
  assert.equal(temCpf({ x: '<a href="https://x.br/12345678909">portal</a>' }), false);
});
