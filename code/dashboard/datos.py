"""
datos.py

Datos del dashboard. El dashboard SOLO lee los CSV que deja main.py en resultados/<periodo>/; aquí no
se recalcula nada. Este módulo:
    - lee los CSV de un periodo (y los guarda en memoria para no leerlos en cada clic);
    - prepara la lista de despegues (uno por plan: callsign y ATOT) y las opciones de los filtros;
    - aplica los filtros del panel izquierdo a todas las tablas.

Filtros: pista, franja horaria por ATOT, compañía (3 primeras letras del callsign), tipo de avión,
estela y SID. Se aplican a los despegues y, a partir de ellos, a cada tabla:
    - tablas de un despegue (trayectorias, umbral, NADP, viraje): se quedan las filas de los despegues
      que cumplen los filtros;
    - parejas (separations.csv): se quedan las parejas cuyo SUCESIVO cumple los filtros, porque la
      separación se mide sobre el despegue del sucesivo (es el que puede incumplir respecto al anterior);
    - muestras de distancia (separation_samples.csv): las de las parejas que se quedan.
"""

import os
import sys

import pandas as pd

# La misma carpeta de resultados que en main.py: code/resultados al ejecutar el código y, con el .exe,
# la carpeta "results" que hay al lado del .exe
CARPETA_DASHBOARD = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    CARPETA_RESULTADOS = os.path.join(os.path.dirname(sys.executable), "results")
else:
    CARPETA_RESULTADOS = os.path.join(os.path.dirname(CARPETA_DASHBOARD), "resultados")

# Periodos: nombre de la carpeta de resultados, texto del selector y horas (por ATOT) que abarca. Las horas
# son las de la definición del periodo (las mismas que en main.py): de ahí salen el deslizador de la franja
# horaria y la gráfica de despegues por hora, así que en 04-08 siempre van de 04:00 a 08:00.
# El periodo principal es el día entero: va primero en el selector y es el que se abre al empezar. Después,
# las seis franjas de 4 horas de los ficheros radar (las mismas que en main.py).
PERIODOS = [
    ("full_day", "Full day", 0, 24),
    ("00-04", "00:00-04:00", 0, 4),
    ("04-08", "04:00-08:00", 4, 8),
    ("08-12", "08:00-12:00", 8, 12),
    ("12-16", "12:00-16:00", 12, 16),
    ("16-20", "16:00-20:00", 16, 20),
    ("20-24", "20:00-24:00", 20, 24),
]
PERIODO_INICIAL = "full_day"

# Ficheros que escribe main.py en cada periodo (clave interna -> nombre del fichero)
FICHEROS = {
    "trayectorias": "departure_trajectories.csv",
    "umbral": "thr_altitude_speed.csv",
    "nadp": "nadp_24L.csv",
    "viraje": "turn_24L.csv",
    "sensibilidad": "turn_sensitivity.csv",
    "sensibilidad_nadp": "nadp_sensitivity.csv",
    "separaciones": "separations.csv",
    "muestras": "separation_samples.csv",
    "sin_radar": "departures_without_radar.csv",     # planes del periodo sin ninguna detección radar
}

# Resumen de la decodificación de los .ast (uno para todo el día, en la carpeta de resultados)
FICHERO_RESUMEN_DECODIFICACION = "decoding_summary.csv"

SEPARADOR_CSV = ";"
SEPARADOR_DECIMAL = ","

PISTAS = ["LEBL-24L", "LEBL-06R"]
LETRAS_COMPANIA = 3
SEGUNDOS_POR_HORA = 3600
SEGUNDOS_POR_MINUTO = 60
HORAS_DIA = 24

# Valores de texto de los CSV de resultados
VERDADERO = "True"
NO_APLICA = "NA"

# Columnas de separations.csv que dicen si una pareja incumple alguna separación
COLUMNAS_INCUMPLIMIENTO = ["INC_RADAR_TWR", "INC_RADAR_TMA", "INC_WAKE_TWR", "INC_WAKE_TMA", "INC_LOA"]

# Datos ya leídos, por periodo
datos_leidos = {}


def ruta_fichero(periodo, clave):
    """Ruta de un CSV de resultados del periodo."""
    return os.path.join(CARPETA_RESULTADOS, periodo, FICHEROS[clave])


