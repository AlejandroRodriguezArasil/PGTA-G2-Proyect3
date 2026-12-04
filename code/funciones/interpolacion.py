"""
interpolacion.py

Interpolación a 1 segundo de las detecciones de un despegue, con los criterios del enunciado. El radar da
una detección cada 4 s (una vuelta de antena); entre cada dos detecciones seguidas de un vuelo se crean
muestras cada segundo, a t + 1 s, t + 2 s... (sin llegar a la detección siguiente):
    - posición (x, y en el plano estereográfico, y también latitud y longitud): lineal entre las dos
      detecciones;
    - altitud: Alt(t) + IVV(t) x segundos transcurridos / 60 (la de la detección anterior más su velocidad
      vertical, como en el ejemplo del enunciado). Sin IVV, la altitud de la detección anterior; sin
      altitud, vacía;
    - HDG, IAS e IVV: constantes, los de la detección anterior, hasta la detección siguiente;
    - RA, TTA, GS y TAR (BDS 5.0, llegan cada 16 s): solo en las detecciones reales; en las muestras
      interpoladas quedan vacíos.
La muestra de la propia detección (0 s) lleva todos sus datos y REAL = True.

La usan umbral.py (polígono del THR), nadp.py (800 y 3000 ft) y viraje.py (inicio del giro al segundo).
"""

import pandas as pd

from funciones import utilidades

PASO_S = 1
SEGUNDOS_POR_MINUTO = 60

# Columnas de las detecciones que se interpolan en línea recta
COLUMNAS_LINEALES = ["X_NM", "Y_NM", "LAT", "LON"]
# Columnas que se mantienen constantes hasta la detección siguiente
COLUMNAS_CONSTANTES = ["BDS60_HDG", "BDS60_IAS", "BDS60_IVV", "ALT_ESTIMATED"]
# Columnas que solo tienen valor en las detecciones reales
COLUMNAS_SOLO_REALES = ["BDS50_RA", "BDS50_TTA", "BDS50_GS", "BDS50_TAR"]
COLUMNA_ALTITUD = "ALT_CORRECTED_FT"


def valor_o_nada(valor):
    """El valor, o None si es un vacío de pandas (NaN)."""
    if pd.isna(valor):
        return None
    return valor


def columnas_en_listas(detecciones):
    """
    Pasa las columnas que hacen falta de la tabla de detecciones de un vuelo (ordenada por TIME_S y con el
    índice desde 0) a listas de Python, que se recorren mucho más deprisa que la tabla.
    """
    columnas = {"TIME_S": detecciones["TIME_S"].tolist(), COLUMNA_ALTITUD: detecciones[COLUMNA_ALTITUD].tolist()}
    for columna in COLUMNAS_LINEALES + COLUMNAS_CONSTANTES + COLUMNAS_SOLO_REALES:
        columnas[columna] = detecciones[columna].tolist()
    return columnas


def muestra(columnas, indice, segundos):
    """
    Muestra del vuelo 'segundos' después de su detección 'indice' (0 <= segundos < tiempo hasta la detección
    siguiente). Devuelve un diccionario con las mismas claves que las columnas, más TIME_S y REAL.
    """
    instante = columnas["TIME_S"][indice]
    fraccion = 0.0
    if segundos > 0:
        fraccion = segundos / (columnas["TIME_S"][indice + 1] - instante)

    resultado = {"TIME_S": instante + segundos, "REAL": segundos == 0}
    for columna in COLUMNAS_LINEALES:
        antes = columnas[columna][indice]
        if fraccion == 0.0:
            resultado[columna] = antes
        else:
            resultado[columna] = antes + fraccion * (columnas[columna][indice + 1] - antes)

    altitud = valor_o_nada(columnas[COLUMNA_ALTITUD][indice])
    ivv = valor_o_nada(columnas["BDS60_IVV"][indice])
    if altitud is not None and ivv is not None:
        altitud = altitud + ivv * segundos / SEGUNDOS_POR_MINUTO
    resultado[COLUMNA_ALTITUD] = altitud

    for columna in COLUMNAS_CONSTANTES:
        resultado[columna] = valor_o_nada(columnas[columna][indice])
    for columna in COLUMNAS_SOLO_REALES:
        if segundos == 0:
            resultado[columna] = valor_o_nada(columnas[columna][indice])
        else:
            resultado[columna] = None
    return resultado


def muestras_tramo(columnas, indice):
    """
    Muestras de 1 s desde la detección 'indice' (incluida) hasta la siguiente (sin incluirla). Si 'indice' es
    la última detección del vuelo, solo ella.
    """
    muestras = [muestra(columnas, indice, 0)]
    if indice < len(columnas["TIME_S"]) - 1:
        hueco = columnas["TIME_S"][indice + 1] - columnas["TIME_S"][indice]
        segundos = PASO_S
        while segundos < hueco:
            muestras.append(muestra(columnas, indice, segundos))
            segundos = segundos + PASO_S
    return muestras


def muestras_vuelo(detecciones):
    """
    Lista de las muestras de 1 s de un vuelo, en orden de tiempo: cada detección real y, entre ella y la
    siguiente, una muestra por segundo. 'detecciones' es la tabla de un despegue (de radar.lista_despegues).
    """
    columnas = columnas_en_listas(detecciones)
    muestras = []
    for indice in range(len(columnas["TIME_S"])):
        muestras.extend(muestras_tramo(columnas, indice))
    return muestras


def muestras_entre(detecciones, indice):
    """
    Muestras de 1 s entre la detección 'indice' y la siguiente. Sirve cuando solo hace falta un tramo, como
    en el inicio del viraje.
    """
    return muestras_tramo(columnas_en_listas(detecciones), indice)


def ias_desde(muestras, desde):
    """
    IAS de la muestra 'desde' o, si no tiene, la de la siguiente muestra que la tenga (None si no hay). El
    enunciado dice que se coja la siguiente IAS válida cuando no se recibe.
    """
    for numero in range(desde, len(muestras)):
        if muestras[numero]["BDS60_IAS"] is not None:
            return muestras[numero]["BDS60_IAS"]
    return None


def heading_lineal(heading_antes, heading_despues, fraccion):
    """
    Heading interpolado en línea recta entre dos detecciones (fraccion de 0 a 1), por el lado corto de la
    vuelta: de 359° a 3° pasa por 0°. Solo lo usa el inicio del viraje, que pide afinar al segundo con el
    heading interpolado.
    """
    cambio = utilidades.diferencia_angulos(heading_despues, heading_antes)
    return (heading_antes + fraccion * cambio) % utilidades.GRADOS_VUELTA
