"""
umbral.py

Altitud e IAS de los despegues de la 24L y la 06R cuando pasan por encima del extremo de la pista
(el umbral del análisis es el DER, el final de la pista de despegue). Resultado: thr_altitude_speed.csv.

Filtro geográfico del umbral (el enunciado pide un filtro geográfico para el THR de cada pista):
    - Alrededor del DER de cada pista hay un POLÍGONO: un rectángulo de 60 m a cada lado del eje de la
      pista (la pista con sus arcenes) y de 150 m antes y 150 m después del DER. Sus cuatro esquinas están
      escritas en latitud y longitud en POLIGONO_THR (son el filtro que se entrega en el formulario).
    - Como el radar da una detección cada 4 s y un avión recorre los 300 m del rectángulo en unos 4 s, casi
      nunca habría una detección dentro. Por eso se usan las muestras de 1 s de interpolacion.py: cada avión
      que pasa por el rectángulo deja en él 3 o 4 muestras.
    - PASSES_THR = alguna muestra de 1 s del despegue cae dentro del polígono. La hora, la altitud y la IAS
      son las de la muestra de dentro del polígono más cercana a la línea del DER (la perpendicular al eje
      en el DER). La altitud de cada muestra es la de la detección anterior más IVV x tiempo (como en el
      ejemplo del enunciado) y la IAS, la de la detección anterior (constante entre detecciones) o, si no
      tiene, la siguiente válida.
    - Si ninguna muestra entra en el polígono (el avión no pasa por la vertical del umbral: se separa del
      eje antes del final de la pista), PASSES_THR = False y los valores son los de la muestra más cercana a
      la línea del DER en el primer cruce de esa línea, para poder ver dónde cruza. El enunciado avisa de que
      un porcentaje de aeronaves no aparecerá nunca dentro del filtro y pide contarlas.

Compromiso del tamaño del polígono (el que plantea el enunciado entre aeronaves únicas y repeticiones de un
mismo callsign dentro del filtro): el ancho decide qué aeronaves únicas entran (con 60 m quedan fuera las que
pasan lejos del eje; con 150 m entraban todas, también las que ya no pasan por encima del umbral) y el largo
decide las repeticiones (300 m a unos 75 m/s son 3 o 4 muestras de 1 s por avión; más largo, entrarían
muestras alejadas del DER y más altas). El resumen da, por pista, las aeronaves únicas dentro / total, el % que
no entra y la media de muestras por aeronave.

THR_MIN_LATERAL_M: de las muestras de 1 s que están a menos de 150 m (antes o después) de la línea del DER,
la menor separación lateral al eje. No cambia ningún resultado: sirve para que el dashboard pueda probar otros
anchos del polígono (un avión entra en un polígono de semiancho S si THR_MIN_LATERAL_M <= S).
"""

import pandas as pd

from decodificador import geo
from funciones import interpolacion
from funciones import planes
from funciones import radar
from funciones import utilidades

# Extremos de la pista 24L/06R (datos del enunciado). La 24L despega del THR 24L hacia el DER 24L,
# y la 06R al revés. El THR 24L es el DER 06R y el THR 06R es el DER 24L.
THR_24L_LAT = utilidades.gms_a_grados(41, 17, 31.99, "N")
THR_24L_LON = utilidades.gms_a_grados(2, 6, 11.81, "E")
THR_06R_LAT = utilidades.gms_a_grados(41, 16, 56.32, "N")
THR_06R_LON = utilidades.gms_a_grados(2, 4, 27.66, "E")

# Medidas del polígono del umbral, en metros: semiancho (a cada lado del eje) y distancia antes y después
# del DER. El semiancho de 60 m es la pista (45 m de ancho) con sus arcenes, y es también donde se corta la
# distribución de la separación lateral: en el día entero, 488 de los 497 despegues de la 24L pasan a menos
# de 60 m del eje y los demás quedan sueltos más lejos (hasta unos 140 m). Los que quedan fuera son los que
# no pasan por la vertical del umbral.
SEMIANCHO_POLIGONO_M = 60
LARGO_POLIGONO_M = 150

# Esquinas del polígono del umbral de cada pista (latitud, longitud en grados), en este orden: 150 m antes del
# DER a la izquierda del eje, 150 m después a la izquierda, 150 m después a la derecha y 150 m antes a la
# derecha (izquierda y derecha según el sentido del despegue), todas a 60 m del eje. Se calcularon una vez con
# el eje de la pista en el plano estereográfico (la comprobación con posicion_respecto_eje da ±150,00 m a lo
# largo y ±60,00 m de lateral en las cuatro).
POLIGONO_THR = {
    planes.PISTA_24L: [(41.2823778, 2.0762764), (41.2812606, 2.0730161),
                       (41.2822444, 2.0724236), (41.2833616, 2.0756839)],
    planes.PISTA_06R: [(41.2921532, 2.1013539), (41.2932696, 2.1046152),
                       (41.2922857, 2.1052072), (41.2911693, 2.1019459)],
}