def periodo_disponible(periodo):
    """True si el periodo tiene todos sus CSV de resultados y al menos un despegue."""
    for clave in FICHEROS:
        if not os.path.exists(ruta_fichero(periodo, clave)):
            return False
    trayectorias = leer_csv(ruta_fichero(periodo, "trayectorias"))
    return len(trayectorias) > 0


def leer_csv(ruta):
    """
    Lee un CSV de resultados (";" y coma decimal). Las celdas vacías pasan a ser "sin dato", pero el
    texto "NA" (no aplica) se deja como texto, porque en los resultados significa algo distinto.
    """
    return pd.read_csv(ruta, sep=SEPARADOR_CSV, decimal=SEPARADOR_DECIMAL,
                       keep_default_na=False, na_values=[""])


def es_verdad(columna):
    """Columna de pandas con True donde el CSV dice "True" (False en "False", "NA" o vacío)."""
    return columna.astype(str) == VERDADERO


def anadir_clave(tabla, columna_callsign, columna_atot, nombre):
    """Añade una columna con la clave de un despegue: "CALLSIGN ATOT" (un plan se identifica así)."""
    claves = []
    for callsign, atot in zip(tabla[columna_callsign], tabla[columna_atot]):
        claves.append(str(callsign) + " " + str(atot))
    tabla[nombre] = claves


def hora_atot_s(atot):
    """Segundos desde medianoche de un texto "hh:mm:ss" o "hh:mm:ss.sss" (las horas con milisegundos)."""
    partes = str(atot).split(":")
    return int(partes[0]) * SEGUNDOS_POR_HORA + int(partes[1]) * SEGUNDOS_POR_MINUTO + float(partes[2])


def leer_resumen_decodificacion():
    """
    Tabla de decoding_summary.csv (una fila por fichero .ast decodificado y la fila del total), que main.py
    deja en la carpeta de resultados. Devuelve None si no existe (por ejemplo, si nunca se ha decodificado).
    """
    ruta = os.path.join(CARPETA_RESULTADOS, FICHERO_RESUMEN_DECODIFICACION)
    if not os.path.exists(ruta):
        return None
    return leer_csv(ruta)


def algun_incumplimiento(separaciones):
    """Columna con True en las parejas que incumplen alguna separación (radar, estela o LoA, TWR o TMA)."""
    resultado = pd.Series(False, index=separaciones.index)
    for columna in COLUMNAS_INCUMPLIMIENTO:
        resultado = resultado | es_verdad(separaciones[columna])
    return resultado


def tabla_despegues(trayectorias):
    """Una fila por despegue (callsign y ATOT) con sus datos de plan, la compañía y el ATOT en segundos."""
    columnas = ["CLAVE", "CALLSIGN", "ATOT", "RUNWAY", "SID", "WAKE", "AIRCRAFT_TYPE"]
    despegues = trayectorias[columnas].drop_duplicates(subset=["CLAVE"]).reset_index(drop=True)
    despegues["COMPANY"] = despegues["CALLSIGN"].str[:LETRAS_COMPANIA]
    atots = []
    for atot in despegues["ATOT"]:
        atots.append(hora_atot_s(atot))
    despegues["ATOT_S"] = atots
    return despegues


def cargar_periodo(periodo):
    """
    Lee los CSV de un periodo y los devuelve en un diccionario (clave -> tabla), con la tabla extra
    "despegues". Devuelve None si el periodo no tiene datos. Se lee una sola vez por periodo.
    """
    if periodo in datos_leidos:
        return datos_leidos[periodo]
    if not periodo_disponible(periodo):
        return None

    datos = {}
    for clave in FICHEROS:
        datos[clave] = leer_csv(ruta_fichero(periodo, clave))

    anadir_clave(datos["trayectorias"], "CALLSIGN", "ATOT", "CLAVE")
    anadir_clave(datos["umbral"], "CALLSIGN", "ATOT", "CLAVE")
    anadir_clave(datos["nadp"], "CALLSIGN", "ATOT", "CLAVE")
    anadir_clave(datos["viraje"], "CALLSIGN", "ATOT", "CLAVE")
    anadir_clave(datos["separaciones"], "LEADER_CALLSIGN", "LEADER_ATOT", "CLAVE_PRECEDENTE")
    anadir_clave(datos["separaciones"], "FOLLOWER_CALLSIGN", "FOLLOWER_ATOT", "CLAVE_SUCESIVO")
    datos["despegues"] = tabla_despegues(datos["trayectorias"])

    datos_leidos[periodo] = datos
    return datos


