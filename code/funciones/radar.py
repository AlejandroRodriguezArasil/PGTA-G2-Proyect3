"""
radar.py

Preparación de las detecciones radar de los despegues:
    1. completar el callsign (TI) que falta en algunas detecciones, guiándose por la dirección Modo S
       (TA) y, si la detección tampoco tiene TA, por el Modo 3/A (con el mismo número de pista radar),
       como indica el enunciado;
    2. asociar a cada plan de vuelo sus detecciones radar (pasos d y e del enunciado: quedarse
       solo con los callsigns que han despegado de LEBL);
    3. calcular la posición (x, y) en NM en el plano de la proyección estereográfica (paso f).
"""

import pandas as pd

from decodificador import geo
from funciones import utilidades

# Callsign por Modo 3/A (solo detecciones sin callsign y sin TA): se toma el de la detección con el mismo
# Modo 3/A, el mismo número de pista radar (I048/161) y callsign más cercana en el tiempo, si no está a más
# de 5 minutos. El Modo 3/A se reutiliza a lo largo del día (por eso solo vale una ventana corta) y además
# hay códigos que no identifican a un avión: el 1000 es el código de conspicuidad Modo S y lo llevan muchos
# aviones a la vez. El número de pista lo da el radar a cada blanco que sigue, así que con los dos a la vez
# no se coge el callsign de otro avión con el mismo código.
VENTANA_MODO_3A_S = 5 * 60

# Ventana de tiempo para asociar detecciones a un plan: desde 2 min antes del ATOT hasta 30 min
# después. El margen de antes cubre que el ATOT no sea exacto; el de después basta para salir de
# la zona analizada (6000 ft o el filtro geográfico). Así no se mezclan dos vuelos con el mismo
# callsign en el día ni detecciones de un vuelo anterior del mismo avión.
MARGEN_ANTES_ATOT_S = 2 * 60
MARGEN_DESPUES_ATOT_S = 30 * 60

# Centro (punto de tangencia) de la proyección estereográfica, dato del enunciado:
# 41° 06' 56,560" N, 001° 41' 33,010" E
CENTRO_PROYECCION = geo.CoordinatesWGS84(
    utilidades.gms_a_grados(41, 6, 56.560, "N") * geo.GeoUtils.DEGS2RADS,
    utilidades.gms_a_grados(1, 41, 33.010, "E") * geo.GeoUtils.DEGS2RADS,
    0.0)
geo.GEO_UTILS.setCenterProjection(CENTRO_PROYECCION)

# Columnas que se guardan en departure_trajectories.csv, con el nombre que llevan en el CSV.
# La clave es el nombre de la columna en la tabla de trabajo y el valor, el del CSV de resultados
# (en inglés, como las columnas del CSV del Proyecto 2).
COLUMNAS_TRAYECTORIAS = {
    "Indicativo": "CALLSIGN",
    "ATOT": "ATOT",
    "PistaDesp": "RUNWAY",
    "SID": "SID",
    "SID_DEDUCIDA": "SID_DEDUCED",
    "METODO_SID": "SID_METHOD",
    "GRUPO_MISMA_SID": "SAME_SID_GROUP",
    "MOTOR": "ENGINE_CLASS",
    "Estela": "WAKE",
    "TipoAeronave": "AIRCRAFT_TYPE",
    "HORA": "TIME",
    "TIME_S": "TIME_S",
    "LAT": "LAT",
    "LON": "LON",
    "X_NM": "X_NM",
    "Y_NM": "Y_NM",
    "ALT_CORRECTED_FT": "ALT_CORRECTED_FT",
    "ALT_ESTIMATED": "ALT_ESTIMATED",
    "BDS60_IAS": "IAS_KT",
    "BDS60_HDG": "HDG_DEG",
    "BDS50_RA": "RA_DEG",
    "BDS50_TTA": "TTA_DEG",
    "BDS50_GS": "GS_KT",
    "BDS60_IVV": "IVV_FT_MIN",
}

# Datos del plan que se copian en cada detección asociada
COLUMNAS_PLAN = ["Indicativo", "ATOT", "ATOT_S", "PistaDesp", "SID", "SID_DEDUCIDA", "METODO_SID",
                 "GRUPO_MISMA_SID", "MOTOR", "Estela", "TipoAeronave"]


