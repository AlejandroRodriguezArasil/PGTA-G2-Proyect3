"""
separaciones.py

Separaciones entre despegues consecutivos de LEBL por la 24L y la 06R: mínima radar, estela y LoA,
en las dos zonas ATC del enunciado. Resultados: separations.csv (una fila por pareja) y
separation_samples.csv (cada muestra de distancia, para el dashboard).

Parejas: todos los despegues del periodo por la 24L y la 06R se ordenan por ATOT, sin separar por pista,
y cada uno forma pareja con el siguiente (el precedente y el sucesivo). Así también son pareja dos
despegues seguidos por pistas distintas (el formulario pregunta, por ejemplo, la LoA entre VLG365N, 06R,
y VLG3YR, 24L). LEADER_RUNWAY y FOLLOWER_RUNWAY dicen la pista de cada uno.

Zona TWR (solo la primera detección radar del sucesivo): la primera detección del sucesivo que está
pasado el DER de SU pista (distancia a lo largo del eje > 0), a 0,5 NM o más del DER y con la
distancia al DER aumentando respecto a la detección anterior (se está alejando). En ese instante:
    - la posición del precedente se interpola en línea recta entre sus detecciones de antes y después;
    - su altitud es la de su detección anterior más la IVV por el tiempo transcurrido (como en el
      ejemplo del enunciado);
    - se calculan la distancia 2D en el plano estereográfico (NM) y la diferencia de altitud (ft).
Si el precedente ya no tiene ninguna detección después de ese instante pero la última es de hace como mucho
una vuelta de antena (MAXIMA_ANTIGUEDAD_PRECEDENTE_S, 5 s), se usan su posición y su altitud tal cual, sin
extrapolar. Si es más antigua (ha salido de la zona o pasa de 6000 ft), LEADER_OUT_TWR = True, las
distancias quedan vacías y no hay incumplimiento por distancia.

Zona TMA: cada detección del sucesivo posterior a la de TWR, mientras el precedente tenga datos
(interpolado igual, con la misma regla de los 5 s). Se cuenta un solo alcance por pareja, el mínimo, como
dice el enunciado.

Criterios:
    - Radar (TWR y TMA): incumplimiento si la distancia < 3 NM.
    - Estela: distancia mínima según la tabla precedente -> sucesiva (y tiempo mínimo en TWR, con el
      tiempo entre despegues = diferencia de ATOT). TWR: incumplimiento por distancia, por tiempo y
      global (si falla cualquiera de las dos). TMA: solo distancia. Combinación fuera de la tabla: NA.
    - LoA (solo TWR): distancia mínima según la clase de motor de los dos y si siguen la misma SID. Las
      tablas de misma SID son de cada pista, así que dos despegues por pistas distintas son "distinta SID".
    - Pérdida de separación operativa (radar y estela): incumplimiento horizontal y, a la vez,
      diferencia de altitud < 1000 ft (en TMA, en el instante del mínimo). Si no se conoce la
      altitud de alguno de los dos, no se puede decir que la haya: False.
"""

import pandas as pd

from funciones import planes
from funciones import radar
from funciones import umbral
from funciones import utilidades

# Mínima radar (zona TWR y TMA) y diferencia de altitud por debajo de la cual hay pérdida de
# separación operativa (datos del enunciado)
MINIMA_RADAR_NM = 3
DIFERENCIA_ALTITUD_OPERATIVA_FT = 1000

# Zona TWR: la primera detección del sucesivo a 0,5 NM o más del DER, alejándose
DISTANCIA_MINIMA_DER_NM = 0.5

SEGUNDOS_POR_MINUTO = 60

# Antigüedad máxima de la última detección del precedente para usarla cuando ya no tiene detección después
# del instante del sucesivo: una vuelta de antena (el radar da una detección cada 4 s), con 1 s de margen
MAXIMA_ANTIGUEDAD_PRECEDENTE_S = 5

