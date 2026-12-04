"""
viraje.py

Inicio del viraje de los despegues por la 24L y cruce del radial 234 del DVOR BCN.
Resultados: turn_24L.csv, turn_24L.kml (los puntos de inicio de giro para Google Earth) y
turn_sensitivity.csv (cómo cambia el resultado con los umbrales).

Cómo se busca el inicio del viraje (en el orden del enunciado; el detalle está en cada función):
    a) RA + TTA (BDS 5.0, una muestra cada 16 s): primera muestra con |RA| >= 3° cuyo TTA ha cambiado
       >= 3° hacia el mismo lado respecto a la muestra anterior. Dos casos especiales:
       - giro corto: en la muestra siguiente las alas ya están niveladas y el TTA ha cambiado >= 3°.
       - hueco: falta la muestra de en medio (más de 20 s entre dos) y el TTA ha cambiado >= 3° (VLG234R).
    b) Si el vuelo no tiene RA: primer cambio de TTA >= 3° respecto al primero del vuelo.
    c) Si tampoco: primer cambio de heading > 2° respecto al primero del vuelo.
    Después el instante se afina al segundo con el heading (cada 4 s, interpolado a 1 s).
    La columna METHOD dice cuál se ha usado (RA, TTA o HDG).

Ventana de la carta SID: rumbo de pista hasta 402 ft y alabeo antes de 500 ft. TURN_WINDOW dice si el
giro empieza antes ("Early"), dentro ("In window") o después ("Late") y TURN_BELOW_500FT si empieza por
debajo de 500 ft.

Radial 234: el radial de un punto es el rumbo magnético desde el DVOR (verdadero menos 1° E de variación).
TURN_RADIAL_DEG es el del inicio del giro y CROSSES_R234 dice si la trayectoria cruza el radial 234.
"""

import pandas as pd

from funciones import interpolacion
from funciones import planes
from funciones import radar
from funciones import utilidades

# Umbrales elegidos viendo los datos (la tabla de sensibilidad del resumen enseña cómo cambia el
# resultado con otros valores). Con los despegues de 04:00-08:00, en el tramo recto:
#   - RA 3°: el |RA| tiene una mediana de 0,5° y un P95 de 2,1°; por encima de 3° el avión ya alabea.
#   - TTA 3°: el mismo valor que el RA, para la derrota, que también llega cada 16 s.
#   - HDG 2°: el heading llega cada 4 s y entre dos detecciones seguidas cambia una mediana de 0,5°
#     (P95 1,9°).
UMBRAL_RA_DEG = 3
UMBRAL_TTA_DEG = 3
UMBRAL_HDG_DEG = 2

# Las muestras de BDS 5.0 (RA y TTA) llegan cada 16 s (cuatro vueltas de antena). Si entre dos muestras
# seguidas pasan más de 16 s + una vuelta de antena (4 s), se ha perdido la muestra de en medio.
HUECO_MAXIMO_ENTRE_MUESTRAS_S = 20

METODO_RA = "RA"
METODO_TTA = "TTA"
METODO_HDG = "HDG"

# Sentido del giro: el mismo signo que el RA (positivo, ala derecha abajo) y que el cambio de heading
# (positivo, el heading sube)
GIRO_DERECHA = 1
GIRO_IZQUIERDA = -1

# Ventana del inicio del viraje (carta de la SID de la 24L): se mantiene el rumbo de pista (244°) hasta
# 402 ft, que son los 394 ft de altura (HGT) de la carta más los 8 ft de elevación del umbral, y el alabeo
# se inicia por debajo de 500 ft (nota del AIP).
ALTITUD_MINIMA_INICIO_VIRAJE_FT = 402
ALTITUD_MAXIMA_INICIO_VIRAJE_FT = 500

# Valores de TURN_WINDOW. La altitud medida es una cota superior (el giro se detecta con datos cada 4-16 s):
# un "Early" seguro que gira antes de 402 ft; un "In window" o "Late" puede haber empezado algo antes.
VENTANA_ANTES = "Early"
VENTANA_DENTRO = "In window"
VENTANA_DESPUES = "Late"

