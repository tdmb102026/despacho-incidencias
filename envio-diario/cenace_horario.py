# -*- coding: utf-8 -*-
"""GestionEmpresas Semanal (nube de CENACE): llena cada hora la columna
"Desconexion por distribuidora MWh" de la hoja E.E.AMBATO con el valor |R - Ref|
de DemandaMaxima (Resumen > Detalle horario del rango), solo cuando el dato ya
paso de rojo (provisional) a negro (listo).

Uso:  python cenace_horario.py            (pide el link; Enter = el de la semana guardado)
      python cenace_horario.py --prueba   (lee y muestra lo que escribiria, sin escribir)
"""
from __future__ import print_function

import argparse
import configparser
import datetime
import os
import re
import subprocess
import sys
import time

from selenium import webdriver
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

import bosnis
from bosnis import log, leer_claves, login_automatico, visibles
from curva_vivo import candado_vivo

VERSION = "cenace horario v7"
AQUI = bosnis.AQUI
PERFIL = os.path.join(AQUI, "perfil-cenace")
URL_CURVAS = "http://172.20.18.45:666/curvas"
HOJA = "E.E.AMBATO"
CADA = 5 * 60            # revisar cada 5 minutos


# ---------------------------------------------------------------- Chrome
def abrir():
    try:
        subprocess.call('wmic process where "name=\'chrome.exe\' and commandline like \'%%perfil-cenace%%\'" call terminate',
                        shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
    except Exception:
        pass
    op = webdriver.ChromeOptions()
    op.add_argument("--user-data-dir=" + PERFIL)
    op.add_argument("--window-size=1500,950")
    op.add_argument("--disable-gpu")
    op.add_argument("--disable-background-timer-throttling")
    op.add_argument("--disable-renderer-backgrounding")
    op.add_argument("--log-level=3")
    op.add_experimental_option("excludeSwitches", ["enable-logging"])
    op.add_experimental_option("detach", True)
    d = webdriver.Chrome(executable_path=bosnis.CHROMEDRIVER, chrome_options=op)
    d.set_page_load_timeout(120)
    return d


# ---------------------------------------------------------------- link y clave (credenciales.ini, seccion [nube])
def guardar_link(link):
    c = configparser.ConfigParser()
    c.read(bosnis.ARCHIVO_CLAVES, encoding="utf-8")
    if not c.has_section("nube"):
        c.add_section("nube")
    c.set("nube", "link", link)
    with open(bosnis.ARCHIVO_CLAVES, "w", encoding="utf-8") as f:
        c.write(f)


def pedir_link():
    guardado = leer_claves("nube").get("link", "")
    print("")
    print("Pega el link del GestionEmpresas Semanal de CENACE (clic derecho > Pegar) y Enter.")
    if guardado:
        print("Si es el mismo de esta semana, solo presiona Enter: %s" % guardado)
    link = input("Link: ").strip()
    if not link:
        link = guardado
    if not link.startswith("http"):
        raise RuntimeError("No hay link del GestionEmpresas.")
    if link != guardado:
        guardar_link(link)
    return link


# ---------------------------------------------------------------- DemandaMaxima
JS_TABLA = r"""
var tit = null;
document.querySelectorAll('body *').forEach(function(e){
  if (!tit && e.children.length === 0 && /Detalle horario del rango/i.test(e.textContent)) tit = e;
});
if (!tit) return {error: 'no encuentro el titulo "Detalle horario del rango"'};
var tabla = null;
document.querySelectorAll('table').forEach(function(t){
  if (!tabla && (tit.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING)) tabla = t;
});
if (!tabla) return {error: 'no hay <table> despues del titulo', muestra: tit.parentElement.parentElement.outerHTML.slice(0, 3000)};
// grilla con colspan/rowspan
var grid = [], filas = tabla.querySelectorAll('tr');
for (var r = 0; r < filas.length; r++) {
  grid[r] = grid[r] || [];
  var c = 0;
  var celdas = filas[r].children;
  for (var k = 0; k < celdas.length; k++) {
    while (grid[r][c]) c++;
    var td = celdas[k], cs = td.colSpan || 1, rs = td.rowSpan || 1;
    var col = getComputedStyle(td).color;
    var hijo = td.querySelector('span,div,b,strong');
    if (hijo) col = getComputedStyle(hijo).color + '|' + col;
    var info = {t: (td.innerText || '').replace(/\s+/g, ' ').trim(), color: col, th: td.tagName === 'TH'};
    for (var i = 0; i < rs; i++) for (var j = 0; j < cs; j++) {
      grid[r + i] = grid[r + i] || [];
      grid[r + i][c + j] = info;
    }
    c += cs;
  }
}
return {grid: grid.map(function(f){ return f.map(function(x){ return x ? [x.t, x.color, x.th] : ['', '', false]; }); })};
"""


def es_rojo(color):
    for m in re.finditer(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", color or ""):
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if r > 150 and g < 110 and b < 110:
            return True
    return False


def numero(texto):
    t = (texto or "").replace(",", "").replace("−", "-").strip()
    try:
        return float(t)
    except ValueError:
        return None


def entrar_demanda(driver):
    driver.get(URL_CURVAS)
    time.sleep(6)
    if visibles(driver, "input[type=password]"):
        login_automatico(driver, leer_claves("demanda"), False)
        time.sleep(4)
        driver.get(URL_CURVAS)
        time.sleep(6)
    abrir_resumen(driver)


def abrir_resumen(driver):
    """Clic en 'Resumen - Ejecutiva SUBT' de la Biblioteca de comparaciones y esperar la tabla horaria."""
    fin = time.time() + 240
    clic = False
    while time.time() < fin:
        if driver.execute_script("return /Detalle horario del rango/i.test(document.body.innerText)"):
            time.sleep(4)
            return
        if not clic:
            for b in visibles(driver, "button, a, div[role=button], div, li"):
                t = (b.text or "").strip().lower()
                if t.startswith("resumen") and len(t) < 40:
                    try:
                        b.click()
                        clic = True
                        log("DemandaMaxima: abri 'Resumen'.")
                    except Exception:
                        pass
                    break
        if visibles(driver, "input[type=password]"):
            log("DemandaMaxima pide iniciar sesion: entra en la ventana de Chrome.")
        time.sleep(5)
    raise RuntimeError("No aparece 'Detalle horario del rango' en DemandaMaxima (Resumen).")


def leer_horario(driver):
    """Lista de (fecha, hora_fin(1..24), valor |R-Ref|, rojo) de la tabla 'Detalle horario del rango'."""
    r = driver.execute_script(JS_TABLA) or {}
    if r.get("error"):
        if not getattr(leer_horario, "avisado", False):
            log("OJO tabla: %s" % r["error"])
            if r.get("muestra"):
                log("Muestra HTML: %s" % r["muestra"])
            leer_horario.avisado = True
        return []
    grid = r["grid"]
    # fila de encabezado con los dias (dd/mm/aaaa) y fila con los nombres de columna (R - Ref)
    fila_dias = fila_cols = None
    for i, f in enumerate(grid[:6]):
        textos = [x[0] for x in f]
        if fila_dias is None and any(re.search(r"\d{2}/\d{2}/\d{4}", t) for t in textos):
            fila_dias = i
        if fila_cols is None and any(re.sub(r"[^a-z]", "", t.lower()) == "rref" for t in textos):
            fila_cols = i
    if fila_dias is None or fila_cols is None:
        log("OJO: no reconozco los encabezados de la tabla. Primeras filas: %s" % [[x[0] for x in f] for f in grid[:3]])
        return []
    columnas = []          # (indice, fecha)
    for c, x in enumerate(grid[fila_cols]):
        if re.sub(r"[^a-z]", "", x[0].lower()) != "rref":
            continue
        m = re.search(r"(\d{2})/(\d{2})/(\d{4})", grid[fila_dias][c][0] if c < len(grid[fila_dias]) else "")
        if m:
            columnas.append((c, datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))))
    salida = []
    for f in grid[fila_cols + 1:]:
        horas = [x[0] for x in f[:3] if re.match(r"^\d{1,2}:\d{2}$", x[0])]
        if len(horas) < 2:
            continue                    # TOTAL, R / base, etc.
        hf = int(horas[1].split(":")[0]) or 24      # Hora F 00:00 = 24:00 del mismo dia
        for c, fecha in columnas:
            if c >= len(f):
                continue
            v = numero(f[c][0])
            if v is None:
                continue
            salida.append((fecha, hf, abs(v), es_rojo(f[c][1])))
    return salida