# Los extremos y las esquinas están en el suelo: altura 0 para la proyección
ALTURA_SUELO_M = 0.0

FICHERO_RESULTADO = "thr_altitude_speed.csv"

# Resumen por pantalla: tramos de 25 m para el histograma de la separación lateral, hasta 500 m
TRAMO_HISTOGRAMA_M = 25
MAXIMO_HISTOGRAMA_M = 500
PORCENTAJE = 100.0


def eje_pista(lat_inicio, lon_inicio, lat_der, lon_der):
    """
    Eje de una pista de despegue en el plano estereográfico: devuelve (x_der, y_der, ux, uy), con el
    DER en NM y el vector unitario (ux, uy) que va del umbral de despegue al DER.
    """
    x_inicio, y_inicio = radar.proyectar(lat_inicio, lon_inicio, ALTURA_SUELO_M)
    x_der, y_der = radar.proyectar(lat_der, lon_der, ALTURA_SUELO_M)
    longitud = utilidades.distancia_nm(x_inicio, y_inicio, x_der, y_der)
    ux = (x_der - x_inicio) / longitud
    uy = (y_der - y_inicio) / longitud
    return x_der, y_der, ux, uy


EJES = {
    planes.PISTA_24L: eje_pista(THR_24L_LAT, THR_24L_LON, THR_06R_LAT, THR_06R_LON),
    planes.PISTA_06R: eje_pista(THR_06R_LAT, THR_06R_LON, THR_24L_LAT, THR_24L_LON),
}


def poligono_en_plano(esquinas):
    """Esquinas del polígono pasadas al plano estereográfico: lista de (x, y) en NM."""
    vertices = []
    for latitud, longitud in esquinas:
        vertices.append(radar.proyectar(latitud, longitud, ALTURA_SUELO_M))
    return vertices


POLIGONO_THR_XY = {
    planes.PISTA_24L: poligono_en_plano(POLIGONO_THR[planes.PISTA_24L]),
    planes.PISTA_06R: poligono_en_plano(POLIGONO_THR[planes.PISTA_06R]),
}


def posicion_respecto_eje(x, y, eje):
    """
    Posición de un punto (x, y en NM) respecto al eje de la pista, en metros:
    devuelve (distancia a lo largo del eje desde el DER, separación lateral con signo).
    La lateral es positiva a la izquierda del sentido de despegue.
    """
    x_der, y_der, ux, uy = eje
    dx = x - x_der
    dy = y - y_der
    a_lo_largo_nm = dx * ux + dy * uy
    lateral_nm = ux * dy - uy * dx
    return a_lo_largo_nm * geo.GeoUtils.NM2METERS, lateral_nm * geo.GeoUtils.NM2METERS


def muestra_mas_cercana(numeros, a_lo_largo):
    """De los números de muestra dados, el de la muestra más cercana a la línea del DER (|a lo largo| mínimo)."""
    mejor = None
    for numero in numeros:
        if mejor is None or abs(a_lo_largo[numero]) < abs(a_lo_largo[mejor]):
            mejor = numero
    return mejor


def primer_cruce(a_lo_largo):
    """
    Números de las dos muestras seguidas entre las que se cruza por primera vez la línea del DER (la
    distancia a lo largo del eje pasa de negativa a positiva), o lista vacía si no la cruza.
    """
    for numero in range(1, len(a_lo_largo)):
        if a_lo_largo[numero - 1] < 0 <= a_lo_largo[numero]:
            return [numero - 1, numero]
    return []