def completar_callsign_por_ta(radar):
    """
    Rellena el TI de las detecciones que no lo traen con el de otra detección de la misma TA.
    Se toma primero la detección SIGUIENTE de esa TA que lo tenga y, si no hay ninguna, la anterior:
    un mismo avión puede hacer varios vuelos en el día con callsigns distintos (llegada y salida),
    y en un despegue la detección siguiente es del mismo vuelo. La tabla tiene que estar ordenada
    por TIME_S. Devuelve cuántas detecciones se han completado.
    """
    sin_callsign_antes = radar["TI"].isna().sum()
    radar["TI"] = radar.groupby("TA")["TI"].bfill()
    radar["TI"] = radar.groupby("TA")["TI"].ffill()
    sin_callsign_despues = radar["TI"].isna().sum()
    return int(sin_callsign_antes - sin_callsign_despues)


def completar_callsign_por_modo_3a(radar):
    """
    Detecciones sin callsign y sin TA: se toma el callsign de la detección con el mismo Modo 3/A y el mismo
    número de pista radar (I048_161_TRACK_NUMBER), con callsign, más cercana en el tiempo, si no está a más
    de VENTANA_MODO_3A_S. Solo el Modo 3/A no basta: el código 1000 lo llevan muchos aviones a la vez (ver
    VENTANA_MODO_3A_S). Devuelve cuántas se han completado.
    """
    con_codigo = radar["MODE3A"].notna() & radar["I048_161_TRACK_NUMBER"].notna()
    con_callsign = radar[radar["TI"].notna() & con_codigo]
    pendientes = radar[radar["TI"].isna() & radar["TA"].isna() & con_codigo]
    completadas = 0
    for indice in pendientes.index:
        instante = radar.at[indice, "TIME_S"]
        mismo_codigo = con_callsign[(con_callsign["MODE3A"] == radar.at[indice, "MODE3A"])
                                    & (con_callsign["I048_161_TRACK_NUMBER"]
                                       == radar.at[indice, "I048_161_TRACK_NUMBER"])]
        diferencias = (mismo_codigo["TIME_S"] - instante).abs()
        cercanas = diferencias[diferencias <= VENTANA_MODO_3A_S]
        if len(cercanas) == 0:
            continue
        radar.at[indice, "TI"] = mismo_codigo.at[cercanas.idxmin(), "TI"]
        completadas = completadas + 1
    return completadas


def completar_callsign(radar):
    """
    Completa el TI que falta: primero por la TA y, en las detecciones sin TA, por el Modo 3/A y el número de
    pista radar. Antes se quitan
    los espacios de los lados y un TI vacío pasa a ser "sin dato". Devuelve (completadas por TA, completadas
    por Modo 3/A).
    """
    radar["TI"] = radar["TI"].str.strip()
    radar.loc[radar["TI"] == "", "TI"] = None
    por_ta = completar_callsign_por_ta(radar)
    por_modo_3a = completar_callsign_por_modo_3a(radar)
    return por_ta, por_modo_3a


def asociar_planes(radar, planes):
    """
    Busca las detecciones de cada plan: mismo callsign y TIME_S entre ATOT - MARGEN_ANTES_ATOT_S
    y ATOT + MARGEN_DESPUES_ATOT_S. A cada detección se le añaden los datos de su plan (COLUMNAS_PLAN).
    Devuelve (trayectorias, planes_sin_detecciones):
        trayectorias            tabla con todas las detecciones asociadas, por plan y por hora
        planes_sin_detecciones  lista de índices (de 'planes') de los planes sin ninguna detección
    """
    trozos = []
    planes_sin_detecciones = []
    for indice in planes.index:
        callsign = planes.at[indice, "Indicativo"]
        atot = planes.at[indice, "ATOT_S"]
        mascara = ((radar["TI"] == callsign)
                   & (radar["TIME_S"] >= atot - MARGEN_ANTES_ATOT_S)
                   & (radar["TIME_S"] <= atot + MARGEN_DESPUES_ATOT_S))
        detecciones = radar[mascara].copy()

        if len(detecciones) == 0:
            planes_sin_detecciones.append(indice)
            continue

        for columna in COLUMNAS_PLAN:
            detecciones[columna] = planes.at[indice, columna]
        horas = []
        for instante in detecciones["TIME_S"]:
            horas.append(utilidades.segundos_a_hora_ms(instante))
        detecciones["HORA"] = horas
        trozos.append(detecciones)

    if len(trozos) == 0:
        return pd.DataFrame(), planes_sin_detecciones
    trayectorias = pd.concat(trozos, ignore_index=True)
    return trayectorias, planes_sin_detecciones


