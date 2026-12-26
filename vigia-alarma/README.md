# Vigía Alarma (Android)

App pequeña que suena como despertador cuando llega una notificación de Telegram
(o Plus) que contiene la palabra clave (por defecto `EEASA`, el nombre del bot de la Vigía).
Funciona con el celular bloqueado y aunque Telegram esté silenciado. Pantalla roja con
botón **DETENER**.

El APK se compila solo en GitHub Actions al cambiar esta carpeta y se publica en:
https://github.com/tdmb102026/despacho-incidencias/releases/download/vigia-alarma/vigia-alarma.apk

La interfaz está hecha en código (sin layouts XML). La clave de firma no está en el
repositorio: la crea GitHub Actions la primera vez y la guarda en su caché.