# DVOR BCN y punto de costa que definen el radial 234 (datos de la carta SID)
DVOR_LAT = utilidades.gms_a_grados(41, 18, 25.6, "N")
DVOR_LON = utilidades.gms_a_grados(2, 6, 28.1, "E")
COSTA_LAT = utilidades.gms_a_grados(41, 16, 5.4, "N")
COSTA_LON = utilidades.gms_a_grados(2, 2, 0.0, "E")
VARIACION_MAGNETICA_ESTE_DEG = 1.0

# Los dos puntos están en el suelo: altura 0 para la proyección
ALTURA_SUELO_M = 0.0
DVOR_X, DVOR_Y = radar.proyectar(DVOR_LAT, DVOR_LON, ALTURA_SUELO_M)
COSTA_X, COSTA_Y = radar.proyectar(COSTA_LAT, COSTA_LON, ALTURA_SUELO_M)

FICHERO_RESULTADO = "turn_24L.csv"
FICHERO_KML = "turn_24L.kml"
FICHERO_SENSIBILIDAD = "turn_sensitivity.csv"

# Tabla de sensibilidad: (umbral que se varía, umbral de RA, umbral de HDG). Primero se varía el de
# heading con el RA en 3° y después el de RA con el heading en 2°.
COMBINACIONES_SENSIBILIDAD = [
    ("HDG", 3, 1),
    ("HDG", 3, 2),
    ("HDG", 3, 3),
    ("RA", 2, 2),
    ("RA", 3, 2),
    ("RA", 5, 2),
]


def radial_desde_dvor(latitud, longitud):
    """Radial del DVOR BCN en el que está el punto: rumbo verdadero desde el DVOR menos la variación (1° E)."""
    rumbo = utilidades.rumbo_verdadero(DVOR_LAT, DVOR_LON, latitud, longitud)
    return (rumbo - VARIACION_MAGNETICA_ESTE_DEG) % utilidades.GRADOS_VUELTA


def sentido_de(valor):
    """Sentido del giro según el signo de un valor (RA o cambio de rumbo): GIRO_DERECHA o GIRO_IZQUIERDA."""
    if valor < 0:
        return GIRO_IZQUIERDA
    return GIRO_DERECHA


def cambio_en_sentido(heading, referencia, sentido):
    """
    Cambio del heading respecto al de referencia (grados) contado en el sentido del giro: positivo si va
    hacia donde gira el avión y negativo si va hacia el otro lado.
    """
    return sentido * utilidades.diferencia_angulos(heading, referencia)


def refinar_con_heading(detecciones, muestra_anterior, muestra, umbral_hdg, sentido):
    """
    Entre la muestra anterior (por debajo del umbral) y la que pasa del umbral, primera detección desde la
    que el heading se mantiene cambiado al menos umbral_hdg respecto al de la muestra anterior, en el sentido
    del giro, en todas las detecciones hasta la muestra (las que no traen heading no cuentan). Si el cambio
    vuelve por debajo del umbral antes de la muestra, era un pico suelto y no vale.
    Si no hay muestra anterior, o no tiene heading, o ninguna detección cumple, devuelve la propia muestra.
    """
    if muestra_anterior is None:
        return muestra
    heading_referencia = detecciones.at[muestra_anterior, "BDS60_HDG"]
    if pd.isna(heading_referencia):
        return muestra
    candidata = None
    for indice in range(muestra_anterior + 1, muestra + 1):
        heading = detecciones.at[indice, "BDS60_HDG"]
        if pd.isna(heading):
            continue
        if cambio_en_sentido(heading, heading_referencia, sentido) >= umbral_hdg:
            if candidata is None:
                candidata = indice
        else:
            candidata = None     # no se mantiene hasta la muestra: se descarta la candidata
    if candidata is None:
        return muestra
    return candidata


