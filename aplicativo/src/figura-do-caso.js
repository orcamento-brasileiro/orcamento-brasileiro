import { desenho } from "./desenhos.js";
export const figura = ([nome, cor], classe = "") => desenho(nome, `cor-${cor} ${classe}`.trim());
