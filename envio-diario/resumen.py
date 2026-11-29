# -*- coding: utf-8 -*-
"""Al final de noche.bat: dice si estan las capturas de TPL y Bosnis del dia y las abre para revisarlas."""
from __future__ import print_function
import datetime
import os
import sys

import bosnis
import tpl

fecha = datetime.date.today() - datetime.timedelta(days=1)
mes = bosnis.MESES[fecha.month - 1]


def buscar_tpl():
    carpeta = os.path.join(tpl.RAIZ_CAPTURAS, str(fecha.year), "%02d_%s" % (fecha.month, mes))
    try:
        carpeta = bosnis.carpeta_existente(carpeta)
    except Exception:
        pass
    return os.path.join(carpeta, "TPL %s.png" % fecha.strftime("%d-%m-%Y"))


for nombre, ruta in (("Captura TPL", buscar_tpl()), ("Captura Bosnis", bosnis.ruta_captura(fecha))):
    if os.path.isfile(ruta):
        print("  %-33s OK   (%s)" % (nombre + " " + fecha.strftime("%d/%m") + " ....", ruta))
        try:
            os.startfile(ruta)          # se abre para que la revises
        except Exception:
            pass
    else:
        print("  %-33s NO ESTA" % (nombre + " " + fecha.strftime("%d/%m") + " ...."))
sys.exit(0)
