/**
 * Nomes de países em português, a partir do código de três letras que o FMI usa (o da ISO, com "KOS" para o
 * Kosovo). O nome vem do próprio Node (Intl.DisplayNames), que pede o código de duas letras: daí a tabela.
 * A tabela foi tirada da lista de países do Banco Mundial (api.worldbank.org/v2/country) em 01/12/2026.
 */
const DUAS_LETRAS: Record<string, string> = {
  ABW: "AW", AFG: "AF", AGO: "AO", ALB: "AL", AND: "AD", ARE: "AE", ARG: "AR", ARM: "AM", ATG: "AG", AUS: "AU",
  AUT: "AT", AZE: "AZ", BDI: "BI", BEL: "BE", BEN: "BJ", BFA: "BF", BGD: "BD", BGR: "BG", BHR: "BH", BHS: "BS",
  BIH: "BA", BLR: "BY", BLZ: "BZ", BOL: "BO", BRA: "BR", BRB: "BB", BRN: "BN", BTN: "BT", BWA: "BW", CAF: "CF",
  CAN: "CA", CHE: "CH", CHL: "CL", CHN: "CN", CIV: "CI", CMR: "CM", COD: "CD", COG: "CG", COL: "CO", COM: "KM",
  CPV: "CV", CRI: "CR", CYP: "CY", CZE: "CZ", DEU: "DE", DJI: "DJ", DMA: "DM", DNK: "DK", DOM: "DO", DZA: "DZ",
  ECU: "EC", EGY: "EG", ESP: "ES", EST: "EE", ETH: "ET", FIN: "FI", FJI: "FJ", FRA: "FR", FSM: "FM", GAB: "GA",
  GBR: "GB", GEO: "GE", GHA: "GH", GIN: "GN", GMB: "GM", GNB: "GW", GNQ: "GQ", GRC: "GR", GRD: "GD", GTM: "GT",
  GUY: "GY", HKG: "HK", HND: "HN", HRV: "HR", HTI: "HT", HUN: "HU", IDN: "ID", IND: "IN", IRL: "IE", IRN: "IR",
  IRQ: "IQ", ISL: "IS", ISR: "IL", ITA: "IT", JAM: "JM", JOR: "JO", JPN: "JP", KAZ: "KZ", KEN: "KE", KGZ: "KG",
  KHM: "KH", KIR: "KI", KNA: "KN", KOR: "KR", KOS: "XK", KWT: "KW", LAO: "LA", LBN: "LB", LBR: "LR", LBY: "LY",
  LCA: "LC", LIE: "LI", LKA: "LK", LSO: "LS", LTU: "LT", LUX: "LU", LVA: "LV", MAR: "MA", MDA: "MD", MDG: "MG",
  MDV: "MV", MEX: "MX", MHL: "MH", MKD: "MK", MLI: "ML", MLT: "MT", MMR: "MM", MNE: "ME", MNG: "MN", MOZ: "MZ",
  MRT: "MR", MUS: "MU", MWI: "MW", MYS: "MY", NAM: "NA", NER: "NE", NGA: "NG", NIC: "NI", NLD: "NL", NOR: "NO",
  NPL: "NP", NZL: "NZ", OMN: "OM", PAK: "PK", PAN: "PA", PER: "PE", PHL: "PH", PNG: "PG", POL: "PL", PRI: "PR",
  PRT: "PT", PRY: "PY", QAT: "QA", ROU: "RO", RUS: "RU", RWA: "RW", SAU: "SA", SDN: "SD", SEN: "SN", SLB: "SB",
  SLE: "SL", SLV: "SV", SMR: "SM", SRB: "RS", SSD: "SS", STP: "ST", SUR: "SR", SVK: "SK", SVN: "SI", SWE: "SE",
  SWZ: "SZ", SYC: "SC", TCD: "TD", TGO: "TG", THA: "TH", TJK: "TJ", TLS: "TL", TON: "TO", TTO: "TT", TUN: "TN",
  TUR: "TR", TUV: "TV", TZA: "TZ", UGA: "UG", UKR: "UA", URY: "UY", USA: "US", UZB: "UZ", VCT: "VC", VNM: "VN",
  VUT: "VU", ZAF: "ZA", ZMB: "ZM", ZWE: "ZW",
};

/** Onde o nome do Intl não é o de uso corrente no Brasil. */
const OUTRO_NOME: Record<string, string> = {
  COD: "República Democrática do Congo", HKG: "Hong Kong", MMR: "Mianmar", BFA: "Burkina Faso",
};

const nomes = new Intl.DisplayNames(["pt-BR"], { type: "region" });

/** "EGY" → "Egito". Código desconhecido volta como veio. */
export function nomePais(codigo: string): string {
  const duas = DUAS_LETRAS[codigo];
  return OUTRO_NOME[codigo] ?? (duas ? nomes.of(duas) ?? codigo : codigo);
}