# Separación por estela (tabla del enunciado), precedente -> sucesiva: (distancia NM, tiempo s).
# El tiempo solo se usa en la zona TWR; None = sin tiempo mínimo (Heavy -> Heavy).
# Las combinaciones que no están en la tabla no tienen separación por estela (NA).
TABLA_ESTELA = {
    ("Super Heavy", "Heavy"): (6, 2 * 60),
    ("Super Heavy", "Medium"): (7, 3 * 60),
    ("Super Heavy", "Light"): (8, 3 * 60),
    ("Heavy", "Heavy"): (4, None),
    ("Heavy", "Medium"): (5, 2 * 60),
    ("Heavy", "Light"): (6, 2 * 60),
    ("Medium", "Light"): (5, 2 * 60),
}

# Separación por LoA (carta de acuerdo LECB-LEBL, solo zona TWR), por clase de motor:
# TABLA_LOA[precedente][sucesiva] = (distancia NM con misma SID, distancia NM con distinta SID)
TABLA_LOA = {
    "HP": {"HP": (5, 3), "R": (5, 3), "LP": (5, 3), "NR+": (3, 3), "NR-": (3, 3), "NR": (3, 3)},
    "R": {"HP": (7, 5), "R": (5, 3), "LP": (5, 3), "NR+": (3, 3), "NR-": (3, 3), "NR": (3, 3)},
    "LP": {"HP": (8, 6), "R": (6, 4), "LP": (5, 3), "NR+": (3, 3), "NR-": (3, 3), "NR": (3, 3)},
    "NR+": {"HP": (11, 8), "R": (9, 6), "LP": (9, 6), "NR+": (5, 3), "NR-": (3, 3), "NR": (3, 3)},
    "NR-": {"HP": (9, 9), "R": (9, 9), "LP": (9, 9), "NR+": (9, 6), "NR-": (5, 3), "NR": (3, 3)},
    "NR": {"HP": (9, 9), "R": (9, 9), "LP": (9, 9), "NR+": (9, 9), "NR-": (9, 9), "NR": (5, 3)},
}

NO_APLICA = "NA"
ZONA_TWR = "TWR"
ZONA_TMA = "TMA"

FICHERO_RESULTADO = "separations.csv"
FICHERO_MUESTRAS = "separation_samples.csv"


def posicion_precedente(precedente, instante):
    """
    Posición (x, y en NM) y altitud (ft) del precedente en 'instante'. La posición se interpola en línea
    recta entre su detección de antes y la de después; la altitud es la de la detección de antes más su
    IVV por el tiempo transcurrido (sin IVV, la de la detección de antes; sin altitud, None).
    Si el instante es posterior a su última detección pero esta es de hace como mucho
    MAXIMA_ANTIGUEDAD_PRECEDENTE_S, se usan la posición y la altitud de esa última detección, sin extrapolar
    (es la última información que había del precedente).
    Devuelve None si el instante está fuera de sus datos (todavía no había despegado, o su última detección
    es más antigua: ya ha salido de la zona o ha pasado de 6000 ft).
    """
    ultima = len(precedente) - 1
    if instante < precedente.at[0, "TIME_S"]:
        return None
    if instante > precedente.at[ultima, "TIME_S"]:
        if instante - precedente.at[ultima, "TIME_S"] > MAXIMA_ANTIGUEDAD_PRECEDENTE_S:
            return None
        altitud_ultima = precedente.at[ultima, "ALT_CORRECTED_FT"]
        if pd.isna(altitud_ultima):
            altitud_ultima = None
        return precedente.at[ultima, "X_NM"], precedente.at[ultima, "Y_NM"], altitud_ultima

    antes = 0
    while antes < ultima and precedente.at[antes + 1, "TIME_S"] <= instante:
        antes = antes + 1
    despues = antes
    if antes < ultima:
        despues = antes + 1

    instante_antes = precedente.at[antes, "TIME_S"]
    x, y = utilidades.interpolar_posicion(instante, instante_antes,
                                          precedente.at[antes, "X_NM"], precedente.at[antes, "Y_NM"],
                                          precedente.at[despues, "TIME_S"],
                                          precedente.at[despues, "X_NM"], precedente.at[despues, "Y_NM"])

    altitud = precedente.at[antes, "ALT_CORRECTED_FT"]
    ivv = precedente.at[antes, "BDS60_IVV"]
    if pd.isna(altitud):
        altitud = None
    elif not pd.isna(ivv):
        altitud = altitud + ivv * (instante - instante_antes) / SEGUNDOS_POR_MINUTO
    return x, y, altitud


