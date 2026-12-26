package app.vigia.alarma;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.VibrationEffect;
import android.os.Vibrator;

/** Hace sonar la alarma en bucle (canal de alarma) hasta DETENER o hasta el tiempo máximo. */
final class AlarmPlayer {
    static final String CANAL = "alarma_vigia";
    static final int NOTIF_ID = 7;

    private static MediaPlayer player;
    private static Vibrator vibrator;
    private static PowerManager.WakeLock wakeLock;
    private static final Handler handler = new Handler(Looper.getMainLooper());
    private static Context appCtx;
    private static final Runnable autoStop = () -> { if (appCtx != null) stop(appCtx, false); };

    static long stoppedAt = 0;
    static String lastText = "";

    static synchronized boolean isRinging() { return player != null; }

    static synchronized void start(Context c, String text) {
        if (player != null) return;
        appCtx = c.getApplicationContext();
        lastText = text == null ? "" : text;

        AudioManager am = (AudioManager) appCtx.getSystemService(Context.AUDIO_SERVICE);
        try {
            int max = am.getStreamMaxVolume(AudioManager.STREAM_ALARM);
            am.setStreamVolume(AudioManager.STREAM_ALARM, Math.max(1, max * Prefs.volumen(appCtx) / 100), 0);
        } catch (Exception ignored) { }

        player = new MediaPlayer();
        try {
            player.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build());
            player.setDataSource(appCtx, toneUri(appCtx));
            player.setLooping(true);
            player.prepare();
            player.start();
        } catch (Exception e) {
            // Si el tono elegido falla, se usa el sonido de notificación del sistema
            try {
                player.reset();
                player.setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build());
                player.setDataSource(appCtx, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION));
                player.setLooping(true);
                player.prepare();
                player.start();
            } catch (Exception ignored) { }
        }

        vibrator = (Vibrator) appCtx.getSystemService(Context.VIBRATOR_SERVICE);
        if (vibrator != null) {
            vibrator.vibrate(VibrationEffect.createWaveform(new long[]{0, 800, 400, 800, 400}, 0));
        }

        PowerManager pm = (PowerManager) appCtx.getSystemService(Context.POWER_SERVICE);
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "vigia:alarma");
        long maxMs = Prefs.maxMin(appCtx) * 60_000L;
        wakeLock.acquire(maxMs + 10_000L);

        showNotification(appCtx, lastText);
        handler.postDelayed(autoStop, maxMs);
    }

    /** byUser = true cuando se toca DETENER: entonces se pausa un rato para que las repeticiones del bot no la vuelvan a prender. */
    static synchronized void stop(Context c, boolean byUser) {
        handler.removeCallbacks(autoStop);
        if (player != null) {
            try { player.stop(); } catch (Exception ignored) { }
            player.release();
            player = null;
        }
        if (vibrator != null) { vibrator.cancel(); vibrator = null; }
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        wakeLock = null;
        stoppedAt = System.currentTimeMillis();
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        nm.cancel(NOTIF_ID);
        c.sendBroadcast(new Intent(AlarmActivity.ACTION_CLOSE).setPackage(c.getPackageName()));
    }

    private static Uri toneUri(Context c) {
        String t = Prefs.tono(c);
        if (!t.isEmpty()) return Uri.parse(t);
        Uri u = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM);
        if (u == null) u = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE);
        return u;
    }

    static void ensureChannel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel(CANAL) != null) return;
        NotificationChannel ch = new NotificationChannel(CANAL, "Alarma de la Vigía", NotificationManager.IMPORTANCE_HIGH);
        ch.setSound(null, null); // el sonido lo pone la app, en bucle
        ch.enableVibration(false);
        ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        nm.createNotificationChannel(ch);
    }

    private static void showNotification(Context c, String text) {
        ensureChannel(c);
        Intent open = new Intent(c, AlarmActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent full = PendingIntent.getActivity(c, 1, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent stop = PendingIntent.getBroadcast(c, 2, new Intent(c, StopReceiver.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification n = new Notification.Builder(c, CANAL)
                .setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
                .setContentTitle("🚨 ALARMA DE LA VIGÍA")
                .setContentText(text.isEmpty() ? "Toca para detener" : text)
                .setCategory(Notification.CATEGORY_ALARM)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOngoing(true)
                .setAutoCancel(false)
                .setFullScreenIntent(full, true)
                .setContentIntent(full)
                .setDeleteIntent(stop) // si borran la notificación, también se calla
                .addAction(new Notification.Action.Builder(null, "DETENER", stop).build())
                .build();
        try {
            c.getSystemService(NotificationManager.class).notify(NOTIF_ID, n);
        } catch (SecurityException ignored) { }
    }

    private AlarmPlayer() {}
}
