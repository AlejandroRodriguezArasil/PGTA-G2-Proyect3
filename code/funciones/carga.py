"""
carga.py

Lectura de los datos de entrada:
    - los CSV de radar (radar_00-04.csv ... radar_20-24.csv, uno por franja de 4 horas, escritos por
      asterix.py con nuestro decodificador del Proyecto 2): se leen todos, se unen y se ordenan por hora;
    - los cuatro Excel de datos/planes/: planes de vuelo de los despegues, clasificación de
      aeronaves por motor y las dos tablas de "misma SID" (24L y 06R).

Los CSV del Proyecto 2 usan ";" como separador y coma decimal.
"""

import os

import pandas as pd

from funciones import utilidades

SEPARADOR_CSV = ";"
SEPARADOR_DECIMAL = ","

# Columnas del CSV de radar que usa este proyecto. H (altura WGS84, en metros) se usa para la
# proyección estereográfica, que el enunciado pide hacer a partir de latitud, longitud y altura.
# BP (QNH que envía el avión) se usa para estimar la altitud de los despegues sin corrección (altitud.py).
COLUMNAS_RADAR = [
    "TIME_S", "LAT", "LON", "H", "TA", "TI", "MODE3A", "FL", "BP", "ALT_CORRECTED_FT",
    "BDS50_RA", "BDS50_TTA", "BDS50_GS", "BDS50_TAR", "BDS50_TAS",
    "BDS60_HDG", "BDS60_IAS", "BDS60_IVV",
    "I048_161_TRACK_NUMBER", "I048_040_RHO_NM", "I048_040_THETA_DEG",
]

# Columnas de texto: si se dejan como números, pandas quitaría los ceros de delante
# (un Modo 3/A "0437" pasaría a ser 437) o leería como número una dirección Modo S "340123".
TIPOS_TEXTO = {"TA": str, "TI": str, "MODE3A": str}

FICHERO_PLANES = "P3_DEP_LEBL.xlsx"
FICHERO_CLASIFICACION = "Tabla_Clasificacion_aeronaves.xlsx"
FICHERO_MISMA_SID_24L = "Tabla_misma_SID_24L.xlsx"
FICHERO_MISMA_SID_06R = "Tabla_misma_SID_06R.xlsx"

EXTENSION_CSV = ".csv"
# Los CSV de radar empiezan así; en la misma carpeta está también decoding_summary.csv, que no es de radar
PREFIJO_CSV_RADAR = "radar_"


def leer_radar(carpeta_radar):
    """
    Lee todos los CSV de radar de la carpeta (radar_*.csv), los une en una sola tabla y la ordena por TIME_S.
    Devuelve la tabla, o None si la carpeta no existe o no tiene ningún CSV de radar.
    Se ordena por hora porque en el fichero ASTERIX los mensajes no vienen siempre en orden
    de tiempo, y los cálculos (completar callsign, interpolar) necesitan ese orden.
    """
    if not os.path.isdir(carpeta_radar):
        return None
    tablas = []
    for nombre in sorted(os.listdir(carpeta_radar)):
        if nombre.lower().startswith(PREFIJO_CSV_RADAR) and nombre.lower().endswith(EXTENSION_CSV):
            ruta = os.path.join(carpeta_radar, nombre)
            tabla = pd.read_csv(ruta, sep=SEPARADOR_CSV, decimal=SEPARADOR_DECIMAL,
                                usecols=COLUMNAS_RADAR, dtype=TIPOS_TEXTO)
            tablas.append(tabla)

    if len(tablas) == 0:
        return None

    radar = pd.concat(tablas, ignore_index=True)
    radar = radar.sort_values("TIME_S", kind="stable").reset_index(drop=True)
    return radar


def hora_a_segundos(columna):
    """Convierte una columna de horas del Excel (00:21:19) a segundos desde medianoche."""
    return pd.to_timedelta(columna).dt.total_seconds()


def leer_planes(carpeta_planes):
    """
    Lee los planes de vuelo de los despegues de LEBL de todo el día.
    Añade HORA_DESPEGUE_S y ATOT_S: las dos horas en segundos desde medianoche, la misma
    escala que TIME_S del radar, para poder compararlas. Las columnas HoraDespegue y ATOT se
    dejan como texto "hh:mm:ss", que es como se escriben en los CSV de resultados.
    """
    planes = pd.read_excel(os.path.join(carpeta_planes, FICHERO_PLANES))
    planes["HORA_DESPEGUE_S"] = hora_a_segundos(planes["HoraDespegue"])
    planes["ATOT_S"] = hora_a_segundos(planes["ATOT"])
    planes["HoraDespegue"] = horas_en_texto(planes["HORA_DESPEGUE_S"])
    planes["ATOT"] = horas_en_texto(planes["ATOT_S"])
    return planes


def horas_en_texto(columna_segundos):
    """Lista con cada valor de una columna de segundos pasado a texto "hh:mm:ss"."""
    textos = []
    for segundos in columna_segundos:
        textos.append(utilidades.segundos_a_hora(segundos))
    return textos


def leer_clasificacion(carpeta_planes):
    """Lee la tabla de clasificación de aeronaves por motor (columnas HP, NR, NR+, NR- y LP)."""
    return pd.read_excel(os.path.join(carpeta_planes, FICHERO_CLASIFICACION))


def leer_tablas_misma_sid(carpeta_planes):
    """Lee las dos tablas de "misma SID" y las devuelve en este orden: (tabla de la 24L, tabla de la 06R)."""
    tabla_24l = pd.read_excel(os.path.join(carpeta_planes, FICHERO_MISMA_SID_24L))
    tabla_06r = pd.read_excel(os.path.join(carpeta_planes, FICHERO_MISMA_SID_06R))
    return tabla_24l, tabla_06r