# ---------------------------------------------------------------- Nube CENACE (Nextcloud + ONLYOFFICE)
def a_letra(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def celda(inicio, fecha, hora_fin):
    """Lunes = bloque B..F (desconexion en F), cada dia 6 columnas mas a la derecha. Hora F 1:00 = fila 3 ... 24:00 = fila 26."""
    i = (fecha - inicio).days
    if not 0 <= i <= 6:
        return None
    return "%s%d" % (a_letra(6 + 6 * i), hora_fin + 2)


def al_editor(driver):
    """Entra al iframe de ONLYOFFICE (puede estar anidado). True si encontro la casilla de nombre de celda."""
    driver.switch_to.default_content()

    def buscar(nivel):
        if driver.find_elements_by_css_selector("#ce-cell-name"):
            return True
        if nivel > 3:
            return False
        for i in range(len(driver.find_elements_by_css_selector("iframe"))):
            try:
                driver.switch_to.frame(driver.find_elements_by_css_selector("iframe")[i])
            except Exception:
                continue
            if buscar(nivel + 1):
                return True
            driver.switch_to.parent_frame()
        return False
    return buscar(0)


def entrar_nube(driver, link):
    driver.get(link)
    time.sleep(5)
    clave = leer_claves("nube").get("clave", "")
    fin = time.time() + 300
    avisos = set()
    while time.time() < fin:
        driver.switch_to.default_content()
        pw = visibles(driver, "input[type=password]")
        if pw:
            if not clave:
                raise RuntimeError("Falta la contrasena del link: corre configurar.bat (opcion Nube CENACE).")
            if "clave" not in avisos:
                log("Nube CENACE: pongo la contrasena del link.")
                avisos.add("clave")
                pw[0].clear()
                pw[0].send_keys(clave + Keys.ENTER)
                time.sleep(6)
                continue
            if "clave2" not in avisos:
                log("OJO: la contrasena del link no entra. Revisala en configurar.bat.")
                avisos.add("clave2")
        # Nextcloud a veces pide un nombre de invitado antes de editar
        for e in visibles(driver, "input[type=text]"):
            ph = (e.get_attribute("placeholder") or "").lower()
            if ("nombre" in ph or "name" in ph) and not e.get_attribute("value"):
                e.send_keys("CECON EEASA" + Keys.ENTER)
                time.sleep(3)
        if al_editor(driver):
            time.sleep(5)
            return
        time.sleep(4)
    raise RuntimeError("No se abrio el Excel de la nube de CENACE.")


def semana_del_archivo(driver):
    driver.switch_to.default_content()
    texto = (driver.title or "") + " " + (driver.execute_script("return document.body.innerText.slice(0, 3000)") or "")
    m = re.search(r"Semanal_(\d{2})(\d{2})_(\d{2})(\d{2})", texto)
    if not m:
        raise RuntimeError("No encuentro 'Semanal_DDMM_DDMM' en el nombre del archivo: %s" % driver.title)
    hoy = datetime.date.today()
    ini = datetime.date(hoy.year, int(m.group(2)), int(m.group(1)))
    if (ini - hoy).days > 180:
        ini = ini.replace(year=hoy.year - 1)
    elif (hoy - ini).days > 180:
        ini = ini.replace(year=hoy.year + 1)
    return ini


def ir_a_hoja(driver):
    for e in driver.find_elements_by_css_selector("#ws-sheet-tabs li, .sheet-tabs li, li"):
        try:
            if (e.text or "").strip().upper() == HOJA and e.is_displayed():
                e.click()
                time.sleep(2)
                return True
        except Exception:
            pass
    return False


def ir_a_celda(driver, ref):
    caja = driver.find_element_by_css_selector("#ce-cell-name")
    caja.click()
    caja.send_keys(Keys.CONTROL, "a")
    caja.send_keys(ref + Keys.ENTER)
    time.sleep(1.2)


def contenido(driver):
    try:
        return (driver.find_element_by_css_selector("#ce-cell-content").get_attribute("value") or "").strip()
    except Exception:
        return None


def igual(actual, texto):
    return actual is not None and actual.replace(".", ",") == texto


def escribir(driver, ref, texto, solo_vacia=False):
    """'igual' si ya tenia ese valor, 'ocupada' si solo_vacia y tenia otro, 'escrito' si lo escribio."""
    ir_a_celda(driver, ref)
    actual = contenido(driver)
    if igual(actual, texto):
        return "igual"
    if solo_vacia and actual:
        return "ocupada"
    ActionChains(driver).send_keys(texto).send_keys(Keys.ENTER).perform()
    time.sleep(1.5)
    return "escrito"


def abrir_nube_de_nuevo(driver, link):
    driver.switch_to.default_content()
    entrar_nube(driver, link)
    if not ir_a_hoja(driver):
        log("OJO: no pude abrir la hoja %s." % HOJA)


# ---------------------------------------------------------------- principal
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prueba", action="store_true", help="lee y muestra, no escribe")
    a = p.parse_args()
    if not os.path.isdir(bosnis.CARPETA_LOG):
        os.makedirs(bosnis.CARPETA_LOG)
    bosnis._log_file = open(os.path.join(bosnis.CARPETA_LOG, "cenace_horario_%s.txt" % datetime.date.today()), "a")
    log("==== %s%s ====" % (VERSION, " PRUEBA (no escribe)" if a.prueba else ""))
    link = pedir_link()

    driver = abrir()
    driver.get("about:blank")
    pest_nube = driver.current_window_handle
    entrar_nube(driver, link)
    inicio = semana_del_archivo(driver)
    while datetime.date.today() > inicio + datetime.timedelta(days=6):
        print("")
        log("OJO: ese link es de la semana %s al %s, que ya termino." % (
            inicio.strftime("%d/%m"), (inicio + datetime.timedelta(days=6)).strftime("%d/%m")))
        guardar_link("")
        link = pedir_link()
        entrar_nube(driver, link)
        inicio = semana_del_archivo(driver)
    log("Archivo de la semana %s al %s" % (inicio.strftime("%d/%m"), (inicio + datetime.timedelta(days=6)).strftime("%d/%m/%Y")))
    if not al_editor(driver):
        raise RuntimeError("No encuentro el editor del Excel.")
    if not ir_a_hoja(driver):
        log("OJO: no pude hacer clic en la hoja %s; reviso que este abierta esa pestana." % HOJA)

    driver.switch_to.default_content()
    driver.execute_script("window.open('about:blank')")
    pest_dm = [h for h in driver.window_handles if h != pest_nube][0]
    driver.switch_to.window(pest_dm)
    entrar_demanda(driver)

    escritos = {}
    base = None
    recargar_nube = False
    while True:
        if candado_vivo(os.path.join(AQUI, "tpl-usando-teclado.lock")):
            time.sleep(20)
            continue
        noche = os.path.join(AQUI, "envio-noche.lock")
        if os.path.isfile(noche) and time.time() - os.path.getmtime(noche) < 3 * 3600:
            if not getattr(main, "aviso_noche", False):
                log("noche.bat esta enviando TPL, Bosnis y correo: espero a que termine para no estorbar.")
                main.aviso_noche = True
            time.sleep(30)
            continue
        if getattr(main, "aviso_noche", False):
            log("noche.bat termino: sigo con el llenado.")
            main.aviso_noche = False
        hoy = datetime.date.today()
        fin_semana = datetime.datetime.combine(inicio + datetime.timedelta(days=7), datetime.time(1, 30))
        if datetime.datetime.now() > fin_semana:      # lunes 01:30: ya paso tambien la hora 24:00 del domingo
            log("La semana de este archivo termino. Cierra esta ventana y abre cenace-horario.bat con el link nuevo.")
            break
        try:
            driver.switch_to.window(pest_dm)
            driver.refresh()
            time.sleep(8)
            abrir_resumen(driver)
            datos = leer_horario(driver)
            # TIEMPO REAL: lo que ya estaba en negro al abrir el programa no se toca;
            # solo se escribe cada hora que pasa a negro mientras el programa esta abierto
            negros = set((f, h) for f, h, v, rojo in datos if not rojo)
            vacias = False
            if base is None:
                listos = []
                if datos:
                    base = negros
                    # al abrir: las horas de hoy ya en negro solo se llenan si la celda esta VACIA
                    listos = [(f, h, v) for f, h, v, rojo in datos if not rojo and
                              (f == hoy or (f == hoy - datetime.timedelta(days=1) and h >= 22))]
                    vacias = True
                    log("Al abrir: lleno solo las celdas VACIAS de hoy. Desde ahora escribo cada hora apenas pase a negro.")
            else:
                listos = [(f, h, v) for f, h, v, rojo in datos if not rojo and (f, h) not in base]
            pendientes = []
            for f, h, v in sorted(listos):
                ref = celda(inicio, f, h)
                txt = ("%.2f" % v).replace(".", ",")
                if ref and escritos.get(ref) != txt:
                    pendientes.append((ref, txt, f, h))
            rojos = sum(1 for d in datos if d[3] and d[0] == hoy)
            if pendientes:
                driver.switch_to.window(pest_nube)
                if recargar_nube or not al_editor(driver):
                    log("Abro de nuevo el Excel de CENACE.")
                    abrir_nube_de_nuevo(driver, link)
                    recargar_nube = False
                recien = []
                for ref, txt, f, h in pendientes:
                    if a.prueba:
                        log("PRUEBA %s %s %02d:00 -> %s = %s" % (HOJA, f.strftime("%d/%m"), h, ref, txt))
                        escritos[ref] = txt
                        continue
                    try:
                        r = escribir(driver, ref, txt, solo_vacia=vacias)
                    except Exception:
                        recargar_nube = True
                        raise
                    if r == "escrito":
                        recien.append((ref, txt, f, h))
                    else:
                        escritos[ref] = txt
                if recien:
                    # comprobar que CENACE lo guardo: recargar el Excel y leer cada celda
                    time.sleep(15)
                    abrir_nube_de_nuevo(driver, link)
                    for ref, txt, f, h in recien:
                        ir_a_celda(driver, ref)
                        if igual(contenido(driver), txt):
                            escritos[ref] = txt
                            log("%s %02d:00 -> %s = %s (guardado)" % (f.strftime("%d/%m"), h, ref, txt))
                        else:
                            log("OJO %s = %s no se guardo en CENACE, reintento en 5 min." % (ref, txt))
                            recargar_nube = True
                driver.switch_to.default_content()
            elif not datos:
                log("Sin datos de la tabla horaria todavia.")
            if rojos and rojos != getattr(main, "ultimo_rojos", None):
                log("Horas de hoy aun en rojo (provisionales): %d. Las escribo cuando pasen a negro." % rojos)
                main.ultimo_rojos = rojos
        except Exception:
            e = sys.exc_info()[1]
            log("ERROR (reintento en 5 min): %s: %s" % (type(e).__name__, (getattr(e, "msg", None) or str(e)).strip()[:300]))
            recargar_nube = True
            try:
                driver.title
            except Exception:
                log("Chrome se cerro, lo abro de nuevo.")
                driver = abrir()
                driver.get("about:blank")
                pest_nube = driver.current_window_handle
                entrar_nube(driver, link)
                ir_a_hoja(driver)
                driver.switch_to.default_content()
                driver.execute_script("window.open('about:blank')")
                pest_dm = [h for h in driver.window_handles if h != pest_nube][0]
                driver.switch_to.window(pest_dm)
                entrar_demanda(driver)
        time.sleep(CADA)
    try:
        driver.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