def deteccion_twr(sucesivo, eje):
    """
    Índice de la detección de la zona TWR del sucesivo: la primera pasado el DER (distancia a lo largo del
    eje > 0), a DISTANCIA_MINIMA_DER_NM o más del DER y más lejos del DER que la detección anterior.
    Devuelve None si no hay ninguna.
    """
    x_der = eje[0]
    y_der = eje[1]
    distancia_anterior = None
    for indice in range(len(sucesivo)):
        x = sucesivo.at[indice, "X_NM"]
        y = sucesivo.at[indice, "Y_NM"]
        distancia_der = utilidades.distancia_nm(x_der, y_der, x, y)
        a_lo_largo_m, lateral_m = umbral.posicion_respecto_eje(x, y, eje)
        if (distancia_anterior is not None and a_lo_largo_m > 0
                and distancia_der >= DISTANCIA_MINIMA_DER_NM and distancia_der > distancia_anterior):
            return indice
        distancia_anterior = distancia_der
    return None


def diferencia_altitud(altitud_1, altitud_2):
    """Diferencia de altitud en valor absoluto (ft), o None si falta alguna de las dos."""
    if altitud_1 is None or altitud_2 is None or pd.isna(altitud_1) or pd.isna(altitud_2):
        return None
    return abs(altitud_1 - altitud_2)


def hay_perdida_operativa(incumplimiento, diferencia):
    """Pérdida de separación operativa: incumplimiento horizontal y diferencia de altitud < 1000 ft."""
    return incumplimiento and diferencia is not None and diferencia < DIFERENCIA_ALTITUD_OPERATIVA_FT


def es_misma_sid(precedente, sucesivo):
    """
    Misma SID a efectos de la LoA: los dos por la misma pista y con el mismo grupo de la tabla de misma SID
    de esa pista (no vacío) o la misma SID exacta. Por pistas distintas, sin SID ("-") o con una SID fuera de
    las tablas y distinta, es distinta SID.
    """
    if precedente.at[0, "PistaDesp"] != sucesivo.at[0, "PistaDesp"]:
        return False
    grupo_precedente = precedente.at[0, "GRUPO_MISMA_SID"]
    grupo_sucesivo = sucesivo.at[0, "GRUPO_MISMA_SID"]
    if not pd.isna(grupo_precedente) and grupo_precedente == grupo_sucesivo:
        return True
    sid_precedente = precedente.at[0, "SID"]
    return sid_precedente != planes.SID_VACIA and sid_precedente == sucesivo.at[0, "SID"]


def muestra(precedente, sucesivo, zona, instante, distancia, diferencia):
    """Fila de separation_samples.csv."""
    return {
        "LEADER_CALLSIGN": precedente.at[0, "Indicativo"],
        "FOLLOWER_CALLSIGN": sucesivo.at[0, "Indicativo"],
        "RUNWAY": sucesivo.at[0, "PistaDesp"],
        "ZONE": zona,
        "TIME": utilidades.segundos_a_hora_ms(instante),
        "DIST_NM": distancia,
        "ALT_DIFF_FT": diferencia,
    }


def distancias_pareja(precedente, sucesivo, eje):
    """
    Distancias de una pareja en las dos zonas. Devuelve un diccionario con:
        twr_instante, twr_distancia, twr_diferencia   (None si no hay)
        tma_instante, tma_distancia, tma_diferencia   (el alcance mínimo; None si no hay)
        precedente_fuera                              True si en el instante TWR el precedente ya no tiene datos
        muestras                                      filas de separation_samples.csv
    """
    resultado = {
        "twr_instante": None, "twr_distancia": None, "twr_diferencia": None,
        "tma_instante": None, "tma_distancia": None, "tma_diferencia": None,
        "precedente_fuera": False, "muestras": [],
    }

    indice_twr = deteccion_twr(sucesivo, eje)
    if indice_twr is None:
        return resultado

    for indice in range(indice_twr, len(sucesivo)):
        instante = sucesivo.at[indice, "TIME_S"]
        posicion = posicion_precedente(precedente, instante)
        if posicion is None:
            if indice == indice_twr:
                resultado["precedente_fuera"] = True
            break     # el precedente ya no tiene datos: se acaba la comparación

        x_precedente, y_precedente, altitud_precedente = posicion
        distancia = utilidades.distancia_nm(x_precedente, y_precedente,
                                            sucesivo.at[indice, "X_NM"], sucesivo.at[indice, "Y_NM"])
        diferencia = diferencia_altitud(sucesivo.at[indice, "ALT_CORRECTED_FT"], altitud_precedente)

        if indice == indice_twr:
            resultado["twr_instante"] = instante
            resultado["twr_distancia"] = distancia
            resultado["twr_diferencia"] = diferencia
            resultado["muestras"].append(muestra(precedente, sucesivo, ZONA_TWR, instante, distancia, diferencia))
        else:
            resultado["muestras"].append(muestra(precedente, sucesivo, ZONA_TMA, instante, distancia, diferencia))
            if resultado["tma_distancia"] is None or distancia < resultado["tma_distancia"]:
                resultado["tma_instante"] = instante
                resultado["tma_distancia"] = distancia
                resultado["tma_diferencia"] = diferencia
    return resultado


