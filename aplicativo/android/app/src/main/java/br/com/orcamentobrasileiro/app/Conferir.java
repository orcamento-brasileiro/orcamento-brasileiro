package br.com.orcamentobrasileiro.app;

import android.content.Context;
import android.content.SharedPreferences;
import androidx.annotation.NonNull;
import androidx.work.Constraints;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Uma vez por dia, com internet, baixa o arquivo da cidade escolhida e avisa se chegou algo novo. É o próprio aparelho que confere: o site
 * não sabe quem usa o aplicativo nem que cidade cada um escolheu.
 */
public class Conferir extends Worker {

    static final String GUARDADO = "avisos";
    private static final String TAREFA = "conferir-cidade";
    private static final long SEMANA = TimeUnit.DAYS.toMillis(7);
    private static final int MAIOR_ARQUIVO = 1_000_000;

    public Conferir(@NonNull Context contexto, @NonNull WorkerParameters parametros) {
        super(contexto, parametros);
    }

    static SharedPreferences guardado(Context c) {
        return c.getSharedPreferences(GUARDADO, Context.MODE_PRIVATE);
    }

    static void ligar(Context c) {
        PeriodicWorkRequest pedido = new PeriodicWorkRequest.Builder(Conferir.class, 24, TimeUnit.HOURS)
            .setConstraints(new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build();
        WorkManager.getInstance(c).enqueueUniquePeriodicWork(TAREFA, ExistingPeriodicWorkPolicy.UPDATE, pedido);
    }

    static void desligar(Context c) {
        WorkManager.getInstance(c).cancelUniqueWork(TAREFA);
    }

    @NonNull
    @Override
    public Result doWork() {
        Context c = getApplicationContext();
        SharedPreferences g = guardado(c);
        String ibge = g.getString("ibge", null);
        if (ibge == null) return Result.success();
        try {
            JSONObject doc = baixar(g.getString("base", "") + "/" + ibge + ".json?d=" + new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date()));
            if (!ibge.equals(doc.getString("ibge"))) return Result.success();
            conferir(c, doc);
            return Result.success();
        } catch (IOException erro) {
            return getRunAttemptCount() < 3 ? Result.retry() : Result.success();
        } catch (JSONException erro) {
            return Result.success();   // arquivo estragado: fica para amanhã
        }
    }

    private static void conferir(Context c, JSONObject doc) throws JSONException {
        SharedPreferences g = guardado(c);
        String texto = g.getString("visto", null);
        JSONObject visto = texto == null ? null : new JSONObject(texto);
        if (visto == null || !visto.getString("ibge").equals(doc.getString("ibge"))) {
            guardarVisto(g, doc);   // a primeira vez só marca o ponto de partida
            return;
        }
        // No máximo um aviso por semana. O que chegar nesse meio-tempo entra na conta do próximo.
        long passou = System.currentTimeMillis() - g.getLong("avisou", 0);
        if (passou >= 0 && passou < SEMANA) return;
        Novidade n = Novidade.comparar(visto, doc, g.getBoolean("emendas", false), g.getBoolean("contas", false));
        if (n == null || !Notificacao.mostrar(c, n)) return;
        guardarVisto(g, doc);
        g.edit().putLong("avisou", System.currentTimeMillis()).apply();
    }

    static void guardarVisto(SharedPreferences g, JSONObject doc) throws JSONException {
        g.edit().putString("visto", Novidade.resumo(doc).toString()).apply();
    }

    private static JSONObject baixar(String endereco) throws IOException, JSONException {
        HttpURLConnection con = (HttpURLConnection) new URL(endereco).openConnection();
        con.setConnectTimeout(15_000);
        con.setReadTimeout(20_000);
        try {
            if (con.getResponseCode() != 200) throw new IOException("resposta " + con.getResponseCode());
            ByteArrayOutputStream tudo = new ByteArrayOutputStream();
            byte[] parte = new byte[16_384];
            try (InputStream entrada = con.getInputStream()) {
                for (int n; (n = entrada.read(parte)) > 0; ) {
                    tudo.write(parte, 0, n);
                    if (tudo.size() > MAIOR_ARQUIVO) throw new IOException("arquivo grande demais");
                }
            }
            return new JSONObject(new String(tudo.toByteArray(), StandardCharsets.UTF_8));
        } finally {
            con.disconnect();
        }
    }
}
