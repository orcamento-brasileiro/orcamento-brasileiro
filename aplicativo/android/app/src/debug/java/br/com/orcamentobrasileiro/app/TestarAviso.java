package br.com.orcamentobrasileiro.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import androidx.work.OneTimeWorkRequest;
import androidx.work.WorkManager;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Só na versão de teste: esquece um mês já visto e confere na hora, para o aviso dele aparecer com os dados de verdade.
 * adb shell am broadcast -n br.com.orcamentobrasileiro.app/.TestarAviso --es esquecer 2026-12
 */
public class TestarAviso extends BroadcastReceiver {

    @Override
    public void onReceive(Context c, Intent pedido) {
        SharedPreferences g = Conferir.guardado(c);
        String mes = pedido.getStringExtra("esquecer"), texto = g.getString("visto", null);
        if (mes != null && texto != null) {
            try {
                JSONObject visto = new JSONObject(texto);
                visto.getJSONObject("meses").remove(mes);
                g.edit().putString("visto", visto.toString()).remove("avisou").commit();
            } catch (JSONException erro) {
                return;
            }
        }
        WorkManager.getInstance(c).enqueue(OneTimeWorkRequest.from(Conferir.class));
    }
}