def cambio_tta(detecciones, primera, segunda):
    """
    Cambio del TTA (grados, con signo: positivo si la derrota gira a la derecha) de la detección 'primera' a
    la 'segunda'. None si a alguna de las dos le falta el TTA.
    """
    derrota_antes = detecciones.at[primera, "BDS50_TTA"]
    derrota = detecciones.at[segunda, "BDS50_TTA"]
    if pd.isna(derrota_antes) or pd.isna(derrota):
        return None
    return utilidades.diferencia_angulos(derrota, derrota_antes)


def tta_cambia(detecciones, primera, segunda, sentido):
    """
    True si el TTA de la detección 'segunda' ha cambiado al menos UMBRAL_TTA_DEG respecto al de 'primera',
    en el sentido del giro. False si a alguna de las dos le falta el TTA.
    """
    cambio = cambio_tta(detecciones, primera, segunda)
    if cambio is None:
        return False
    return sentido * cambio >= UMBRAL_TTA_DEG


def sentido_giro_entre_muestras(detecciones, muestra_anterior, muestra):
    """
    Giro que ha cabido entero en un hueco de datos: entre dos muestras de BDS 5.0 seguidas pasan más de
    HUECO_MAXIMO_ENTRE_MUESTRAS_S (16 s + una vuelta de antena: se han perdido detecciones y falta la muestra
    BDS 5.0 de en medio, la que habría visto el alabeo) y las dos tienen las alas casi niveladas (|RA| por
    debajo del umbral). Ninguna de las dos tiene un RA grande, pero la derrota ha girado: si el TTA ha cambiado
    al menos UMBRAL_TTA_DEG de una a otra, devuelve el sentido de ese cambio (GIRO_DERECHA o GIRO_IZQUIERDA).
    Si no, None. Es el caso de VLG234R: 32 s entre sus dos muestras y el TTA 51° a la izquierda.
    Sin hueco no se aplica: con muestras cada 16 s, un RA por debajo del umbral es solo un alabeo pequeño
    (una corrección de rumbo), aunque la derrota se mueva unos grados.
    """
    hueco = detecciones.at[muestra, "TIME_S"] - detecciones.at[muestra_anterior, "TIME_S"]
    if hueco <= HUECO_MAXIMO_ENTRE_MUESTRAS_S:
        return None
    cambio = cambio_tta(detecciones, muestra_anterior, muestra)
    if cambio is None or abs(cambio) < UMBRAL_TTA_DEG:
        return None
    return sentido_de(cambio)


def siguiente_muestra_ra(detecciones, muestra):
    """Índice de la siguiente detección con RA (la siguiente muestra de BDS 5.0), o None si no hay."""
    for indice in range(muestra + 1, len(detecciones)):
        if not pd.isna(detecciones.at[indice, "BDS50_RA"]):
            return indice
    return None


def tta_confirma_giro(detecciones, muestra_anterior, muestra, sentido, umbral_ra):
    """
    True si la derrota del avión también gira, no solo el morro:
      - el TTA de la muestra ha cambiado al menos UMBRAL_TTA_DEG respecto al de la muestra anterior (16 s
        antes), en el sentido del giro (la regla general); o
      - el giro ha cabido entero entre esta muestra y la siguiente: en la siguiente el avión ya vuelve a
        tener las alas casi niveladas (|RA| por debajo de umbral_ra) y su TTA ha cambiado al menos
        UMBRAL_TTA_DEG respecto al de esta, en el sentido del giro. Sin este caso, un giro rápido justo
        después de la muestra de RA no se confirmaría nunca y se tomaría un giro posterior.
    """
    if muestra_anterior is not None and tta_cambia(detecciones, muestra_anterior, muestra, sentido):
        return True
    siguiente = siguiente_muestra_ra(detecciones, muestra)
    if siguiente is None:
        return False
    if abs(detecciones.at[siguiente, "BDS50_RA"]) >= umbral_ra:
        return False
    return tta_cambia(detecciones, muestra, siguiente, sentido)


