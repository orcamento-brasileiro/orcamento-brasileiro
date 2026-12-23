// Ícones de quando o site é posto na tela do celular (public/icones/), a partir de public/favicon.svg.
// O desenho fica sobre o papel do site, sem transparência: o iPhone pinta o transparente de preto.
// Rodar só se a marca mudar:  node scripts/gerar-icones.mjs   (na pasta site)
import { mkdirSync, readFileSync } from "node:fs";
import sharp from "sharp";

const PAPEL = "#f7f4ec"; // --papel, em src/styles/global.css
const svg = readFileSync(new URL("../public/favicon.svg", import.meta.url));
const pasta = new URL("../public/icones/", import.meta.url).pathname;
mkdirSync(pasta, { recursive: true });

// largura = quanto da imagem o desenho ocupa. O Android recorta o "recortavel" em círculo, gota ou quadrado e só
// garante o círculo de 80% do meio: a marca precisa caber inteira nele.
for (const [nome, lado, largura] of [["icone-192", 192, 0.8], ["icone-512", 512, 0.8], ["recortavel-512", 512, 0.62], ["iphone-180", 180, 0.76]]) {
  const marca = await sharp(svg, { density: 600 }).trim().resize({ width: Math.round(lado * largura) }).toBuffer();
  await sharp({ create: { width: lado, height: lado, channels: 3, background: PAPEL } })
    .composite([{ input: marca }]).png({ compressionLevel: 9, palette: true }).toFile(`${pasta}${nome}.png`);
}
