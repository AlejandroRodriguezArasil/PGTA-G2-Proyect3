"""
altitud.py

Altitud estimada para los despegues que no tienen ninguna altitud corregida por QNH.

En el decodificador del Proyecto 2, un avión que está por debajo de 6000 ft y no ha enviado nunca
un BP no estándar (un QNH) se queda sin altitud corregida: no se sabe qué QNH usar. Pero el QNH es
un valor del aeropuerto, el mismo para todos los aviones. Así que, para esos despegues, se toma
como QNH la mediana de los BP no estándar que enviaron los demás aviones en los 10 minutos
anteriores al ATOT. Si en esos 10 minutos no hay ninguno (de noche hay poco tráfico), se usa el
último BP no estándar recibido antes del ATOT, siempre que no tenga más de 60 minutos. Con ese QNH
se aplica la misma fórmula del Proyecto 2:

    Altitud = FL x 100 + (QNH - 1013,25) x 30 ft      (solo con FL x 100 por debajo de 6000 ft)

Se usa la mediana, y no la media, para que un BP raro de un avión no cambie el resultado.
La columna ALT_ESTIMATED marca las altitudes que salen de aquí (True) y las que venían
corregidas del CSV de radar (False).
"""

from funciones import utilidades

# Fórmula de la corrección QNH (la misma que en el Proyecto 2)
QNH_ESTANDAR_HPA = 1013.25
PIES_POR_HPA = 30
PIES_POR_FL = 100

# Altitud de transición: por encima no se corrige. Se compara con FL x 100, como en el Proyecto 2.
UMBRAL_QNH_FT = 6000

# Presión estándar en CAT048 (criterio del Proyecto 2): un BP entre 1013 y 1013,5 hPa no es un QNH
PRESION_ESTANDAR_MINIMA_HPA = 1013.0
PRESION_ESTANDAR_MAXIMA_HPA = 1013.5

# Ventana antes del ATOT en la que se buscan los BP de los demás aviones
VENTANA_QNH_S = 10 * 60

# Si en esa ventana no hay ninguno, se usa el último BP no estándar anterior al ATOT, siempre que no tenga
# más de esta antigüedad: el QNH cambia despacio y en el aeropuerto se publica cada 30 minutos.
ANTIGUEDAD_MAXIMA_QNH_S = 60 * 60


def bp_no_estandar(radar, callsign, desde_s, hasta_s):
    """
    Detecciones de los demás aviones (callsign distinto) entre desde_s y hasta_s (sin incluirlo) con un BP
    no estándar, ordenadas por hora. Solo las columnas TIME_S y BP.
    """
    mascara = ((radar["TIME_S"] >= desde_s)
               & (radar["TIME_S"] < hasta_s)
               & (radar["TI"] != callsign)
               & radar["BP"].notna())
    con_bp = radar.loc[mascara, ["TIME_S", "BP"]]
    no_estandar = con_bp[(con_bp["BP"] < PRESION_ESTANDAR_MINIMA_HPA) | (con_bp["BP"] > PRESION_ESTANDAR_MAXIMA_HPA)]
    return no_estandar.sort_values("TIME_S")


def qnh_mediano(radar, callsign, atot_s):
    """
    Mediana de los BP no estándar que enviaron los demás aviones en los VENTANA_QNH_S segundos anteriores
    al ATOT. Devuelve None si no hay ninguno.
    """
    no_estandar = bp_no_estandar(radar, callsign, atot_s - VENTANA_QNH_S, atot_s)
    if len(no_estandar) == 0:
        return None
    return no_estandar["BP"].median()


def ultimo_qnh(radar, callsign, atot_s):
    """
    Último BP no estándar que envió otro avión antes del ATOT, si no tiene más de ANTIGUEDAD_MAXIMA_QNH_S.
    Devuelve (BP, hora en segundos), o (None, None) si no hay ninguno.
    """
    no_estandar = bp_no_estandar(radar, callsign, atot_s - ANTIGUEDAD_MAXIMA_QNH_S, atot_s)
    if len(no_estandar) == 0:
        return None, None
    return no_estandar["BP"].iloc[-1], no_estandar["TIME_S"].iloc[-1]


def estimar_altitudes(trayectorias, radar):
    """
    Añade la columna ALT_ESTIMATED y rellena ALT_CORRECTED_FT en los despegues que no tienen ninguna
    altitud corregida, con el QNH de qnh_mediano o, si no hay, el de ultimo_qnh. Solo se rellenan las
    detecciones con FL x 100 por debajo de UMBRAL_QNH_FT. Un despegue es un plan (callsign y ATOT).
    Devuelve (despegues_estimados, despegues_sin_qnh, con_ultimo_qnh): cuántos se han arreglado, la lista
    de callsigns que no se han podido arreglar (ningún BP no estándar en los 60 minutos anteriores) y una
    lista de textos "CALLSIGN (QNH x hPa, at hh:mm:ss)" de los que se han arreglado con ultimo_qnh.
    """
    trayectorias["ALT_ESTIMATED"] = False
    despegues_estimados = 0
    despegues_sin_qnh = []
    con_ultimo_qnh = []

    grupos = trayectorias.groupby(["Indicativo", "ATOT_S"]).groups
    for clave in grupos:
        callsign = clave[0]
        atot_s = clave[1]
        indices = grupos[clave]
        if trayectorias.loc[indices, "ALT_CORRECTED_FT"].notna().any():
            continue

        qnh = qnh_mediano(radar, callsign, atot_s)
        if qnh is None:
            qnh, hora_s = ultimo_qnh(radar, callsign, atot_s)
            if qnh is None:
                despegues_sin_qnh.append(callsign)
                continue
            con_ultimo_qnh.append(callsign + " (QNH " + format(qnh, ".1f") + " hPa, at "
                                  + utilidades.segundos_a_hora(hora_s) + ")")

        for indice in indices:
            altitud_sin_corregir = trayectorias.at[indice, "FL"] * PIES_POR_FL
            if altitud_sin_corregir < UMBRAL_QNH_FT:
                trayectorias.at[indice, "ALT_CORRECTED_FT"] = (altitud_sin_corregir
                                                               + (qnh - QNH_ESTANDAR_HPA) * PIES_POR_HPA)
                trayectorias.at[indice, "ALT_ESTIMATED"] = True
        despegues_estimados = despegues_estimados + 1

    return despegues_estimados, despegues_sin_qnh, con_ultimo_qnh