def giro_confirmado(detecciones, muestra_anterior, muestra, umbral_hdg, sentido):
    """
    Resultado de inicio_por_muestras cuando la muestra 'muestra' confirma el giro: lo afina con el heading
    entre la muestra anterior y esta. Devuelve (índice del inicio del viraje, índice de la muestra, heading
    de referencia: el de la muestra anterior o None, sentido del giro).
    """
    referencia = None
    if muestra_anterior is not None:
        referencia = interpolacion.valor_o_nada(detecciones.at[muestra_anterior, "BDS60_HDG"])
    inicio = refinar_con_heading(detecciones, muestra_anterior, muestra, umbral_hdg, sentido)
    return inicio, muestra, referencia, sentido


def inicio_por_muestras(detecciones, valores, umbral, umbral_hdg, comprobar_tta):
    """
    Métodos a) y b). 'valores' tiene, para cada detección, cuánto indica giro con su signo (el RA o el
    cambio de TTA) o None si en esa detección no hay muestra. Busca la primera muestra con |valor| >= umbral
    (y, si comprobar_tta es True, con el TTA cambiado respecto a la muestra anterior en el mismo sentido) y la
    afina con el heading entre la muestra anterior y esta, en el sentido que da el signo del valor.
    Si comprobar_tta es True (método del RA con TTA), una muestra con |valor| por debajo del umbral también
    confirma el giro si llega tras un hueco de datos y el TTA ha cambiado al menos UMBRAL_TTA_DEG desde la
    muestra anterior: el giro ha cabido entero en el hueco (sentido_giro_entre_muestras); el sentido es
    entonces el del cambio de TTA.
    Devuelve (índice del inicio del viraje, índice de la muestra que lo confirma, heading de referencia: el
    de la muestra anterior o None, sentido del giro), o (None, None, None, None) si ninguna muestra confirma
    el giro.
    """
    muestra_anterior = None
    for indice in range(len(valores)):
        if valores[indice] is None:
            continue
        if abs(valores[indice]) >= umbral:
            sentido = sentido_de(valores[indice])
            confirmado = True
            if comprobar_tta:
                confirmado = tta_confirma_giro(detecciones, muestra_anterior, indice, sentido, umbral)
            if confirmado:
                return giro_confirmado(detecciones, muestra_anterior, indice, umbral_hdg, sentido)
        elif comprobar_tta and muestra_anterior is not None:
            sentido = sentido_giro_entre_muestras(detecciones, muestra_anterior, indice)
            if sentido is not None:
                return giro_confirmado(detecciones, muestra_anterior, indice, umbral_hdg, sentido)
        muestra_anterior = indice
    return None, None, None, None


def valores_ra(detecciones):
    """RA de cada detección, con su signo (None si no trae RA)."""
    valores = []
    for alabeo in detecciones["BDS50_RA"]:
        if pd.isna(alabeo):
            valores.append(None)
        else:
            valores.append(alabeo)
    return valores


def valores_tta(detecciones):
    """Cambio de TTA de cada detección respecto al primer TTA del vuelo, con su signo (None si no trae TTA)."""
    valores = []
    referencia = None
    for derrota in detecciones["BDS50_TTA"]:
        if pd.isna(derrota):
            valores.append(None)
            continue
        if referencia is None:
            referencia = derrota
        valores.append(utilidades.diferencia_angulos(derrota, referencia))
    return valores


def inicio_por_heading(detecciones, umbral_hdg):
    """
    Método c): primera detección cuyo heading se separa más de umbral_hdg del primero. Devuelve (índice,
    heading de referencia: el primero del vuelo, sentido del cambio), o (None, None, None) si no hay.
    """
    referencia = None
    for indice in range(len(detecciones)):
        heading = detecciones.at[indice, "BDS60_HDG"]
        if pd.isna(heading):
            continue
        if referencia is None:
            referencia = heading
        else:
            cambio = utilidades.diferencia_angulos(heading, referencia)
            if abs(cambio) > umbral_hdg:
                return indice, referencia, sentido_de(cambio)
    return None, None, None


