"""
nadp.py

Procedimiento de reducción de ruido (NADP) de los despegues por la 24L. Resultados: nadp_24L.csv y
nadp_sensitivity.csv (cuántos NADP 1 y NADP 2 salen con otros umbrales).

Para cada despegue se toma la IAS (BDS 6.0) cuando el avión alcanza 800 ft y 3000 ft de altitud
corregida por QNH, con las muestras de 1 s de interpolacion.py (altitud = la de la detección anterior más
IVV x tiempo; IAS constante desde la detección anterior): la primera muestra con altitud >= 800 ft (o
>= 3000 ft), con su hora y su altitud ("altitud tomada"), y la IAS de esa muestra o, si no tiene, la
siguiente IAS válida (el enunciado dice que se coja la siguiente IAS válida si no se recibe).

Criterio: IAS_DIFF_KT = IAS a 3000 ft - IAS a 800 ft.
    - NADP 1: el avión mantiene la velocidad en V2 + 10-20 kt hasta unos 3000 ft y solo entonces
      acelera y recoge flaps, así que entre 800 y 3000 ft la IAS casi no cambia: diferencia pequeña.
    - NADP 2: el avión acelera pronto, desde unos 800-1000 ft, y recoge flaps antes, así que a 3000 ft
      ya va bastante más rápido: diferencia grande.
Si la diferencia es menor que UMBRAL_NADP_KT (15 kt) es NADP 1; si no, NADP 2. Si no hay ninguna detección
con altitud de 800 o 3000 ft (el avión sale de los datos antes) o no hay IAS (el avión no envía BDS 6.0),
no se puede saber: las columnas que falten quedan vacías y NADP = "NA".
"""

import pandas as pd

from funciones import interpolacion
from funciones import planes
from funciones import radar
from funciones import utilidades

# Diferencia de IAS entre 3000 y 800 ft por debajo de la cual el despegue es NADP 1. Con NADP 1 la IAS se
# mantiene entre V2 + 10 y V2 + 20 kt hasta 3000 ft, así que cambia como mucho unos 10 kt. Se añade un
# margen de 5 kt porque la detección tomada suele estar algo por encima de 3000 ft (llega cada 4 s) y el
# avión puede haber empezado ya a acelerar. La tabla de sensibilidad enseña qué pasa con 10 y 20 kt.
UMBRAL_NADP_KT = 15

# Umbrales de la tabla de sensibilidad (nadp_sensitivity.csv)
UMBRALES_SENSIBILIDAD_KT = [10, 15, 20]

ALTITUD_BAJA_FT = 800
ALTITUD_ALTA_FT = 3000

NADP_1 = "NADP 1"
NADP_2 = "NADP 2"
NADP_NO_APLICA = "NA"

FICHERO_RESULTADO = "nadp_24L.csv"
FICHERO_SENSIBILIDAD = "nadp_sensitivity.csv"

# Resumen por pantalla: tramos de 5 kt para el histograma de IAS_DIFF_KT
TRAMO_HISTOGRAMA_KT = 5


def ias_a_altitud(muestras, altitud_ft):
    """
    Busca la primera muestra de 1 s con altitud corregida >= altitud_ft. Devuelve (IAS, hora, altitud
    tomada), o (None, None, None) si el despegue no llega a esa altitud dentro de los datos.
    """
    for numero in range(len(muestras)):
        altitud = muestras[numero]["ALT_CORRECTED_FT"]
        if altitud is not None and altitud >= altitud_ft:
            hora = utilidades.segundos_a_hora_ms(muestras[numero]["TIME_S"])
            return interpolacion.ias_desde(muestras, numero), hora, altitud
    return None, None, None


