# -*- coding: utf-8 -*-
"""Al final de noche.bat: dice cuantos TPL (de 26) y registros Bosnis (de 432) quedaron subidos, y abre las capturas."""
from __future__ import print_function
import datetime
import os
import sys

import bosnis
import tpl

fecha = datetime.date.today() - datetime.timedelta(days=1)
mes = bosnis.MESES[fecha.month - 1]
ESPERADO_BOSNIS = bosnis.REGISTROS_POR_ARCHIVO * len(bosnis.CARGAS)


def leer(nombre):
    """Numero guardado por tpl.py / bosnis.py para la fecha de hoy, o None."""
    try:
        f, n = open(os.path.join(bosnis.CARPETA_LOG, nombre)).read().split()
        return int(n) if f == fecha.strftime("%Y-%m-%d") else None
    except Exception:
        return None


def linea(texto, n, total):
    if n is None:
        estado = "NO SE PUDO REVISAR"
    elif n == total:
        estado = "%d/%d  OK" % (n, total)
    else:
        estado = "%d/%d  INCOMPLETO" % (max(n, 0), total)
    print("  %s %s" % (texto.ljust(34, "."), estado))


linea("TPL subidos a SIMEC (" + fecha.strftime("%d/%m") + ") ", leer("resultado_tpl.txt"), 26)
linea("Registros Bosnis en CENACE ", leer("resultado_bosnis.txt"), ESPERADO_BOSNIS)

# abrir las capturas para revisarlas (sin mostrar la ruta)
carpeta = os.path.join(tpl.RAIZ_CAPTURAS, str(fecha.year), "%02d_%s" % (fecha.month, mes))
for ruta in (os.path.join(carpeta, "TPL %s.png" % fecha.strftime("%d-%m-%Y")), bosnis.ruta_captura(fecha)):
    if os.path.isfile(ruta):
        try:
            os.startfile(ruta)
        except Exception:
            pass
sys.exit(0)