def inicio_viraje(detecciones, umbral_ra, umbral_hdg):
    """
    Devuelve (índice de la detección de inicio del viraje, método, índice de la muestra que lo confirma,
    heading de referencia, sentido del giro). Con el método HDG no hay muestra (None). Si no se encuentra:
    (None, None, None, None, None).
    """
    # Con el RA, el giro se confirma también con el TTA si el vuelo lo envía; si no, solo con el RA
    tiene_tta = detecciones["BDS50_TTA"].notna().any()
    indice, muestra, referencia, sentido = inicio_por_muestras(detecciones, valores_ra(detecciones), umbral_ra,
                                                               umbral_hdg, tiene_tta)
    if indice is not None:
        return indice, METODO_RA, muestra, referencia, sentido
    indice, muestra, referencia, sentido = inicio_por_muestras(detecciones, valores_tta(detecciones),
                                                               UMBRAL_TTA_DEG, umbral_hdg, False)
    if indice is not None:
        return indice, METODO_TTA, muestra, referencia, sentido
    indice, referencia, sentido = inicio_por_heading(detecciones, umbral_hdg)
    if indice is not None:
        return indice, METODO_HDG, None, referencia, sentido
    return None, None, None, None, None


def inicio_al_segundo(detecciones, indice, referencia, sentido, umbral_hdg):
    """
    Afina al segundo el inicio del viraje que ha dado la detección 'indice': entre la detección anterior y
    esta, con el heading interpolado en línea recta, la primera muestra de 1 s cuyo heading se separa al menos
    umbral_hdg del de referencia en el sentido del giro. Devuelve (muestra de 1 s, heading en ese instante).
    Si no se puede afinar, o si el heading de la propia detección no llega al umbral en ese sentido (el inicio
    es entonces la detección de la muestra de RA o TTA), la muestra de la propia detección y su heading.
    Como el heading interpolado va en línea recta, una vez que llega al umbral se mantiene hasta la detección.
    """
    propia = interpolacion.muestras_entre(detecciones, indice)[0]
    if indice == 0 or referencia is None:
        return propia, propia["BDS60_HDG"]
    heading_antes = detecciones.at[indice - 1, "BDS60_HDG"]
    heading_despues = detecciones.at[indice, "BDS60_HDG"]
    if pd.isna(heading_antes) or pd.isna(heading_despues):
        return propia, propia["BDS60_HDG"]
    if cambio_en_sentido(heading_despues, referencia, sentido) < umbral_hdg:
        return propia, propia["BDS60_HDG"]

    instante_antes = detecciones.at[indice - 1, "TIME_S"]
    hueco = detecciones.at[indice, "TIME_S"] - instante_antes
    for muestra in interpolacion.muestras_entre(detecciones, indice - 1):
        fraccion = (muestra["TIME_S"] - instante_antes) / hueco
        heading = interpolacion.heading_lineal(heading_antes, heading_despues, fraccion)
        if cambio_en_sentido(heading, referencia, sentido) >= umbral_hdg:
            return muestra, heading
    return propia, propia["BDS60_HDG"]


def cruza_radial_234(detecciones):
    """True si algún tramo entre dos detecciones seguidas corta la semirrecta DVOR -> punto de costa (plano x, y)."""
    for indice in range(len(detecciones) - 1):
        if utilidades.tramo_corta_semirrecta(DVOR_X, DVOR_Y, COSTA_X, COSTA_Y,
                                             detecciones.at[indice, "X_NM"], detecciones.at[indice, "Y_NM"],
                                             detecciones.at[indice + 1, "X_NM"], detecciones.at[indice + 1, "Y_NM"]):
            return True
    return False


