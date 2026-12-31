// CPF nunca vai para o aplicativo: node --test. Os números daqui são inventados.
import assert from "node:assert/strict";
import test from "node:test";
import { nomeSemCpf, semContato, semCpf, temContato, temCpf } from "../scripts/cpf.mjs";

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
test("como no site: sai depois de barra ou traço, e ficam dois números vizinhos, o pregão e o processo", () => {
  assert.equal(semCpf("Fulana de Tal, matrícula 12-3/123.456.789-09"), "Fulana de Tal, matrícula 12-3/");
  assert.equal(semCpf("Fulana de Tal, RG 1234567-12345678909"), "Fulana de Tal, RG 1234567");
  for (const t of ["Contrato 123456. 78909 pano de chão", "Protocolo 123456(78909,10)", "Itens 123456, 78909 e 3", "Certificado digital e-CPF, pregão 90001/2026", "Certificado e-CPF, convênio nº 123456789"]) { assert.equal(semCpf(t), t); assert.equal(temCpf(t), false, t); }
});
test("no nome de quem recebeu, sai também o CPF cortado e o telefone; a raiz do CNPJ e o CNPJ ficam", () => {
  for (const t of ["Fulana de Tal 123456789", "Fulana de Tal - 1234567890", "123.456.789 Fulana de Tal", "Fulana de Tal (123456789-0", "Fulana de Tal Pix Tel 912345678"]) assert.equal(nomeSemCpf(t), "Fulana de Tal", t);
  for (const t of ["12.345.678 Fulana de Tal", "Empresa Ltda 12.345.678/0001-95", "Escola 2 de Julho", "Posto 24"]) assert.equal(nomeSemCpf(t), t);
});
test("a conferência olha o dado inteiro, menos os endereços", () => {
  assert.equal(temCpf({ l: [["1", { a: "Fulana 12345678909" }]] }), true);
  assert.equal(temCpf({ x: '<a href="https://x.br/12345678909">portal</a>' }), false);
});
test("no meio de um texto, saem o celular, o telefone com o nome dele e o e-mail de alguém", () => {
  for (const [t, certo] of [
    ["Reforma da escola. Contato: (11) 98765-4321. Prazo de 90 dias", "Reforma da escola. Prazo de 90 dias"], ["Entrega na sede. Contato com Fulana de Tal: 11 987654321 - Pedido 123", "Entrega na sede - Pedido 123"],
    ["responsável: Fulana 1198765-4321", "responsável: Fulana"], ["Associação do Bairro - email: fulana@exemplo.com - telefone para contato 11 98765-4321", "Associação do Bairro"],
    ["Rua A, 10, telefone (11) 3456-7890, código 12345678", "Rua A, 10, código 12345678"], ["[(11) 98765-4321 · Código 12345678]", "[Código 12345678]"],
  ]) { assert.equal(temContato(t), true, t); assert.equal(semContato(t), certo); assert.equal(temContato(certo), false, certo); }
});
test("ficam o e-mail do órgão, o CNPJ, a conta do orçamento e os outros números", () => {
  for (const t of ["conselho@cidade.sp.gov.br", "CNPJ 12.345.678/0001-95", "Elemento 33903000000 material", "Processo 11.98765.4321/2025-01", "CEP 12345-678", "Pregão 12/2025, ata 98765", "de 2024 a 2025", "a cada 100 mil"]) { assert.equal(semContato(t), t); assert.equal(temContato(t), false, t); }
});
