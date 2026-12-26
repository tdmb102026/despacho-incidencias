package app.vigia.alarma;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Botón DETENER de la notificación. */
public class StopReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        AlarmPlayer.stop(context, true);
    }
}
