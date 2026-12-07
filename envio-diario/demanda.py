# -*- coding: utf-8 -*-
"""
Curva de carga EEASA + correo "Demanda EEASA" del dia anterior.

Uso (en C:\\bosnis):
    python demanda.py curva            -> crea la curva de AYER (desde el 4 de 4, hoja CECON1 columna V)
    python demanda.py correo           -> manda el correo con la curva adjunta
    python demanda.py todo             -> las dos cosas
    --prueba                           -> la curva se guarda en C:\\bosnis\\pruebas y el correo NO se envia
    --fecha 2026-11-07                 -> otra fecha
"""
from __future__ import print_function

import argparse
import base64
import datetime
import os
import subprocess
import sys
import time
import traceback

import bosnis
from bosnis import log, MESES, carpeta_existente, leer_claves, visibles, abrir_chrome
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

VERSION = "demanda v13"
AQUI = bosnis.AQUI
RAIZ_PARTES = r"D:\PARTES OPERACION CECON\MisDocumentos\excel\PARTES {Y}"
CARPETA_CURVAS = "DEMANDA EEASA CCND {Y}"            # dentro de PARTES {Y}, luego carpeta del MES
NOMBRE_CURVA = "Formato curva de carga EEASA %02d_%02d_ %d"
CARPETA_PRUEBAS = os.path.join(AQUI, "pruebas")

URL_OUTLOOK = "https://outlook.cloud.microsoft/mail/"
URLS_OUTLOOK = [URL_OUTLOOK, "https://outlook.office.com/mail/", "https://outlook.office365.com/mail/"]
PARA = ["ccnd@redenergia.gob.ec"]
CC = ["cguato@eeasa.com.ec", "dgutierrez@eeasa.com.ec"]
ASUNTO = "Demanda EEASA"
TEXTO = ("Estimados,\n\n"
         "Adjunto información solicitada sobre la demanda de la Empresa Eléctrica Ambato correspondiente al "
         "{fecha}.  Se indica que la información fue descargada de los medidores ION, los cuales almacenan "
         "información cada 15 minutos.\n\n")
DESPEDIDA = "Saludos Cordiales,"


# ---------------------------------------------------------------- curva
def partes(fecha):
    return RAIZ_PARTES.replace("{Y}", str(fecha.year))


def buscar_4de4(fecha):
    """PARTES {Y}\\AMBATO.. {Y}\\MM_MES {Y}\\DD MES {Y}.xls"""
    raiz = partes(fecha)
    mes = MESES[fecha.month - 1]
    nombre = "%02d %s %d" % (fecha.day, mes, fecha.year)
    for d in sorted(os.listdir(raiz)):
        if d.upper().startswith("AMBATO") and d.endswith(str(fecha.year)):
            carpeta = os.path.join(raiz, d, "%02d_%s %d" % (fecha.month, mes, fecha.year))
            r = bosnis.buscar_excel(carpeta, nombre) if os.path.isdir(carpeta) else None
            if r:
                return r
    raise RuntimeError("No encuentro el 4 de 4 '%s' en %s\\AMBATO...\\" % (nombre, raiz))


def carpeta_curvas(fecha):
    return os.path.join(partes(fecha), CARPETA_CURVAS.replace("{Y}", str(fecha.year)), MESES[fecha.month - 1])


def ruta_curva(fecha, ext=".xlsx"):
    return os.path.join(carpeta_curvas(fecha), NOMBRE_CURVA % (fecha.day, fecha.month, fecha.year) + ext)


def curva_existente(fecha):
    c = carpeta_curvas(fecha)
    base = NOMBRE_CURVA % (fecha.day, fecha.month, fecha.year)
    if os.path.isdir(c):
        for f in os.listdir(c):
            if os.path.splitext(f)[0] == base and not f.startswith("~$"):
                return os.path.join(c, f)
    return None


def plantilla(fecha):
    """La curva mas reciente que exista (este mes o los anteriores), sin contar la del mismo dia."""
    for atras in range(1, 40):
        d = fecha - datetime.timedelta(days=atras)
        r = curva_existente(d)
        if r:
            return r
    raise RuntimeError("No encuentro ninguna curva anterior en %s" % carpeta_curvas(fecha))


