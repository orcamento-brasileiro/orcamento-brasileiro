/**
 * Algumas prefeituras mandam ao Tesouro só o total da receita, sem dizer quanto veio da União, do estado e do Fundeb.
 * Como a arrecadação própria é o que sobra depois dos repasses, ela sairia igual ao total, como se a prefeitura
 * arrecadasse tudo sozinha. Nenhuma prefeitura vive sem repasse (todas recebem o FPM): sem nenhum, falta a separação.
 */
import type { Contas } from "./contas";

export const separouOrigem = (c: Pick<Contas, "uniao" | "estado" | "fundeb">): boolean => c.uniao + c.estado + c.fundeb > 0;