def es_menor(distancia, minima):
    """True si hay distancia medida y es menor que la mínima (sin distancia no hay incumplimiento)."""
    return distancia is not None and distancia < minima


def hora_o_vacio(instante):
    """Hora hh:mm:ss.sss de un instante, o None si no hay instante."""
    if instante is None:
        return None
    return utilidades.segundos_a_hora_ms(instante)


def calcular_pareja(precedente, sucesivo, eje):
    """Devuelve (fila de separations.csv, muestras de separation_samples.csv) de una pareja."""
    distancias = distancias_pareja(precedente, sucesivo, eje)
    twr_distancia = distancias["twr_distancia"]
    twr_diferencia = distancias["twr_diferencia"]
    tma_distancia = distancias["tma_distancia"]
    tma_diferencia = distancias["tma_diferencia"]

    # Radar
    inc_radar_twr = es_menor(twr_distancia, MINIMA_RADAR_NM)
    inc_radar_tma = es_menor(tma_distancia, MINIMA_RADAR_NM)

    # Estela
    tiempo_entre = int(sucesivo.at[0, "ATOT_S"] - precedente.at[0, "ATOT_S"])
    estela_precedente = precedente.at[0, "Estela"]
    estela_sucesivo = sucesivo.at[0, "Estela"]
    estela_distancia = None
    estela_tiempo = None
    inc_estela_twr_distancia = NO_APLICA
    inc_estela_twr_tiempo = NO_APLICA
    inc_estela_twr = NO_APLICA
    perdida_estela_twr = NO_APLICA
    inc_estela_tma = NO_APLICA
    perdida_estela_tma = NO_APLICA
    if (estela_precedente, estela_sucesivo) in TABLA_ESTELA:
        estela_distancia, estela_tiempo = TABLA_ESTELA[(estela_precedente, estela_sucesivo)]
        inc_estela_twr_distancia = es_menor(twr_distancia, estela_distancia)
        if estela_tiempo is not None:
            inc_estela_twr_tiempo = tiempo_entre < estela_tiempo
        inc_estela_twr = inc_estela_twr_distancia or inc_estela_twr_tiempo == True
        perdida_estela_twr = hay_perdida_operativa(inc_estela_twr, twr_diferencia)
        inc_estela_tma = es_menor(tma_distancia, estela_distancia)
        perdida_estela_tma = hay_perdida_operativa(inc_estela_tma, tma_diferencia)

    # LoA
    misma_sid = es_misma_sid(precedente, sucesivo)
    minimas_loa = TABLA_LOA[precedente.at[0, "MOTOR"]][sucesivo.at[0, "MOTOR"]]
    if misma_sid:
        loa_distancia = minimas_loa[0]
    else:
        loa_distancia = minimas_loa[1]

    fila = {
        "LEADER_CALLSIGN": precedente.at[0, "Indicativo"],
        "FOLLOWER_CALLSIGN": sucesivo.at[0, "Indicativo"],
        "RUNWAY": sucesivo.at[0, "PistaDesp"],
        "LEADER_RUNWAY": precedente.at[0, "PistaDesp"],
        "FOLLOWER_RUNWAY": sucesivo.at[0, "PistaDesp"],
        "LEADER_ATOT": precedente.at[0, "ATOT"],
        "FOLLOWER_ATOT": sucesivo.at[0, "ATOT"],
        "TWR_TIME": hora_o_vacio(distancias["twr_instante"]),
        "TWR_DIST_NM": twr_distancia,
        "TWR_ALT_DIFF_FT": twr_diferencia,
        "TMA_MIN_TIME": hora_o_vacio(distancias["tma_instante"]),
        "TMA_MIN_DIST_NM": tma_distancia,
        "TMA_ALT_DIFF_FT": tma_diferencia,
        "INC_RADAR_TWR": inc_radar_twr,
        "LOSS_RADAR_TWR": hay_perdida_operativa(inc_radar_twr, twr_diferencia),
        "INC_RADAR_TMA": inc_radar_tma,
        "LOSS_RADAR_TMA": hay_perdida_operativa(inc_radar_tma, tma_diferencia),
        "TIME_BETWEEN_DEP_S": tiempo_entre,
        "WAKE_MIN_TIME_S": estela_tiempo,
        "WAKE_MIN_DIST_NM": estela_distancia,
        "INC_WAKE_TWR_DIST": inc_estela_twr_distancia,
        "INC_WAKE_TWR_TIME": inc_estela_twr_tiempo,
        "INC_WAKE_TWR": inc_estela_twr,
        "LOSS_WAKE_TWR": perdida_estela_twr,
        "INC_WAKE_TMA": inc_estela_tma,
        "LOSS_WAKE_TMA": perdida_estela_tma,
        "LOA_MIN_DIST_NM": loa_distancia,
        "SAME_SID": misma_sid,
        "INC_LOA": es_menor(twr_distancia, loa_distancia),
        "LEADER_WAKE": estela_precedente,
        "FOLLOWER_WAKE": estela_sucesivo,
        "LEADER_ENGINE": precedente.at[0, "MOTOR"],
        "FOLLOWER_ENGINE": sucesivo.at[0, "MOTOR"],
        "LEADER_SID": precedente.at[0, "SID"],
        "FOLLOWER_SID": sucesivo.at[0, "SID"],
        "LEADER_TYPE": precedente.at[0, "TipoAeronave"],
        "FOLLOWER_TYPE": sucesivo.at[0, "TipoAeronave"],
        "LEADER_OUT_TWR": distancias["precedente_fuera"],
    }
    return fila, distancias["muestras"]


