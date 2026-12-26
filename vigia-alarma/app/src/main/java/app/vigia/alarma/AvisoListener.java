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
        // Solo Telegram y sus versiones (Plus, Nekogram, etc.): un contacto de WhatsApp con "EEASA" no cuenta
        String pkg = sbn.getPackageName();
        if (!esTelegram(pkg)) return;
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
        boolean coincide = norm(sb.toString()).contains(clave);

        // Recién detenida: se ignoran las repeticiones del bot por unos segundos
        long pausa = Prefs.pausaSeg(this) * 1000L;
        boolean enPausa = System.currentTimeMillis() - AlarmPlayer.stoppedAt < pausa;
        String resultado = !coincide ? "sin la palabra clave" : enPausa ? "en pausa tras DETENER" : AlarmPlayer.isRinging() ? "ya estaba sonando" : "SONÓ";
        registrar(pkg, sb.toString(), resultado);
        if (!coincide || enPausa) return;

        CharSequence texto = e.getCharSequence(Notification.EXTRA_TEXT);
        AlarmPlayer.start(this, texto == null ? "" : texto.toString());
    }

    static boolean esTelegram(String pkg) {
        String p = pkg.toLowerCase(Locale.ROOT);
        return p.contains("telegram") || p.contains("challegram") || p.contains("nekogram") || p.contains("nekox");
    }

    /** Guarda los últimos 8 avisos vistos para mostrarlos en la app (sirve para revisar fallas). */
    private void registrar(String pkg, String texto, String resultado) {
        String hora = new java.text.SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(new java.util.Date());
        String linea = hora + " · " + resultado + " · " + pkg.replace("org.telegram.", "") + " · "
                + texto.replace('\n', ' ').trim();
        if (linea.length() > 140) linea = linea.substring(0, 140) + "…";
        String prev = Prefs.get(this).getString(Prefs.ULTIMO, "");
        String[] old = prev.isEmpty() ? new String[0] : prev.split("\n");
        StringBuilder out = new StringBuilder(linea);
        for (int i = 0; i < Math.min(7, old.length); i++) out.append('\n').append(old[i]);
        Prefs.get(this).edit().putString(Prefs.ULTIMO, out.toString()).apply();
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