def paso_por_der(detecciones, pista):
    """
    Paso de un despegue por el umbral (polígono del DER de su pista) con las muestras de 1 s. Devuelve un
    diccionario con las columnas THR_* de thr_altitude_speed.csv, PASSES_THR y ALT_ESTIMATED (vacías si el
    despegue ni entra en el polígono ni cruza la línea del DER).
    """
    resultado = {
        "THR_TIME": None,
        "THR_ALT_FT": None,
        "THR_IAS_KT": None,
        "THR_LATERAL_OFFSET_M": None,
        "THR_DIST_TO_DER_LINE_M": None,
        "THR_LAT": None,
        "THR_LON": None,
        "THR_SAMPLES_INSIDE": 0,
        "PASSES_THR": False,
        "ALT_ESTIMATED": None,
        "THR_MIN_LATERAL_M": None,
    }

    # Muestras de 1 s del vuelo y, para cada una, su posición respecto al eje de la pista y si cae en el polígono
    muestras = interpolacion.muestras_vuelo(detecciones)
    a_lo_largo = []
    laterales = []
    dentro = []
    for numero in range(len(muestras)):
        x = muestras[numero]["X_NM"]
        y = muestras[numero]["Y_NM"]
        distancia, lateral = posicion_respecto_eje(x, y, EJES[pista])
        a_lo_largo.append(distancia)
        laterales.append(lateral)
        if utilidades.punto_en_poligono(x, y, POLIGONO_THR_XY[pista]):
            dentro.append(numero)

    # Menor separación lateral entre las muestras que están a lo largo del rectángulo (±150 m del DER). Con
    # ella el dashboard sabe si el avión entraría en un polígono más estrecho o más ancho que el de 60 m
    cercanas = []
    for numero in range(len(muestras)):
        if abs(a_lo_largo[numero]) <= LARGO_POLIGONO_M:
            cercanas.append(abs(laterales[numero]))
    if len(cercanas) > 0:
        resultado["THR_MIN_LATERAL_M"] = min(cercanas)

    # Muestra elegida: la de dentro del polígono más cercana a la línea del DER; si ninguna entra, la del
    # primer cruce de esa línea (el avión no pasa por el umbral, pero se guardan sus datos igualmente)
    if len(dentro) > 0:
        elegida = muestra_mas_cercana(dentro, a_lo_largo)
        resultado["PASSES_THR"] = True
    else:
        elegida = muestra_mas_cercana(primer_cruce(a_lo_largo), a_lo_largo)
    if elegida is None:
        return resultado

    # Datos de esa muestra
    resultado["THR_TIME"] = utilidades.segundos_a_hora_ms(muestras[elegida]["TIME_S"])
    resultado["THR_ALT_FT"] = muestras[elegida]["ALT_CORRECTED_FT"]
    resultado["THR_IAS_KT"] = interpolacion.ias_desde(muestras, elegida)
    resultado["THR_LATERAL_OFFSET_M"] = abs(laterales[elegida])
    resultado["THR_DIST_TO_DER_LINE_M"] = a_lo_largo[elegida]
    resultado["THR_LAT"] = muestras[elegida]["LAT"]
    resultado["THR_LON"] = muestras[elegida]["LON"]
    resultado["THR_SAMPLES_INSIDE"] = len(dentro)
    resultado["ALT_ESTIMATED"] = muestras[elegida]["ALT_ESTIMATED"]
    return resultado


def calcular_umbral(trayectorias):
    """Tabla de thr_altitude_speed.csv: una fila por despegue de la 24L y de la 06R."""
    filas = []
    for pista in planes.PISTAS_ANALIZADAS:
        for detecciones in radar.lista_despegues(trayectorias, pista):
            fila = radar.datos_plan(detecciones)
            paso = paso_por_der(detecciones, pista)
            for columna in paso:
                fila[columna] = paso[columna]
            filas.append(fila)
    return pd.DataFrame(filas)


def texto_esquinas(pista):
    """Texto con las cuatro esquinas del polígono de una pista, para el resumen por pantalla."""
    textos = []
    for latitud, longitud in POLIGONO_THR[pista]:
        textos.append("(" + format(latitud, ".7f") + ", " + format(longitud, ".7f") + ")")
    return " ".join(textos)


def resumen(tabla):
    """
    Líneas del resumen por pantalla, por pista: aeronaves únicas dentro del polígono / total, % que no entra,
    media de muestras de 1 s por aeronave dentro, estadísticas de altitud e IAS e histograma lateral.
    """
    lineas = ["Threshold (DER) altitude and IAS, polygon of " + str(SEMIANCHO_POLIGONO_M) + " m on each side of "
              "the axis and " + str(LARGO_POLIGONO_M) + " m before and after the DER, 1 s samples:"]
    for pista in planes.PISTAS_ANALIZADAS:
        de_la_pista = tabla[tabla["RUNWAY"] == pista]
        pasan = de_la_pista[de_la_pista["PASSES_THR"] == True]
        lineas.append("  " + pista + " polygon (lat, lon): " + texto_esquinas(pista))
        fuera = len(de_la_pista) - len(pasan)
        porcentaje_fuera = 0.0
        if len(de_la_pista) > 0:
            porcentaje_fuera = PORCENTAJE * fuera / len(de_la_pista)
        media_muestras = 0.0
        if len(pasan) > 0:
            media_muestras = pasan["THR_SAMPLES_INSIDE"].mean()
        lineas.append("    unique aircraft inside the polygon: " + str(len(pasan)) + " of " + str(len(de_la_pista))
                      + "; outside the filter: " + str(fuera) + " (" + format(porcentaje_fuera, ".1f")
                      + " %); mean 1 s samples per aircraft inside: " + format(media_muestras, ".1f"))
        lineas.append("    altitude: " + utilidades.texto_estadisticas(pasan["THR_ALT_FT"].dropna(), "ft"))
        lineas.append("    IAS:      " + utilidades.texto_estadisticas(pasan["THR_IAS_KT"].dropna(), "kt"))
        lineas.append("    lateral offset of the sample taken:")
        for linea in utilidades.lineas_histograma(de_la_pista["THR_LATERAL_OFFSET_M"].dropna(), TRAMO_HISTOGRAMA_M,
                                                  "m", MAXIMO_HISTOGRAMA_M):
            lineas.append("      " + linea)
    return lineas