def ventana_viraje(altitud):
    """Early (por debajo de 402 ft), In window (de 402 a menos de 500 ft) o Late (500 ft o más)."""
    if altitud < ALTITUD_MINIMA_INICIO_VIRAJE_FT:
        return VENTANA_ANTES
    if altitud < ALTITUD_MAXIMA_INICIO_VIRAJE_FT:
        return VENTANA_DENTRO
    return VENTANA_DESPUES


def calcular_viraje(trayectorias):
    """Tabla de turn_24L.csv: una fila por despegue de la 24L, con los umbrales del principio del módulo."""
    filas = []
    for detecciones in radar.lista_despegues(trayectorias, planes.PISTA_24L):
        fila = radar.datos_plan(detecciones)
        del fila["RUNWAY"]      # el fichero es solo de la 24L

        # Detección de inicio del giro (RA, TTA o HDG) y columnas vacías por si no se encuentra
        indice, metodo, muestra, referencia, sentido = inicio_viraje(detecciones, UMBRAL_RA_DEG, UMBRAL_HDG_DEG)
        fila["TURN_TIME"] = None
        fila["TURN_LAT"] = None
        fila["TURN_LON"] = None
        fila["TURN_X_NM"] = None
        fila["TURN_Y_NM"] = None
        fila["TURN_ALT_FT"] = None
        fila["RA_DEG"] = None
        fila["HDG_DEG"] = None
        fila["TTA_DEG"] = None
        fila["RA_SAMPLE_TIME"] = None
        fila["METHOD"] = metodo
        fila["TURN_BELOW_500FT"] = None
        fila["TURN_WINDOW"] = None
        fila["TURN_RADIAL_DEG"] = None
        if indice is not None:
            # Punto de inicio afinado al segundo con el heading
            punto, heading = inicio_al_segundo(detecciones, indice, referencia, sentido, UMBRAL_HDG_DEG)
            altitud = punto["ALT_CORRECTED_FT"]
            fila["TURN_TIME"] = utilidades.segundos_a_hora_ms(punto["TIME_S"])
            fila["TURN_LAT"] = punto["LAT"]
            fila["TURN_LON"] = punto["LON"]
            fila["TURN_X_NM"] = punto["X_NM"]
            fila["TURN_Y_NM"] = punto["Y_NM"]
            fila["TURN_ALT_FT"] = altitud
            fila["HDG_DEG"] = heading
            # RA y TTA: los de la muestra que confirma el giro (con el método HDG, los de la detección de inicio)
            indice_bds50 = indice
            if muestra is not None:
                indice_bds50 = muestra
                fila["RA_SAMPLE_TIME"] = utilidades.segundos_a_hora_ms(detecciones.at[muestra, "TIME_S"])
            fila["RA_DEG"] = detecciones.at[indice_bds50, "BDS50_RA"]
            fila["TTA_DEG"] = detecciones.at[indice_bds50, "BDS50_TTA"]
            # Ventana de la carta SID y radial del punto de inicio
            if altitud is not None:
                fila["TURN_BELOW_500FT"] = altitud < ALTITUD_MAXIMA_INICIO_VIRAJE_FT
                fila["TURN_WINDOW"] = ventana_viraje(altitud)
            fila["TURN_RADIAL_DEG"] = radial_desde_dvor(fila["TURN_LAT"], fila["TURN_LON"])
        # El cruce del radial 234 se mira en toda la trayectoria, haya o no inicio de giro
        fila["CROSSES_R234"] = cruza_radial_234(detecciones)
        filas.append(fila)
    return pd.DataFrame(filas)


