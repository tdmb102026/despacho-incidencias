package app.vigia.alarma;

import android.app.Notification;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import java.text.Normalizer;
import java.util.Locale;

/** Lee las notificaciones que llegan (Telegram, Plus, etc.) y prende la alarma si traen la palabra clave. */
public class AvisoListener extends NotificationListenerService {

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        if (sbn == null || getPackageName().equals(sbn.getPackageName())) return;
        if (!Prefs.on(this)) return;
        String clave = norm(Prefs.clave(this));
        if (clave.isEmpty()) return;

        Bundle e = sbn.getNotification().extras;
        StringBuilder sb = new StringBuilder();
        add(sb, e.getCharSequence(Notification.EXTRA_TITLE));
        add(sb, e.getCharSequence(Notification.EXTRA_TEXT));
        add(sb, e.getCharSequence(Notification.EXTRA_BIG_TEXT));
        add(sb, e.getCharSequence(Notification.EXTRA_SUB_TEXT));
        add(sb, e.getCharSequence(Notification.EXTRA_SUMMARY_TEXT));
        add(sb, e.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE));
        CharSequence[] lines = e.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
        if (lines != null) for (CharSequence l : lines) add(sb, l);
        add(sb, sbn.getNotification().tickerText);
        if (!norm(sb.toString()).contains(clave)) return;

        // Recién detenida: se ignoran las repeticiones del bot por unos minutos
        long pausa = Prefs.pausaMin(this) * 60_000L;
        if (System.currentTimeMillis() - AlarmPlayer.stoppedAt < pausa) return;

        CharSequence texto = e.getCharSequence(Notification.EXTRA_TEXT);
        AlarmPlayer.start(this, texto == null ? "" : texto.toString());
    }

    private static void add(StringBuilder sb, CharSequence cs) {
        if (cs != null) sb.append(cs).append('\n');
    }

    /** Minúsculas y sin tildes, para que "Vigía" y "VIGIA" cuenten igual. */
    static String norm(String s) {
        String n = Normalizer.normalize(s == null ? "" : s, Normalizer.Form.NFD);
        return n.replaceAll("\\p{M}", "").toLowerCase(Locale.ROOT).trim();
    }
}
