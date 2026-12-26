package app.vigia.alarma;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

/** Ajustes y permisos. */
public class MainActivity extends Activity {
    private static final int PICK_TONE = 10;

    private Button stopBtn;
    private final android.os.Handler ui = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable tick = new Runnable() { public void run() { refreshStop(); ui.postDelayed(this, 1000); } };

    private void refreshStop() { stopBtn.setVisibility(AlarmPlayer.isRinging() ? View.VISIBLE : View.GONE); }

    @Override
    protected void onPause() { super.onPause(); ui.removeCallbacks(tick); }

    private TextView permNotif, permAvisos, permPantalla, permBateria, tonoTxt, registro;
    private LinearLayout root;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        AlarmPlayer.ensureChannel(this);
        SharedPreferences p = Prefs.get(this);

        ScrollView sv = new ScrollView(this);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(16);
        root.setPadding(pad, pad, pad, pad);
        sv.addView(root);

        heading("Vigía Alarma");
        note("Suena como despertador cuando llega un aviso de Telegram con la palabra clave, aunque el celular esté bloqueado o Telegram silenciado.");

        stopBtn = new Button(this);
        stopBtn.setText("DETENER ALARMA");
        stopBtn.setTextSize(26);
        stopBtn.setTextColor(Color.WHITE);
        stopBtn.setBackgroundColor(Color.rgb(183, 28, 28));
        stopBtn.setOnClickListener(v -> { AlarmPlayer.stop(this, true); refreshStop(); });
        root.addView(stopBtn, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(110)));

        heading("Permisos (una sola vez)");
        permNotif = status();
        button("1. Dar acceso a notificaciones", v ->
                startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)));
        permAvisos = status();
        button("2. Permitir avisos de esta app", v -> {
            if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        });
        permPantalla = status();
        button("3. Permitir pantalla completa", v -> {
            if (Build.VERSION.SDK_INT >= 34)
                startActivity(new Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:" + getPackageName())));
        });
        permBateria = status();
        button("4. Quitar ahorro de batería", v -> {
            try {
                startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + getPackageName())));
            } catch (Exception e) {
                startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
            }
        });

        heading("Ajustes");
        Switch on = new Switch(this);
        on.setText("Alarma activada");
        on.setTextSize(18);
        on.setChecked(Prefs.on(this));
        on.setOnCheckedChangeListener((x, c) -> p.edit().putBoolean(Prefs.ON, c).apply());
        root.addView(on);

        note("Palabra que debe traer el aviso (el nombre del bot):");
        EditText clave = new EditText(this);
        clave.setText(Prefs.clave(this));
        clave.setSingleLine(true);
        clave.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b2, int c) { }
            public void onTextChanged(CharSequence s, int a, int b2, int c) { }
            public void afterTextChanged(Editable s) { p.edit().putString(Prefs.CLAVE, s.toString()).apply(); }
        });
        root.addView(clave);

        slider("Volumen", "%", 10, 100, Prefs.volumen(this), Prefs.VOLUMEN);
        slider("Suena como máximo", "min", 1, 30, Prefs.maxMin(this), Prefs.MAX_MIN);
        slider("Después de DETENER, no volver a sonar por", "s", 0, 120, Prefs.pausaSeg(this), Prefs.PAUSA_SEG);

        tonoTxt = status();
        button("Elegir tono", v -> {
            Intent i = new Intent(RingtoneManager.ACTION_RINGTONE_PICKER);
            i.putExtra(RingtoneManager.EXTRA_RINGTONE_TYPE, RingtoneManager.TYPE_ALARM);
            i.putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_SILENT, false);
            i.putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_DEFAULT, true);
            String t = Prefs.tono(this);
            if (!t.isEmpty()) i.putExtra(RingtoneManager.EXTRA_RINGTONE_EXISTING_URI, Uri.parse(t));
            startActivityForResult(i, PICK_TONE);
        });

        heading("Probar");
        button("Probar alarma", v -> {
            AlarmPlayer.start(this, "Prueba de la alarma");
            startActivity(new Intent(this, AlarmActivity.class));
        });
        note("Para probar todo junto: en la Vigía toca \"Enviar prueba\" de Telegram con este celular bloqueado.");

        heading("Últimos avisos de Telegram");
        registro = status();
        registro.setTextSize(13);
        button("Actualizar", v -> mostrarRegistro());

        setContentView(sv);
    }

    @Override
    protected void onResume() {
        super.onResume();
        boolean listener = hasListenerAccess();
        mark(permNotif, listener, "Acceso a notificaciones");
        if (listener) NotificationListenerService.requestRebind(new ComponentName(this, AvisoListener.class));
        boolean avisos = Build.VERSION.SDK_INT < 33 || checkSelfPermission("android.permission.POST_NOTIFICATIONS") == PackageManager.PERMISSION_GRANTED;
        mark(permAvisos, avisos, "Avisos de la app");
        boolean pantalla = Build.VERSION.SDK_INT < 34 || getSystemService(NotificationManager.class).canUseFullScreenIntent();
        mark(permPantalla, pantalla, "Pantalla completa");
        boolean bateria = getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName());
        mark(permBateria, bateria, "Sin ahorro de batería");
        String t = Prefs.tono(this);
        String name = "Alarma del celular";
        if (!t.isEmpty()) {
            try { name = RingtoneManager.getRingtone(this, Uri.parse(t)).getTitle(this); } catch (Exception ignored) { }
        }
        tonoTxt.setText("Tono: " + name);
        mostrarRegistro();
        ui.removeCallbacks(tick); ui.post(tick);
    }

    private void mostrarRegistro() {
        String r = Prefs.get(this).getString(Prefs.ULTIMO, "");
        registro.setText(r.isEmpty() ? "Todavía no llega ningún aviso de Telegram." : r);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == PICK_TONE && res == RESULT_OK && data != null) {
            Uri u = data.getParcelableExtra(RingtoneManager.EXTRA_RINGTONE_PICKED_URI);
            Prefs.get(this).edit().putString(Prefs.TONO, u == null ? "" : u.toString()).apply();
        }
    }

    private boolean hasListenerAccess() {
        String flat = Settings.Secure.getString(getContentResolver(), "enabled_notification_listeners");
        return flat != null && flat.contains(getPackageName());
    }

    private void mark(TextView tv, boolean ok, String what) {
        tv.setText((ok ? "✔ " : "✖ ") + what + (ok ? "" : " (falta)"));
        tv.setTextColor(ok ? Color.rgb(46, 160, 67) : Color.rgb(229, 57, 53));
    }

    private void heading(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(22);
        t.setPadding(0, dp(18), 0, dp(6));
        root.addView(t);
    }

    private void note(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(15);
        t.setPadding(0, dp(4), 0, dp(4));
        root.addView(t);
    }

    private TextView status() {
        TextView t = new TextView(this);
        t.setTextSize(16);
        t.setPadding(0, dp(10), 0, 0);
        root.addView(t);
        return t;
    }

    private void button(String s, View.OnClickListener l) {
        Button btn = new Button(this);
        btn.setText(s);
        btn.setAllCaps(false);
        btn.setOnClickListener(l);
        root.addView(btn);
    }

    private void slider(String label, String unit, int min, int max, int value, String key) {
        TextView t = new TextView(this);
        t.setTextSize(16);
        t.setPadding(0, dp(12), 0, 0);
        t.setText(label + ": " + value + " " + unit);
        root.addView(t);
        SeekBar sb = new SeekBar(this);
        sb.setMax(max - min);
        sb.setProgress(value - min);
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int prog, boolean fromUser) {
                int v = prog + min;
                t.setText(label + ": " + v + " " + unit);
                Prefs.get(MainActivity.this).edit().putInt(key, v).apply();
            }
            public void onStartTrackingTouch(SeekBar s) { }
            public void onStopTrackingTouch(SeekBar s) { }
        });
        root.addView(sb);
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