def calcular_nadp(trayectorias):
    """Tabla de nadp_24L.csv: una fila por despegue de la 24L."""
    filas = []
    for detecciones in radar.lista_despegues(trayectorias, planes.PISTA_24L):
        fila = radar.datos_plan(detecciones)
        del fila["RUNWAY"]      # el fichero es solo de la 24L

        muestras = interpolacion.muestras_vuelo(detecciones)
        ias_baja, hora_baja, altitud_baja = ias_a_altitud(muestras, ALTITUD_BAJA_FT)
        ias_alta, hora_alta, altitud_alta = ias_a_altitud(muestras, ALTITUD_ALTA_FT)

        diferencia = None
        procedimiento = NADP_NO_APLICA
        if ias_baja is not None and ias_alta is not None:
            diferencia = ias_alta - ias_baja
            if diferencia < UMBRAL_NADP_KT:
                procedimiento = NADP_1
            else:
                procedimiento = NADP_2

        fila["IAS_800_KT"] = ias_baja
        fila["TIME_800"] = hora_baja
        fila["ALT_800_FT"] = altitud_baja
        fila["IAS_3000_KT"] = ias_alta
        fila["TIME_3000"] = hora_alta
        fila["ALT_3000_FT"] = altitud_alta
        fila["IAS_DIFF_KT"] = diferencia
        fila["THRESHOLD_KT"] = UMBRAL_NADP_KT
        fila["NADP"] = procedimiento
        filas.append(fila)
    return pd.DataFrame(filas)


def resumen(tabla):
    """Líneas del resumen por pantalla: histograma de IAS_DIFF_KT y cuántos NADP 1, NADP 2 y NA."""
    lineas = ["NADP (24L), threshold " + str(UMBRAL_NADP_KT) + " kt:"]
    if len(tabla) == 0:
        lineas.append("  no departures")
        return lineas
    lineas.append("  " + NADP_1 + ": " + str((tabla["NADP"] == NADP_1).sum())
                  + ", " + NADP_2 + ": " + str((tabla["NADP"] == NADP_2).sum())
                  + ", " + NADP_NO_APLICA + ": " + str((tabla["NADP"] == NADP_NO_APLICA).sum()))
    lineas.append("  IAS_DIFF_KT (IAS at 3000 ft - IAS at 800 ft):")
    for linea in utilidades.lineas_histograma(tabla["IAS_DIFF_KT"].dropna(), TRAMO_HISTOGRAMA_KT, "kt"):
        lineas.append("    " + linea)
    return lineas


def tabla_sensibilidad(tabla):
    """
    Tabla de nadp_sensitivity.csv: para cada umbral de UMBRALES_SENSIBILIDAD_KT, cuántos despegues de la tabla
    de NADP (nadp_24L.csv) serían NADP 1 (diferencia menor que el umbral), NADP 2 y sin clasificar (NA).
    Solo informa: no cambia el umbral con el que se calcula nadp_24L.csv.
    """
    filas = []
    for umbral in UMBRALES_SENSIBILIDAD_KT:
        nadp_1 = 0
        nadp_2 = 0
        sin_clasificar = 0
        for diferencia in tabla["IAS_DIFF_KT"]:
            if pd.isna(diferencia):
                sin_clasificar = sin_clasificar + 1
            elif diferencia < umbral:
                nadp_1 = nadp_1 + 1
            else:
                nadp_2 = nadp_2 + 1
        filas.append({"THRESHOLD_KT": umbral, "NADP_1": nadp_1, "NADP_2": nadp_2, "NA": sin_clasificar})
    return pd.DataFrame(filas)


def resumen_sensibilidad(tabla):
    """Líneas del resumen por pantalla con la tabla de sensibilidad del NADP."""
    lineas = ["NADP, sensitivity to the threshold:", "  threshold(kt)  NADP 1  NADP 2  NA"]
    for indice in tabla.index:
        lineas.append("  " + format(str(tabla.at[indice, "THRESHOLD_KT"]), ">13")
                      + "  " + format(str(tabla.at[indice, "NADP_1"]), ">6")
                      + "  " + format(str(tabla.at[indice, "NADP_2"]), ">6")
                      + "  " + format(str(tabla.at[indice, "NA"]), ">2"))
    return lineas