def calcular_separaciones(trayectorias, planes_periodo):
    """
    Calcula todas las parejas del periodo. Las parejas se forman con los planes de la 24L y la 06R juntos,
    ordenados por ATOT; si uno de los dos no tiene detecciones radar, la pareja no se puede calcular y solo
    se cuenta. La zona TWR se mide desde el DER de la pista del sucesivo.
    Devuelve (tabla de separations.csv, tabla de separation_samples.csv, parejas sin datos radar).
    """
    despegues = {}
    for pista in planes.PISTAS_ANALIZADAS:
        for detecciones in radar.lista_despegues(trayectorias, pista):
            clave = (detecciones.at[0, "Indicativo"], detecciones.at[0, "ATOT_S"])
            despegues[clave] = detecciones

    ordenados = planes_periodo.sort_values("ATOT_S", kind="stable")
    claves = []
    for callsign, atot in zip(ordenados["Indicativo"], ordenados["ATOT_S"]):
        claves.append((callsign, atot))

    filas = []
    muestras = []
    parejas_sin_datos = 0
    for numero in range(len(claves) - 1):
        if claves[numero] not in despegues or claves[numero + 1] not in despegues:
            parejas_sin_datos = parejas_sin_datos + 1
            continue
        sucesivo = despegues[claves[numero + 1]]
        fila, muestras_pareja = calcular_pareja(despegues[claves[numero]], sucesivo,
                                                umbral.EJES[sucesivo.at[0, "PistaDesp"]])
        filas.append(fila)
        muestras.extend(muestras_pareja)

    return pd.DataFrame(filas), pd.DataFrame(muestras), parejas_sin_datos


def texto_cuenta(columna, casos):
    """Texto "n of N (p %)" con cuántos True hay en la columna sobre los N casos."""
    total = len(casos)
    if total == 0:
        return "0 of 0"
    cuenta = (casos[columna] == True).sum()
    return str(cuenta) + " of " + str(total) + " (" + format(100 * cuenta / total, ".1f") + " %)"


