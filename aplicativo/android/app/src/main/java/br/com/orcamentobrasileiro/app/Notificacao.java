package br.com.orcamentobrasileiro.app;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;

final class Notificacao {

    static final String ROTA = "rota";
    private static final String CANAL = "novidades";

    private Notificacao() {}

    /** Mostra o aviso; devolve false quando o aparelho não deixa. */
    static boolean mostrar(Context c, Novidade n) {
        NotificationManagerCompat avisos = NotificationManagerCompat.from(c);
        NotificationChannel canal = new NotificationChannel(CANAL, c.getString(R.string.canal_novidades), NotificationManager.IMPORTANCE_DEFAULT);
        canal.setDescription(c.getString(R.string.canal_descricao));
        avisos.createNotificationChannel(canal);
        if (!avisos.areNotificationsEnabled()) return false;
        Intent abrir = new Intent(c, MainActivity.class).putExtra(ROTA, n.rota).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        try {
            avisos.notify(1, new NotificationCompat.Builder(c, CANAL)
                .setSmallIcon(R.drawable.ic_aviso)
                .setColor(ContextCompat.getColor(c, R.color.verde))
                .setContentTitle(n.titulo)
                .setContentText(n.texto)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(n.texto))
                .setContentIntent(PendingIntent.getActivity(c, 1, abrir, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE))
                .setAutoCancel(true)
                .build());
            return true;
        } catch (SecurityException semPermissao) {
            return false;
        }
    }
}
