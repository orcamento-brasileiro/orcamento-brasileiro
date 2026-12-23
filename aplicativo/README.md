# Aplicativo de celular

A pessoa escolhe a cidade, vê o que chegou de emenda e em que a prefeitura gasta, e recebe um aviso quando chega algo novo. Por enquanto, só Android.

- **As telas** (`src/`) são páginas simples, sem framework, dentro do [Capacitor](https://capacitorjs.com).
- **Os dados** são um arquivo pequeno por cidade, feito por `uv run aplicativo` ([aplicativo.py](../pipeline/src/orcamento_pipeline/aplicativo.py)) e lido do bucket, em `explorador/aplicativo/v1/<código IBGE>.json`. Sem internet, o aplicativo mostra a última cópia e diz de que dia ela é.
- **O aviso** é feito pelo próprio aparelho: uma vez por dia ele baixa o arquivo da cidade e compara com o que já foi visto (`Conferir.java`, `Novidade.java`). Não há conta nem cadastro, e nenhum servidor nosso guarda quem usa ou que cidade escolheu. No máximo um aviso por semana.

## Rodar no computador

```bash
npm install
```

```bash
npm run dev
```

No computador, os dados vêm de `data/publico/aplicativo/v1/`; rode `uv run aplicativo` antes.

```bash
npm test
```

`node scripts/cidades.mjs` refaz a lista de cidades que vai dentro do aplicativo.

## Montar para Android

Precisa do Java 21 (`JAVA_HOME`) e do Android SDK (`ANDROID_HOME`).

```bash
npm run android
```

```bash
./android/gradlew -p android testDebugUnitTest assembleDebug
```

O arquivo fica em `android/app/build/outputs/apk/debug/`.

Para testar no aparelho com os dados do computador, monte com `VITE_DADOS=http://localhost:4377/dados npm run android`, deixe `npx vite --port 4377` ligado e rode `adb reverse tcp:4377 tcp:4377`. Só a versão de teste aceita esse endereço.

Na versão de teste, este comando faz o aplicativo esquecer um mês e conferir na hora, para o aviso aparecer com os dados de verdade:

```bash
adb shell am broadcast -n br.com.orcamentobrasileiro.app/.TestarAviso --es esquecer 2026-12
```