def cobertura_radar(datos):
    """(primera, última) hora con detecciones radar del periodo, en segundos."""
    return datos["trayectorias"]["TIME_S"].min(), datos["trayectorias"]["TIME_S"].max()


def valores_distintos(columna):
    """Lista ordenada de los valores distintos de una columna (sin vacíos), como texto."""
    valores = []
    for valor in columna.dropna().unique():
        valores.append(str(valor))
    valores.sort()
    return valores


def opciones_filtros(datos):
    """Opciones de los desplegables de filtros: compañías, tipos de avión, estelas y SID del periodo."""
    despegues = datos["despegues"]
    return {
        "companias": valores_distintos(despegues["COMPANY"]),
        "tipos": valores_distintos(despegues["AIRCRAFT_TYPE"]),
        "estelas": valores_distintos(despegues["WAKE"]),
        "sids": valores_distintos(despegues["SID"]),
    }


def rango_horas(periodo):
    """Horas (inicio, fin) que abarca un periodo según su definición en PERIODOS."""
    for nombre, texto, inicio, fin in PERIODOS:
        if nombre == periodo:
            return inicio, fin
    return 0, HORAS_DIA


def texto_periodo(periodo):
    """Texto del selector de un periodo ("04:00-08:00" o "Full day")."""
    for nombre, texto, inicio, fin in PERIODOS:
        if nombre == periodo:
            return texto
    return periodo


def despegues_filtrados(datos, filtros):
    """
    Despegues que cumplen los filtros. 'filtros' es un diccionario con:
        pistas, companias, tipos, estelas, sids   listas (vacía = sin filtro)
        horas                                     [inicio, fin] en horas, por ATOT (fin incluido)
    """
    despegues = datos["despegues"]
    mascara = pd.Series(True, index=despegues.index)
    if len(filtros["pistas"]) > 0:
        mascara = mascara & despegues["RUNWAY"].isin(filtros["pistas"])
    if len(filtros["companias"]) > 0:
        mascara = mascara & despegues["COMPANY"].isin(filtros["companias"])
    if len(filtros["tipos"]) > 0:
        mascara = mascara & despegues["AIRCRAFT_TYPE"].isin(filtros["tipos"])
    if len(filtros["estelas"]) > 0:
        mascara = mascara & despegues["WAKE"].isin(filtros["estelas"])
    if len(filtros["sids"]) > 0:
        mascara = mascara & despegues["SID"].astype(str).isin(filtros["sids"])
    # La franja va de la hora de inicio (incluida) a la de fin (no incluida), como los periodos de main.py
    inicio_s = filtros["horas"][0] * SEGUNDOS_POR_HORA
    fin_s = filtros["horas"][1] * SEGUNDOS_POR_HORA
    mascara = mascara & (despegues["ATOT_S"] >= inicio_s) & (despegues["ATOT_S"] < fin_s)
    return despegues[mascara]


def aplicar_filtros(datos, filtros):
    """
    Devuelve un diccionario como el de cargar_periodo, pero solo con los despegues que cumplen los
    filtros (y las parejas cuyo sucesivo los cumple, con sus muestras).
    """
    despegues = despegues_filtrados(datos, filtros)
    claves = despegues["CLAVE"]

    # Las tablas de sensibilidad son de todo el periodo (no dependen de los filtros)
    filtrados = {"despegues": despegues, "sensibilidad": datos["sensibilidad"],
                 "sensibilidad_nadp": datos["sensibilidad_nadp"]}
    for clave in ("trayectorias", "umbral", "nadp", "viraje"):
        tabla = datos[clave]
        filtrados[clave] = tabla[tabla["CLAVE"].isin(claves)]

    separaciones = datos["separaciones"]
    separaciones = separaciones[separaciones["CLAVE_SUCESIVO"].isin(claves)]
    filtrados["separaciones"] = separaciones

    # Muestras de las parejas que se quedan (una pareja: precedente, sucesivo y pista)
    parejas = []
    for precedente, sucesivo, pista in zip(separaciones["LEADER_CALLSIGN"], separaciones["FOLLOWER_CALLSIGN"],
                                           separaciones["RUNWAY"]):
        parejas.append(precedente + " " + sucesivo + " " + pista)
    muestras = datos["muestras"]
    claves_muestras = muestras["LEADER_CALLSIGN"] + " " + muestras["FOLLOWER_CALLSIGN"] + " " + muestras["RUNWAY"]
    filtrados["muestras"] = muestras[claves_muestras.isin(parejas)]
    return filtrados