def resumen(tabla, parejas_sin_datos):
    """
    Líneas del resumen por pantalla: parejas por pista, incumplimientos y pérdidas operativas de cada
    criterio, LEADER_OUT_TWR y parejas con algún incumplimiento.
    Los porcentajes se calculan sobre todas las parejas con datos de los dos aviones: las parejas con
    LEADER_OUT_TWR están bien separadas (el precedente ya ha salido de la zona) y cuentan como "sin
    incumplimiento". Aparte se dice en cuántas se ha podido medir la distancia TWR y en cuántas aplica
    la estela.
    """
    lineas = ["Separations between consecutive departures:"]
    if len(tabla) == 0:
        lineas.append("  no pairs")
        return lineas

    # Parejas por combinación de pistas y cuántas se han podido medir
    for pista_precedente in planes.PISTAS_ANALIZADAS:
        for pista_sucesivo in planes.PISTAS_ANALIZADAS:
            cuantas = ((tabla["LEADER_RUNWAY"] == pista_precedente) & (tabla["FOLLOWER_RUNWAY"] == pista_sucesivo)).sum()
            lineas.append("  " + pista_precedente + " -> " + pista_sucesivo + ": " + str(cuantas) + " pairs")
    if parejas_sin_datos > 0:
        lineas.append("  pairs not computed (one of the two has no radar data): " + str(parejas_sin_datos))
    lineas.append("  pairs with data of both aircraft: " + str(len(tabla))
                  + "; measured in TWR: " + str(tabla["TWR_DIST_NM"].notna().sum())
                  + "; leader already out at the TWR detection (LEADER_OUT_TWR, no infringement): "
                  + str((tabla["LEADER_OUT_TWR"] == True).sum()))
    lineas.append("  wake separation applies to " + str((tabla["INC_WAKE_TWR"] != NO_APLICA).sum()) + " pairs")

    # Incumplimientos y pérdidas operativas de cada criterio
    lineas.append("  radar TWR:        infringements " + texto_cuenta("INC_RADAR_TWR", tabla)
                  + ", losses " + texto_cuenta("LOSS_RADAR_TWR", tabla))
    lineas.append("  radar TMA:        infringements " + texto_cuenta("INC_RADAR_TMA", tabla)
                  + ", losses " + texto_cuenta("LOSS_RADAR_TMA", tabla))
    lineas.append("  wake TWR (dist):  infringements " + texto_cuenta("INC_WAKE_TWR_DIST", tabla))
    lineas.append("  wake TWR (time):  infringements " + texto_cuenta("INC_WAKE_TWR_TIME", tabla))
    lineas.append("  wake TWR (total): infringements " + texto_cuenta("INC_WAKE_TWR", tabla)
                  + ", losses " + texto_cuenta("LOSS_WAKE_TWR", tabla))
    lineas.append("  wake TMA:         infringements " + texto_cuenta("INC_WAKE_TMA", tabla)
                  + ", losses " + texto_cuenta("LOSS_WAKE_TMA", tabla))
    lineas.append("  LoA TWR:          infringements " + texto_cuenta("INC_LOA", tabla))

    # Lista de las parejas con algún incumplimiento y cuáles
    lineas.append("  pairs with some infringement:")
    hay_alguna = False
    for indice in tabla.index:
        fallos = []
        if tabla.at[indice, "INC_RADAR_TWR"] == True:
            fallos.append("radar TWR")
        if tabla.at[indice, "INC_RADAR_TMA"] == True:
            fallos.append("radar TMA")
        if tabla.at[indice, "INC_WAKE_TWR"] == True:
            fallos.append("wake TWR")
        if tabla.at[indice, "INC_WAKE_TMA"] == True:
            fallos.append("wake TMA")
        if tabla.at[indice, "INC_LOA"] == True:
            fallos.append("LoA")
        if len(fallos) > 0:
            hay_alguna = True
            lineas.append("    - " + tabla.at[indice, "LEADER_CALLSIGN"] + " -> "
                          + tabla.at[indice, "FOLLOWER_CALLSIGN"] + " (" + tabla.at[indice, "LEADER_RUNWAY"] + " -> "
                          + tabla.at[indice, "FOLLOWER_RUNWAY"] + "): " + ", ".join(fallos))
    if not hay_alguna:
        lineas.append("    none")
    return lineas