def proyectar(latitud_deg, longitud_deg, altura_m):
    """
    Posición (x, y) en NM de un punto en el plano de la proyección estereográfica con centro
    CENTRO_PROYECCION, con la cadena de GeoUtils: geodésicas -> geocéntricas -> cartesianas del
    sistema -> estereográficas. x apunta al este e y al norte.
    """
    punto = geo.CoordinatesWGS84(latitud_deg * geo.GeoUtils.DEGS2RADS,
                                 longitud_deg * geo.GeoUtils.DEGS2RADS,
                                 altura_m)
    geocentricas = geo.GEO_UTILS.change_geodesic2geocentric(punto)
    cartesianas = geo.GEO_UTILS.change_geocentric2system_cartesian(geocentricas)
    estereograficas = geo.GEO_UTILS.change_system_cartesian2stereographic(cartesianas)
    x_nm = estereograficas.U / geo.GeoUtils.NM2METERS
    y_nm = estereograficas.V / geo.GeoUtils.NM2METERS
    return x_nm, y_nm


def calcular_xy(trayectorias):
    """
    Añade las columnas X_NM e Y_NM a cada detección, a partir de LAT, LON y H (altura WGS84 en m).
    El enunciado pide proyectar a partir de latitud, longitud y altura.
    """
    lista_x = []
    lista_y = []
    for latitud, longitud, altura in zip(trayectorias["LAT"], trayectorias["LON"], trayectorias["H"]):
        x_nm, y_nm = proyectar(latitud, longitud, altura)
        lista_x.append(x_nm)
        lista_y.append(y_nm)
    trayectorias["X_NM"] = lista_x
    trayectorias["Y_NM"] = lista_y


def lista_despegues(trayectorias, pista):
    """
    Separa las detecciones asociadas en una tabla por despegue (un plan: callsign y ATOT) de la pista
    indicada. Devuelve la lista de tablas ordenada por ATOT; cada tabla va ordenada por TIME_S y con
    el índice desde 0, para poder recorrer sus detecciones en orden (0, 1, 2...).
    """
    de_la_pista = trayectorias[trayectorias["PistaDesp"] == pista]
    de_la_pista = de_la_pista.sort_values(["ATOT_S", "TIME_S"], kind="stable")
    despegues = []
    for clave, detecciones in de_la_pista.groupby(["ATOT_S", "Indicativo"], sort=False):
        despegues.append(detecciones.reset_index(drop=True))
    return despegues


def datos_plan(detecciones):
    """
    Columnas del plan de vuelo que llevan al principio todos los CSV de resultados, en inglés, a partir
    de la primera detección del despegue (todas tienen los mismos datos del plan).
    """
    return {
        "CALLSIGN": detecciones.at[0, "Indicativo"],
        "ATOT": detecciones.at[0, "ATOT"],
        "RUNWAY": detecciones.at[0, "PistaDesp"],
        "SID": detecciones.at[0, "SID"],
        "WAKE": detecciones.at[0, "Estela"],
        "AIRCRAFT_TYPE": detecciones.at[0, "TipoAeronave"],
    }


def tabla_trayectorias(trayectorias):
    """Tabla que se guarda en departure_trajectories.csv: las columnas de COLUMNAS_TRAYECTORIAS, renombradas."""
    columnas = list(COLUMNAS_TRAYECTORIAS.keys())
    tabla = trayectorias[columnas].rename(columns=COLUMNAS_TRAYECTORIAS)
    return tabla