def hacer_curva(fecha, prueba, rehacer=False):
    origen = buscar_4de4(fecha)
    base = plantilla(fecha)
    ext = os.path.splitext(base)[1]
    if prueba:
        if not os.path.isdir(CARPETA_PRUEBAS):
            os.makedirs(CARPETA_PRUEBAS)
        destino = os.path.join(CARPETA_PRUEBAS, os.path.basename(ruta_curva(fecha, ext)))
        if os.path.exists(destino):
            os.remove(destino)
    else:
        ya = curva_existente(fecha)
        if ya and rehacer:
            log("Borro la curva anterior para crearla de nuevo: %s" % ya)
            os.remove(ya)
            ya = None
        if ya:
            log("La curva ya existe, no la toco: %s" % ya)
            return ya
        carpeta_existente(carpeta_curvas(fecha))
        destino = ruta_curva(fecha, ext)
    log("4 de 4: %s" % origen)
    log("Curva base: %s" % os.path.basename(base))
    p = subprocess.Popen(["cscript", "//nologo", os.path.join(AQUI, "curva.vbs"), origen, base, destino,
                          "Fecha: " + fecha.strftime("%d-%m-%Y"),
                          "Potencia Activa Total [MW] - " + fecha.strftime("%d/%m/%Y")],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    salida = p.communicate()[0].decode("cp1252", "replace").strip()
    log("Excel: %s" % salida)
    if p.returncode != 0 or not os.path.isfile(destino):
        raise RuntimeError("No se pudo crear la curva.")
    log("Curva guardada: %s" % destino)
    return destino


# ---------------------------------------------------------------- correo
def fecha_larga(fecha):
    return "%02d de %s de %d" % (fecha.day, MESES[fecha.month - 1].lower(), fecha.year)


def primero(driver, selectores):
    for css in selectores:
        e = visibles(driver, css)
        if e:
            return e[0]
    return None


def boton_texto(driver, textos):
    for b in visibles(driver, "button, [role=button], [role=menuitem]"):
        t = " ".join(((b.text or "") + " " + (b.get_attribute("aria-label") or "")).split()).lower()
        if any(x.lower() in t for x in textos):
            return b
    return None


def login_microsoft(driver, claves):
    """Pantalla de login de Microsoft (correo -> clave -> mantener sesion)."""
    if not claves.get("usuario") or not claves.get("clave"):
        return
    for _ in range(4):
        u = primero(driver, ["input[name=loginfmt]"])
        if u:
            u.clear()
            u.send_keys(claves["usuario"] + Keys.ENTER)
            time.sleep(4)
            continue
        c = primero(driver, ["input[name=passwd]"])
        if c:
            c.clear()
            c.send_keys(claves["clave"] + Keys.ENTER)
            time.sleep(5)
            continue
        si = primero(driver, ["#idSIButton9"])     # "Mantener la sesion iniciada?" -> Si
        if si and "kmsi" in (driver.page_source[:20000].lower() + driver.current_url.lower()):
            si.click()
            time.sleep(4)
            continue
        break


def entrar_outlook(driver):
    # El .75 a veces tarda mucho o da ERR_TIMED_OUT: se reintenta con varias
    # direcciones de Outlook durante 15 minutos.
    try:
        driver.set_page_load_timeout(120)
    except Exception:
        pass
    fin = time.time() + 900
    aviso = False
    intento = 0
    proxima_carga = 0
    while time.time() < fin:
        if time.time() >= proxima_carga:
            url = URLS_OUTLOOK[intento % len(URLS_OUTLOOK)]
            intento += 1
            log("Abriendo Outlook (%d): %s" % (intento, url))
            try:
                driver.get(url)
            except Exception:
                log("Outlook tarda en cargar, sigo esperando...")
            proxima_carga = time.time() + 180
            time.sleep(6)
        try:
            txt = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
        except Exception:
            txt = ""
        if "ERR_TIMED_OUT" in txt or "No se puede acceder" in txt or "can't be reached" in txt:
            log("Outlook no responde (tiempo agotado), reintento...")
            proxima_carga = 0
            time.sleep(5)
            continue
        bajo = txt.lower()
        if ("something went wrong" in bajo or "algo sali" in bajo) and ("refresh" in bajo or "actualizar" in bajo):
            log("Outlook dio error de red al cargar, pulso 'Refresh/Actualizar'...")
            boton = boton_texto(driver, ["refresh the application", "actualizar la aplic", "refresh", "actualizar"])
            try:
                if boton:
                    boton.click()
                else:
                    driver.refresh()
            except Exception:
                pass
            proxima_carga = time.time() + 180
            time.sleep(15)
            continue
        if boton_texto(driver, ["correo nuevo", "new mail", "nuevo correo"]):
            return
        try:
            login_microsoft(driver, leer_claves("correo"))
        except Exception:
            pass
        if not aviso:
            log("Outlook: si pide iniciar sesion, entra en la ventana de Chrome (15 minutos) y marca 'mantener sesion'.")
            aviso = True
        time.sleep(3)
    raise RuntimeError("No se pudo entrar a Outlook.")


JS_CAMPO = r"""
var et = arguments[0].map(function (x) { return x.toLowerCase(); });
var els = document.querySelectorAll('[contenteditable=true], input[role=combobox], input[type=text], [role=textbox], input:not([type])');
for (var i = 0; i < els.length; i++) {
  var e = els[i], r = e.getBoundingClientRect();
  if (!r.width || !r.height) continue;
  var al = (e.getAttribute('aria-label') || '').trim().toLowerCase();
  for (var j = 0; j < et.length; j++) {
    var t = et[j];
    if (al === t || al.indexOf(t + ' ') === 0 || al.indexOf(t + ':') === 0 || al.indexOf(t + ',') === 0) return e;
  }
}
return null;
"""


def escribir_destinos(driver, etiquetas, correos):
    # Outlook redibuja el formulario mientras carga: buscar con un solo script (no se "pierde" el elemento)
    # y si aun asi se pierde al escribir, se busca de nuevo y se reintenta
    fin = time.time() + 90
    ultimo = None
    while time.time() < fin:
        try:
            campo = driver.execute_script(JS_CAMPO, etiquetas)
            if not campo:
                time.sleep(3)
                continue
            campo.click()
            time.sleep(0.5)
            campo = driver.execute_script(JS_CAMPO, etiquetas) or campo
            for c in correos:
                campo.send_keys(c + ";")
                time.sleep(1.5)
            return
        except Exception as e:
            ultimo = e
            log("   el campo %s se movio mientras cargaba Outlook, lo busco de nuevo..." % etiquetas[0])
            time.sleep(3)
    try:
        vistos = driver.execute_script(
            "return Array.from(document.querySelectorAll('[contenteditable=true],input,[role=textbox]'))"
            ".map(function(e){return (e.getAttribute('aria-label')||'').slice(0,40);}).slice(0,12);")
        log("Campos visibles en Outlook: %s" % vistos)
    except Exception:
        pass
    raise RuntimeError("No encuentro el campo %s (%s)" % (etiquetas[0], ultimo or "no aparece"))


def cancelar_onedrive(driver):
    """Si sale 'Cargar en OneDrive' (subir y compartir vinculo) se cancela: queremos adjunto normal."""
    for d in visibles(driver, "[role=dialog], [role=alertdialog]"):
        t = (d.text or "").lower()
        if "cargar en" in t or "upload to" in t or "onedrive" in t:
            for b in d.find_elements_by_css_selector("button"):
                if (b.text or "").strip().lower() in ("cancelar", "cancel"):
                    b.click()
                    time.sleep(2)
                    return True
    return False


def adjunto_visible(driver, nombre):
    base = os.path.splitext(nombre)[0][:25]
    c = cuerpo(driver)
    todo = driver.find_element_by_tag_name("body").text or ""
    if "no se insert" in todo.lower() or "wasn't inserted" in todo.lower():
        return False                       # es el aviso de "no es imagen", no el adjunto
    zona = driver.find_elements_by_css_selector("[aria-label*='djunto'], [aria-label*='ttachment']")
    textos = " ".join((z.text or "") + " " + (z.get_attribute("aria-label") or "") for z in zona)
    return base in textos or base in (driver.find_element_by_tag_name("body").text or "").replace((c.text if c else ""), "")


def esperar_adjunto(driver, nombre, segundos):
    fin = time.time() + segundos
    while time.time() < fin:
        time.sleep(2)
        if cancelar_onedrive(driver):
            return False
        cerrar_aviso_imagen(driver)
        if adjunto_visible(driver, nombre):
            return True
    return False


def cerrar_aviso_imagen(driver):
    for b in visibles(driver, "button[aria-label='Cerrar'], button[aria-label='Close'], button[aria-label='Descartar']"):
        try:
            if "imagen" in (b.find_element_by_xpath("./..").text or "").lower():
                b.click()
        except Exception:
            pass


def input_del_clip(driver):
    """Aprieta Adjuntar archivo > Examinar este equipo, pero sin abrir la ventana de Windows:
    se atrapa el campo de archivo que Outlook usa para el adjunto normal."""
    driver.execute_script("""
        window.__fi = null;
        if (!window.__fiHook) {
            window.__fiHook = true;
            var o = HTMLInputElement.prototype.click;
            HTMLInputElement.prototype.click = function () {
                if (this.type === 'file') { window.__fi = this; return; }
                return o.apply(this, arguments);
            };
        }""")
    clip = primero(driver, ['button[aria-label="Adjuntar archivo"]', 'button[aria-label="Attach file"]',
                            'button[aria-label*="djuntar"]', 'button[aria-label*="ttach"]'])
    if not clip:
        log("   no encuentro el boton Adjuntar archivo")
        return None
    clip.click()
    time.sleep(2)
    if not driver.execute_script("return window.__fi"):
        op = boton_texto(driver, ["examinar este equipo", "browse this computer", "cargar desde este equipo",
                                  "este equipo", "this computer"])
        if op:
            op.click()
            time.sleep(2)
    return driver.execute_script("""
        var f = window.__fi;
        if (f && !f.isConnected) { f.style.display = 'none'; document.body.appendChild(f); }
        return f;""")


def adjuntar(driver, ruta):
    nombre = os.path.basename(ruta)
    try:
        f = input_del_clip(driver)
        if f:
            f.send_keys(ruta)
            if esperar_adjunto(driver, nombre, 30):
                log("Adjunto listo: %s" % nombre)
                return
            if esperar_adjunto(driver, nombre, 60):        # Outlook lento: darle mas tiempo antes de repetir
                log("Adjunto listo: %s" % nombre)
                return
            log("   el boton Adjuntar no funciono, pruebo otra forma")
    except Exception as e:
        log("   el boton del clip estaba tapado, pruebo otra forma de adjuntar (no es falla)")
    inputs = [i for i in driver.find_elements_by_css_selector("input[type=file]")
              if "image" not in (i.get_attribute("accept") or "")]
    log("Adjuntando (%d opciones)..." % len(inputs))
    for n, i in enumerate(inputs):
        if adjunto_visible(driver, nombre):
            log("Adjunto listo: %s" % nombre)
            return
        try:
            i.send_keys(ruta)
        except Exception:
            continue
        if esperar_adjunto(driver, nombre, 20):
            log("Adjunto listo: %s" % nombre)
            return
        log("   opcion %d no sirvio" % (n + 1))
    time.sleep(20)
    if adjunto_visible(driver, nombre):
        log("Adjunto listo: %s" % nombre)
        return
    # ultima opcion: soltar el archivo sobre el mensaje (como arrastrarlo)
    datos = base64.b64encode(open(ruta, "rb").read()).decode("ascii")
    driver.execute_script("""
        var b = atob(arguments[0]), a = new Uint8Array(b.length);
        for (var k = 0; k < b.length; k++) a[k] = b.charCodeAt(k);
        var f = new File([a], arguments[1], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
        var dt = new DataTransfer(); dt.items.add(f);
        var t = arguments[2];
        ['dragenter','dragover','drop'].forEach(function (n) {
            t.dispatchEvent(new DragEvent(n, {bubbles: true, cancelable: true, dataTransfer: dt}));
        });""", datos, nombre, cuerpo(driver))
    if esperar_adjunto(driver, nombre, 60):
        log("Adjunto listo: %s" % nombre)
        return
    raise RuntimeError("No aparecio el adjunto en el correo.")




def esperar_subida_adjunto(driver, segundos=300):
    """El adjunto aparece antes de terminar de subir: si se aplasta Enviar antes, Outlook no lo manda.
    Espera a que no haya barras de progreso ni textos de 'cargando' (hasta 5 minutos)."""
    log("Esperando a que termine de subir el adjunto...")
    time.sleep(10)
    fin = time.time() + segundos
    tranquilo = 0
    while time.time() < fin:
        try:
            ocupado = driver.execute_script(r"""
                var bars = Array.from(document.querySelectorAll('[role=progressbar], progress'))
                    .filter(function(e){var r=e.getBoundingClientRect();return r.width>0&&r.height>0;});
                var t = (document.body.innerText || '').toLowerCase();
                return bars.length > 0 || /cargando archivo|subiendo|uploading|carga en curso/.test(t);""")
        except Exception:
            ocupado = True
        tranquilo = 0 if ocupado else tranquilo + 1
        if tranquilo >= 3:                     # 3 revisiones seguidas sin nada subiendo
            log("Adjunto subido.")
            time.sleep(3)
            return
        time.sleep(3)
    log("OJO: el adjunto tardo mas de 5 minutos en subir; intento enviar igual.")

def quitar_adjunto_repetido(driver, nombre):
    """Si el archivo quedo adjunto 2 veces (Outlook lento), quita los sobrantes antes de enviar."""
    time.sleep(5)
    base = os.path.splitext(nombre)[0][:25].lower()
    for _ in range(3):
        quitar = [b for b in visibles(driver, "button[aria-label], [role=button][aria-label]")
                  if base in (b.get_attribute("aria-label") or "").lower()
                  and any(x in (b.get_attribute("aria-label") or "").lower() for x in ("quitar", "remove", "eliminar"))]
        if len(quitar) <= 1:
            return
        log("El adjunto quedo %d veces: quito uno." % len(quitar))
        try:
            quitar[-1].click()
        except Exception:
            return
        time.sleep(3)

def cuerpo(driver):
    return primero(driver, ['div[aria-label="Cuerpo del mensaje"]', 'div[aria-label="Message body"]',
                            'div[role=textbox][contenteditable=true]'])



def compose_cerrado(driver, segundos):
    fin = time.time() + segundos
    while time.time() < fin:
        time.sleep(3)
        if not primero(driver, ['input[aria-label="Agregar un asunto"]', 'input[aria-label="Add a subject"]',
                                'input[placeholder*="asunto"]', 'input[placeholder*="ubject"]']):
            return True
    return False


def esta_en_enviados(driver, desde):
    """Abre Elementos enviados y busca 'Demanda EEASA' con la hora de hoy (h:mm) desde que se aplasto Enviar."""
    horas = set()
    t = desde - datetime.timedelta(minutes=1)
    while t <= datetime.datetime.now() + datetime.timedelta(minutes=10):
        horas.add("%d:%02d" % (t.hour, t.minute))
        t += datetime.timedelta(minutes=1)
    base = driver.current_url.split("/mail/")[0] + "/mail/sentitems"
    fin = time.time() + 240
    while time.time() < fin:
        try:
            driver.get(base)
        except Exception:
            pass
        espera = time.time() + 60
        while time.time() < espera:
            time.sleep(4)
            try:
                filas = driver.execute_script(
                    "return Array.from(document.querySelectorAll('[role=option], [role=listitem], [role=row]'))"
                    ".slice(0, 8).map(function(e){return e.innerText;});") or []
            except Exception:
                filas = []
            for f in filas:
                if ASUNTO.lower() in (f or "").lower() and any(h in f for h in horas):
                    return True
        log("   todavia no aparece en Elementos enviados, reviso otra vez...")
    return False

def mandar_correo(fecha, archivo, prueba):
    if not CC:
        log("OJO: todavia no hay correos en CC (falta configurarlos).")
    driver = abrir_chrome()
    try:
        entrar_outlook(driver)
        boton_texto(driver, ["correo nuevo", "new mail", "nuevo correo"]).click()
        time.sleep(5)
        asunto = None
        fin = time.time() + 30
        while not asunto and time.time() < fin:
            asunto = primero(driver, ['input[aria-label="Agregar un asunto"]', 'input[aria-label="Add a subject"]',
                                      'input[placeholder*="asunto"]', 'input[placeholder*="ubject"]'])
            time.sleep(1)
        if not asunto:
            raise RuntimeError("No se abrio el correo nuevo.")
        escribir_destinos(driver, ["Para", "To"], PARA)
        if CC:
            if not primero(driver, ['div[aria-label="CC"][contenteditable=true]', 'div[aria-label="Cc"][contenteditable=true]']):
                b = boton_texto(driver, ["cc"])
                if b:
                    b.click()
                    time.sleep(1)
            escribir_destinos(driver, ["CC", "Cc"], CC)
        asunto.click()
        asunto.send_keys(ASUNTO)
        c = cuerpo(driver)
        if not c:
            raise RuntimeError("No encuentro el cuerpo del correo.")
        # la firma de Outlook carga unos segundos despues: esperarla antes de decidir si se pone la despedida
        fin = time.time() + 20
        while time.time() < fin and not (c.text or "").strip():
            time.sleep(1)
        time.sleep(3)
        tiene_firma = DESPEDIDA.lower() in (c.text or "").lower()
        c.click()
        c.send_keys(Keys.CONTROL + Keys.HOME)
        texto = TEXTO.format(fecha=fecha_larga(fecha)) + ("" if tiene_firma else DESPEDIDA + "\n")
        c.send_keys(texto)
        adjuntar(driver, archivo)
        esperar_subida_adjunto(driver)
        quitar_adjunto_repetido(driver, os.path.basename(archivo))
        if prueba:
            log("PRUEBA: el correo quedo listo pero NO se envio. Revisalo en Chrome.")
            try:
                bosnis.pausa("\nRevisa el correo en Chrome y presiona Enter (NO se envia)...")
            except Exception:
                pass
            return True
        # cerrar cualquier menu que haya quedado abierto (ej. el del clip: OneDrive / Examinar)
        for _ in range(3):
            ActionChains(driver).send_keys(Keys.ESCAPE).perform()
            time.sleep(0.7)
        b = primero(driver, ['button[aria-label="Enviar"]', 'button[aria-label="Send"]', 'button[title="Enviar"]'])
        if not b:
            b = boton_texto(driver, ["enviar"])
        try:
            b.click()
        except Exception:
            log("   algo tapaba el boton Enviar, lo aplasto directo")
            driver.execute_script("arguments[0].click();", b)
        inicio_envio = datetime.datetime.now()
        if not compose_cerrado(driver, 60):
            log("   la ventana del correo sigue abierta, pruebo Ctrl+Enter para enviar")
            try:
                c = cuerpo(driver)
                if c:
                    c.click()
                ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
            except Exception:
                pass
            if not compose_cerrado(driver, 60):
                raise RuntimeError("El correo NO se envio: la ventana del correo sigue abierta (queda en Borradores).")
        if not esta_en_enviados(driver, inicio_envio):
            raise RuntimeError("El correo NO aparece en Elementos enviados. Revisa Borradores y envialo a mano.")
        log("Correo enviado y comprobado en Elementos enviados: %s (CC %s)" % (", ".join(PARA), ", ".join(CC) or "-"))
        driver.quit()
        return True
    except Exception:
        log("ERROR correo:\n" + traceback.format_exc())
        log("Chrome queda abierto para que revises.")
        return False


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser()
    p.add_argument("que", choices=["curva", "correo", "todo"])
    p.add_argument("--fecha", help="AAAA-MM-DD (por defecto: ayer)")
    p.add_argument("--prueba", action="store_true")
    p.add_argument("--rehacer", action="store_true", help="borra la curva del dia y la vuelve a crear")
    a = p.parse_args()
    fecha = (datetime.datetime.strptime(a.fecha, "%Y-%m-%d").date() if a.fecha
             else datetime.date.today() - datetime.timedelta(days=1))
    if not os.path.isdir(bosnis.CARPETA_LOG):
        os.makedirs(bosnis.CARPETA_LOG)
    bosnis._log_file = open(os.path.join(bosnis.CARPETA_LOG, "demanda_%s.txt" % fecha), "a")
    log("==== %s %s %s %s====" % (VERSION, a.que, fecha, "(PRUEBA) " if a.prueba else ""))
    try:
        archivo = None
        if a.que in ("curva", "todo"):
            archivo = hacer_curva(fecha, a.prueba, a.rehacer)
        if a.que in ("correo", "todo"):
            if not archivo:
                archivo = curva_existente(fecha)
                if a.prueba:
                    p = os.path.join(CARPETA_PRUEBAS, os.path.basename(ruta_curva(fecha)))
                    if os.path.isfile(p):
                        archivo = p
                if not archivo or not os.path.isfile(archivo):
                    raise RuntimeError("No existe la curva del dia; corre primero: demanda.py curva")
            if not mandar_correo(fecha, archivo, a.prueba):
                return 1
        if a.prueba and archivo:
            try:
                os.startfile(archivo)
            except Exception:
                pass
    except Exception as e:
        log("ERROR: %s" % e)
        return 1
    log("==== FIN OK ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