def tabla_sensibilidad(trayectorias):
    """
    Tabla de turn_sensitivity.csv: para cada combinación de COMBINACIONES_SENSIBILIDAD, cuántos despegues
    tienen inicio de viraje, la mediana de su altitud, cuántos empiezan por debajo de 500 ft y cuántos dentro
    de la ventana de 402 a 500 ft.
    Solo sirve para la memoria: no cambia los umbrales con los que se calcula turn_24L.csv.
    """
    despegues = radar.lista_despegues(trayectorias, planes.PISTA_24L)
    filas = []
    for umbral_variado, umbral_ra, umbral_hdg in COMBINACIONES_SENSIBILIDAD:
        altitudes = []
        por_debajo = 0
        en_ventana = 0
        for detecciones in despegues:
            indice, metodo, muestra, referencia, sentido = inicio_viraje(detecciones, umbral_ra, umbral_hdg)
            if indice is None:
                continue
            punto, heading = inicio_al_segundo(detecciones, indice, referencia, sentido, umbral_hdg)
            altitud = punto["ALT_CORRECTED_FT"]
            if altitud is None:
                continue
            altitudes.append(altitud)
            if altitud < ALTITUD_MAXIMA_INICIO_VIRAJE_FT:
                por_debajo = por_debajo + 1
            if ventana_viraje(altitud) == VENTANA_DENTRO:
                en_ventana = en_ventana + 1
        mediana = None
        if len(altitudes) > 0:
            mediana = pd.Series(altitudes).median()
        filas.append({
            "VARIED_THRESHOLD": umbral_variado,
            "RA_THRESHOLD_DEG": umbral_ra,
            "HDG_THRESHOLD_DEG": umbral_hdg,
            "TURNS_WITH_ALTITUDE": len(altitudes),
            "MEDIAN_TURN_ALT_FT": mediana,
            "TURNS_BELOW_500FT": por_debajo,
            "TURNS_IN_WINDOW": en_ventana,
        })
    return pd.DataFrame(filas)


def coordenadas_kml(latitud, longitud):
    """Coordenadas en el formato de KML: "longitud,latitud,altura" (altura 0, pegado al suelo)."""
    return format(longitud, ".8f") + "," + format(latitud, ".8f") + ",0"


def marcador_kml(nombre, descripcion, latitud, longitud):
    """Líneas de un marcador (Placemark) de KML."""
    return [
        "    <Placemark>",
        "      <name>" + nombre + "</name>",
        "      <description>" + descripcion + "</description>",
        "      <Point><coordinates>" + coordenadas_kml(latitud, longitud) + "</coordinates></Point>",
        "    </Placemark>",
    ]


def escribir_kml(tabla, ruta):
    """
    Escribe el KML para Google Earth: un marcador por inicio de giro (con el callsign), el DVOR BCN y la
    línea del radial 234 desde el DVOR hasta el punto de costa. Se escribe como texto.
    """
    lineas = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        "  <Document>",
        "    <name>Start of turn, RWY 24L departures</name>",
    ]
    lineas.extend(marcador_kml("DVOR BCN", "DVOR-DME BCN", DVOR_LAT, DVOR_LON))
    lineas.extend([
        "    <Placemark>",
        "      <name>R-234 BCN</name>",
        "      <description>Radial 234 of DVOR BCN up to the coast point</description>",
        "      <LineString><coordinates>" + coordenadas_kml(DVOR_LAT, DVOR_LON) + " "
        + coordenadas_kml(COSTA_LAT, COSTA_LON) + "</coordinates></LineString>",
        "    </Placemark>",
    ])
    con_inicio = tabla.dropna(subset=["TURN_LAT"])
    for indice in con_inicio.index:
        descripcion = ("ATOT " + con_inicio.at[indice, "ATOT"] + ", turn " + con_inicio.at[indice, "TURN_TIME"]
                       + ", method " + con_inicio.at[indice, "METHOD"])
        altitud = con_inicio.at[indice, "TURN_ALT_FT"]
        if not pd.isna(altitud):
            descripcion = descripcion + ", altitude " + format(altitud, ".0f") + " ft"
        lineas.extend(marcador_kml(con_inicio.at[indice, "CALLSIGN"], descripcion,
                                   con_inicio.at[indice, "TURN_LAT"], con_inicio.at[indice, "TURN_LON"]))
    lineas.append("  </Document>")
    lineas.append("</kml>")

    with open(ruta, "w", encoding="utf-8") as fichero:
        fichero.write("\n".join(lineas) + "\n")


