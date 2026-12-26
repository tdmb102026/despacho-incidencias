package app.vigia.alarma;

import android.content.Context;
import android.content.SharedPreferences;

/** Ajustes guardados en el celular. */
final class Prefs {
    static final String ON = "on";            // alarma activada
    static final String CLAVE = "clave";      // texto que debe traer la notificación
    static final String VOLUMEN = "volumen";  // % del volumen de alarma
    static final String MAX_MIN = "maxMin";   // minutos máximos sonando
    static final String PAUSA_SEG = "pausaSeg"; // segundos sin volver a sonar tras DETENER
    static final String ULTIMO = "ultimo";    // registro de los últimos avisos vistos
    static final String TONO = "tono";        // tono elegido (vacío = alarma del celular)

    static SharedPreferences get(Context c) {
        return c.getApplicationContext().getSharedPreferences("vigia", Context.MODE_PRIVATE);
    }

    static boolean on(Context c) { return get(c).getBoolean(ON, true); }
    static String clave(Context c) { return get(c).getString(CLAVE, "Vigía EEASA"); }
    static int volumen(Context c) { return get(c).getInt(VOLUMEN, 100); }
    static int maxMin(Context c) { return get(c).getInt(MAX_MIN, 5); }
    static int pausaSeg(Context c) { return get(c).getInt(PAUSA_SEG, 20); }
    static String tono(Context c) { return get(c).getString(TONO, ""); }

    private Prefs() {}
}