def resumen(tabla):
    """Líneas del resumen por pantalla: método, por debajo de 500 ft, cruce del R-234 y rango del radial."""
    lineas = ["Start of turn (24L), thresholds RA " + str(UMBRAL_RA_DEG) + " deg, TTA " + str(UMBRAL_TTA_DEG)
              + " deg, HDG " + str(UMBRAL_HDG_DEG) + " deg:"]
    lineas.append("  radial of the coast point (check, should be 234): "
                  + format(radial_desde_dvor(COSTA_LAT, COSTA_LON), ".2f") + " deg")
    if len(tabla) == 0:
        lineas.append("  no departures")
        return lineas
    texto_metodos = "  " + str(len(tabla)) + " departures; method"
    for metodo in (METODO_RA, METODO_TTA, METODO_HDG):
        texto_metodos = texto_metodos + " " + metodo + ": " + str((tabla["METHOD"] == metodo).sum()) + ","
    texto_metodos = texto_metodos + " not found: " + str(tabla["METHOD"].isna().sum())
    lineas.append(texto_metodos)
    lineas.append("  start of turn below " + str(ALTITUD_MAXIMA_INICIO_VIRAJE_FT) + " ft: "
                  + str((tabla["TURN_BELOW_500FT"] == True).sum()))
    lineas.append("  window " + str(ALTITUD_MINIMA_INICIO_VIRAJE_FT) + "-" + str(ALTITUD_MAXIMA_INICIO_VIRAJE_FT)
                  + " ft: " + VENTANA_ANTES + " " + str((tabla["TURN_WINDOW"] == VENTANA_ANTES).sum())
                  + ", " + VENTANA_DENTRO + " " + str((tabla["TURN_WINDOW"] == VENTANA_DENTRO).sum())
                  + ", " + VENTANA_DESPUES + " " + str((tabla["TURN_WINDOW"] == VENTANA_DESPUES).sum()))
    lineas.append("  altitude at the start of turn: "
                  + utilidades.texto_estadisticas(tabla["TURN_ALT_FT"].dropna(), "ft"))
    lineas.append("  crossing R-234: " + str((tabla["CROSSES_R234"] == True).sum()))
    radiales = tabla["TURN_RADIAL_DEG"].dropna()
    if len(radiales) > 0:
        lineas.append("  radial of the start of turn: from " + format(radiales.min(), ".1f") + " to "
                      + format(radiales.max(), ".1f") + " deg (median " + format(radiales.median(), ".1f") + ")")
    return lineas


def resumen_sensibilidad(tabla):
    """Líneas del resumen por pantalla con la tabla de sensibilidad."""
    lineas = ["Start of turn, sensitivity to the thresholds (TTA " + str(UMBRAL_TTA_DEG) + " deg):",
              "  varied  RA(deg)  HDG(deg)  turns  median alt(ft)  below 500 ft  in window"]
    for indice in tabla.index:
        mediana = tabla.at[indice, "MEDIAN_TURN_ALT_FT"]
        texto_mediana = "-"
        if not pd.isna(mediana):
            texto_mediana = format(mediana, ".1f")
        lineas.append("  " + format(tabla.at[indice, "VARIED_THRESHOLD"], "<6")
                      + "  " + format(str(tabla.at[indice, "RA_THRESHOLD_DEG"]), ">7")
                      + "  " + format(str(tabla.at[indice, "HDG_THRESHOLD_DEG"]), ">8")
                      + "  " + format(str(tabla.at[indice, "TURNS_WITH_ALTITUDE"]), ">5")
                      + "  " + format(texto_mediana, ">14")
                      + "  " + format(str(tabla.at[indice, "TURNS_BELOW_500FT"]), ">12")
                      + "  " + format(str(tabla.at[indice, "TURNS_IN_WINDOW"]), ">9"))
    return lineas
